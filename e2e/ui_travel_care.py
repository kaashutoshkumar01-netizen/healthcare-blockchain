# Needs a server on :8042 with a fresh DB (see run command in docs/TRAVEL_CARE.md). Patient makes a travel code; a doctor with NO account opens it in a second browser and writes a note; the patient sees it. Also Hindi.
from playwright.sync_api import sync_playwright
import sys
B = "http://127.0.0.1:8042"; OUT = sys.argv[1] if len(sys.argv) > 1 else "."
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    ctx = b.new_context(viewport={"width": 1100, "height": 1400}); pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(B + "/app/"); pg.fill("#register-form input[name=username]", "traveller"); pg.fill("#register-form input[type=password]", "Passw0rd-long-1")
    pg.check("#register-form input[type=checkbox]"); pg.click("#register-form button:not(.pw-toggle)"); pg.wait_for_timeout(1500)
    if pg.is_visible("#login-form"):
        pg.fill("#login-form input[name=username]", "traveller"); pg.fill("#login-form input[type=password]", "Passw0rd-long-1"); pg.click("#login-form button:not(.pw-toggle)")
    pg.wait_for_selector("#p-create", state="visible"); pg.fill("#p-create input[name=name]", "Ravi Menon"); pg.fill("#p-create input[name=age]", "52"); pg.fill("#p-create input[name=phone]", "9990001111")
    pg.select_option("#p-create select[name=gender]", index=1); pg.click("#p-create button"); pg.wait_for_selector("#p-travelform", state="visible"); pg.wait_for_timeout(2000)   # let the first page load finish so it cannot overwrite what we type
    pg.select_option("#tp-blood", "B+"); pg.fill("#tp-allergies", "Penicillin"); pg.fill("#tp-conditions", "Type 2 diabetes"); pg.fill("#tp-meds", "Metformin 500 mg")
    pg.fill("#tp-ename", "Anita Menon"); pg.fill("#tp-ephone", "+91 99999 00000"); pg.click("#p-profile button"); pg.wait_for_timeout(800)
    pg.fill("#tp-label", "Trip to Dubai"); pg.click("#p-travelform button"); pg.wait_for_selector("#tp-newcode:not([hidden])"); code = pg.inner_text("#tp-code").strip(); print("code:", code)
    pg.wait_for_timeout(600); pg.locator("#p-travel").screenshot(path=f"{OUT}/screenshot_travel_patient.png")
    # a doctor in another country, different browser, NOT logged in, no account
    doc = b.new_context(viewport={"width": 1100, "height": 1500}).new_page(); doc.on("pageerror", lambda e: errs.append(str(e)))
    doc.goto(B + "/app/"); doc.click("#travel-open summary")
    for n, v in dict(code=code.lower(), clinician_name="Dr Sara Ali", licence_no="DHA-12345", hospital="City Care Dubai", city="Dubai", state="Dubai", country="UAE", reason="fever and chest pain").items():
        doc.fill(f"#t-form input[name={n}]", v)
    doc.click("#t-form button"); doc.wait_for_selector("#t-result:not([hidden])", timeout=8000)
    print("doctor sees:", doc.inner_text("#t-summary").replace("\n", " | ")[:300])
    assert "Penicillin" in doc.inner_text("#t-summary") and "B+" in doc.inner_text("#t-summary")
    doc.fill("#t-note textarea[name=note]", "Viral fever. Rest, fluids, review in 3 days."); doc.fill("#t-note input[name=medicines]", "Paracetamol 500 mg"); doc.click("#t-note button"); doc.wait_for_timeout(1000)
    doc.locator("#travel-open").screenshot(path=f"{OUT}/screenshot_travel_doctor.png")
    # the patient sees the visit, then cancels the code
    pg.reload(); pg.wait_for_selector("#tp-visits tbody tr td:nth-child(5)", timeout=8000); pg.wait_for_timeout(500)
    print("patient sees visit:", pg.inner_text("#tp-visits tbody tr").replace("\n", " | "))
    assert "Dubai" in pg.inner_text("#tp-visits") and "Viral fever" in pg.inner_text("#tp-visits")
    pg.click("#tp-list [data-tshare]"); pg.click("#confirm-ok"); pg.wait_for_timeout(800); print("code row after cancel:", pg.inner_text("#tp-list tbody tr").replace("\n", " | ")); assert "Cancelled" in pg.inner_text("#tp-list")
    # Hindi
    pg.select_option("#lang-select", "hi"); pg.wait_for_timeout(600); pg.locator("#p-travel").screenshot(path=f"{OUT}/screenshot_travel_hindi.png")
    print("hindi heading:", pg.inner_text("#p-travel h2")); print("errors:", errs); b.close()
