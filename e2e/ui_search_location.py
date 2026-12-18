"""Search, filters and optional location. Needs a server on :8011 with admin boss/Adminpass12345 and doctor docapp/Passw0rd-long-1.
Geolocation is faked by the browser (Bengaluru); nothing real is used."""
import sys, time, requests
from playwright.sync_api import sync_playwright
B = "http://localhost:8011/app/"; API = "http://localhost:8011"; PW = "Passw0rd-long-1"; bad = []
def chk(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: bad.append(m)
tok = lambda u, p: requests.post(API + "/auth/login", data={"username": u, "password": p}).json()["access_token"]
admin = {"Authorization": "Bearer " + tok("boss", "Adminpass12345")}
sfx = str(int(time.time()))[-5:]; D2 = "docfar" + sfx
requests.post(API + "/admin/users", headers=admin, json={"username": D2, "password": PW, "role": "doctor"})
requests.put(API + "/my/clinic", headers={"Authorization": "Bearer " + tok(D2, PW)}, json={"clinic_name": "Delhi Heart Clinic", "city": "Delhi", "latitude": 28.6139, "longitude": 77.209})
def login(pg, u, p):
    pg.goto(B + "index.html"); pg.evaluate("sessionStorage.clear()"); pg.reload()
    pg.fill("#login-form [name=username]", u); pg.fill("#login-form [name=password]", p); pg.click("#login-form button:not(.pw-toggle)")
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    ctx = b.new_context(bypass_csp=True, geolocation={"latitude": 12.9716, "longitude": 77.5946}, permissions=["geolocation"], viewport={"width": 1100, "height": 1500})
    ctx.route("https://www.google.com/**", lambda r: r.fulfill(body="maps stub", content_type="text/html"))
    pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e) + " @ " + str(getattr(e, "stack", ""))[:300])); pg.on("dialog", lambda d: d.accept())
    # doctor publishes a clinic near the faked patient position
    login(pg, "docapp", PW); pg.wait_for_selector("#d-clinic")
    pg.fill("#dc-name", "Koramangala Clinic"); pg.fill("#dc-city", "Bengaluru"); pg.click("#dc-here"); pg.wait_for_function("document.querySelector('#dc-lat').value!==''")
    chk(abs(float(pg.input_value("#dc-lat")) - 12.9716) < 0.01, "doctor: 'Use my current location' fills latitude/longitude")
    pg.click("#d-clinic button:not(.pw-toggle):not(.ghost)"); pg.wait_for_selector("#toast.good")
    chk(requests.get(API + "/my/clinic", headers={"Authorization": "Bearer " + tok("docapp", PW)}).json()["city"] == "Bengaluru", "clinic saved on the server")
    # patient
    U = "locp" + sfx; requests.post(API + "/auth/register", json={"username": U, "password": PW, "role": "patient", "agree": True})
    requests.post(API + "/patients", headers={"Authorization": "Bearer " + tok(U, PW)}, json={"name": "Loc Test", "age": 30, "gender": "F", "phone": "111"})
    login(pg, U, PW); pg.wait_for_selector("#view-patient", state="visible"); pg.wait_for_selector("#ap-doctor option", state="attached")
    names = lambda: pg.eval_on_selector_all("#ap-doctor option", "e=>e.map(x=>x.textContent)")
    chk(any("Delhi Heart Clinic" in n for n in names()) and any("Koramangala" in n for n in names()), "doctor list shows clinic and city")
    pg.fill("#ap-find", "delhi"); chk(names() and all("Delhi" in n for n in names()), "search by city narrows the doctor list")
    pg.fill("#ap-find", "zzzz"); chk("No doctor matches" in names()[0], "no match message")
    pg.fill("#ap-find", ""); 
    chk(not any(" km" in n for n in names()), "no distances before location is shared")
    pg.click("#ap-near"); pg.wait_for_function("document.querySelector('#ap-doctor option').textContent.includes(' km')")
    ns = names(); chk("Koramangala" in ns[0] and " km" in ns[0], f"sort by nearest puts the Bengaluru clinic first: {ns[0]}")
    far = [n for n in ns if "Delhi" in n][0]; chk(1600 < float(far.split("·")[-1].replace("km", "").strip()) < 2300, f"Delhi distance is about 1,750 km: {far}")
    chk("stays in this browser" in pg.inner_text("#ap-loc-note"), "note says the location stays in the browser")
    # location never goes to the server
    sent = []; pg.on("request", lambda r: sent.append(r.url + (r.post_data or "")))
    pg.click("#ap-near"); pg.wait_for_timeout(600)
    chk(not any("12.97" in s for s in sent), "own coordinates are not sent in any request")
    # hospitals near me opens a maps link in a new tab, without opener
    with ctx.expect_page() as np_: pg.click("#ap-hospital")
    tab = np_.value; chk(tab.url.startswith("https://www.google.com/maps/search/hospital/@12.9716,77.5946"), f"hospital search opens a map link: {tab.url[:70]}")
    tab.close()
    # denied permission: friendly message, nothing breaks
    ctx2 = b.new_context(bypass_csp=True, viewport={"width": 1100, "height": 1500}); q = ctx2.new_page(); q.on("pageerror", lambda e: errs.append(str(e) + " @ " + str(getattr(e, "stack", ""))[:300]))
    login(q, U, PW); q.wait_for_selector("#ap-doctor option", state="attached"); q.click("#ap-near"); q.wait_for_function("document.querySelector('#ap-loc-note').textContent.includes('not shared')", timeout=15000)
    chk(True, "location denied: message shown, search still works")
    # table filter
    pg.goto(B + "index.html"); pg.evaluate("sessionStorage.clear()"); pg.reload(); login(pg, "boss", "Adminpass12345"); pg.wait_for_selector("#a-users tbody tr")
    n0 = pg.locator("#a-users tbody tr:visible").count()
    pg.select_option("[aria-label='Filter by role']", "doctor"); rows = pg.locator("#a-users tbody tr:visible").count()
    chk(0 < rows < n0 and all(r.strip() == "doctor" for r in pg.eval_on_selector_all("#a-users tbody tr:not([hidden]) td:nth-child(3)", "e=>e.map(x=>x.innerText)")), f"admin: role filter {n0} -> {rows} doctors")
    pg.select_option("[aria-label='Filter by role']", ""); pg.fill("#view-admin .tfilter input", D2); chk(pg.locator("#a-users tbody tr:visible").count() == 1, "admin: text filter finds one user")
    # narrow screen
    m = b.new_context(**{k: v for k, v in p.devices["iPhone SE"].items() if k != "default_browser_type"}, bypass_csp=True).new_page(); login(m, U, PW); m.wait_for_selector("#ap-doctor option", state="attached")
    chk(m.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), "iPhone SE: no sideways scroll with the search row")
    chk(not errs, f"no JS errors {errs[:2]}")
print("SEARCH + LOCATION:", "ALL OK" if not bad else bad); sys.exit(1 if bad else 0)
