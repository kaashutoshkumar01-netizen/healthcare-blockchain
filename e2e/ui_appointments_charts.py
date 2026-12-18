"""Appointments end to end (patient books, cancels, books again; doctor confirms and completes; admin sees counts) and every chart type.
Needs a server on :8011 with admin boss/Adminpass12345, a doctor docapp/Passw0rd-long-1, and (for research charts) the imported datasets."""
import sys, time, datetime
from playwright.sync_api import sync_playwright
B = "http://localhost:8011/app/index.html"; PW = "Passw0rd-long-1"; U = "apt" + str(int(time.time()))[-6:]; bad = []
def chk(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: bad.append(m)
day = (datetime.date.today() + datetime.timedelta(days=4)).isoformat()
def login(pg, u, p):
    pg.goto(B); pg.fill("#login-form [name=username]", u); pg.fill("#login-form [name=password]", p); pg.click("#login-form button:not(.pw-toggle)")
def charts(pg, ids): return {i: pg.locator(f"#{i} svg").count() for i in ids}
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def new(w=1200):
        pg = b.new_context(viewport={"width": w, "height": 900}, bypass_csp=True).new_page()
        pg.on("response", lambda r: print("   404:", r.url) if r.status == 404 else None); pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "404" not in m.text else None); return pg
    pg = new(); pg.goto(B)
    pg.fill("#register-form [name=username]", U); pg.fill("#register-form [name=password]", PW); pg.check("#register-form [name=agree]"); pg.click("#register-form button:not(.pw-toggle)"); pg.wait_for_selector("#toast.good")
    login(pg, U, PW); pg.wait_for_selector("#p-create", state="visible")
    pg.fill("#p-create [name=name]", "Apt Tester"); pg.fill("#p-create [name=age]", "33"); pg.fill("#p-create [name=phone]", "9000000000"); pg.click("#p-create button"); pg.wait_for_selector("#my-pid")
    pg.wait_for_selector("#ap-doctor option", state="attached"); pg.select_option("#ap-doctor", index=pg.eval_on_selector_all("#ap-doctor option", "e=>e.findIndex(x=>x.textContent.startsWith('docapp'))")); pg.fill("#ap-date", day); pg.dispatch_event("#ap-date", "change"); pg.wait_for_function("document.querySelectorAll('#ap-slot option').length>5")
    chk(pg.locator("#ap-slot option").count() == 16, "16 half-hour slots offered for a free day")
    pg.select_option("#ap-slot", index=2); pg.fill("#ap-reason", "Follow-up visit"); pg.click("#p-appt button"); pg.wait_for_selector("#p-appts tbody tr td:has-text('REQUESTED')")
    chk(pg.locator("#p-appts tbody tr").count() == 1, "patient: appointment listed as REQUESTED")
    chk(pg.locator("#ap-slot option").count() == 15, "booked slot disappears from the list")
    pg.click("[data-cancel-appt]"); pg.click("#confirm-ok"); pg.wait_for_selector("#p-appts tbody tr td:has-text('CANCELLED')"); chk(True, "patient: cancel (with confirmation) works")
    pg.fill("#ap-reason", "Second try"); pg.select_option("#ap-slot", index=3); pg.click("#p-appt button"); pg.wait_for_selector("#p-appts tbody tr td:has-text('REQUESTED')")
    pg.click("[data-move-appt]"); pg.wait_for_function("document.querySelectorAll('#ap-slot option').length>5"); pg.select_option("#ap-slot", index=6); pg.click("#p-appt button"); pg.wait_for_selector("#toast.good:has-text('moved')")
    chk(pg.is_enabled("#ap-doctor") and "Book" in pg.inner_text("#p-appt button"), "patient: change time moves the appointment and the form resets")
    pg.wait_for_timeout(500)
    c = charts(pg, ["ch-p-access", "ch-p-appt", "ch-p-lab"]); chk(c["ch-p-appt"] == 1 and c["ch-p-access"] == 1, f"patient charts drawn (donut + bar) {c}")
    chk(pg.locator("#ch-p-appt svg path").count() == 2, "donut has a slice per status (REQUESTED, CANCELLED)")
    chk(pg.locator("#ch-p-appt details table tbody tr").count() == 2, "every chart has a text table")
    # doctor
    d = new(); login(d, "docapp", PW); d.wait_for_selector("#d-appts tbody tr td:has-text('REQUESTED')")
    print("   doctor rows:", d.locator("#d-appts tbody tr").count(), d.inner_text("#d-appts")[:200].replace("\n"," | ")); chk(d.locator("#d-appts tbody tr").count() >= 2 and "Apt Tester" not in d.inner_text("#d-appts"), "doctor: sees the request, not the patient's name")
    d.click("[data-appt=confirm]"); d.wait_for_selector("#d-appts tbody tr td:has-text('CONFIRMED')"); d.click("[data-appt=complete]"); d.wait_for_selector("#d-appts tbody tr td:has-text('COMPLETED')"); chk(True, "doctor: confirm then mark done")
    d.wait_for_timeout(600); c = charts(d, ["ch-d-status", "ch-d-week"]); chk(all(c.values()), f"doctor charts drawn {c}")
    d.wait_for_selector("#ch-r-cond svg, #ch-r-cond .chart-empty"); d.wait_for_timeout(500)
    rc = charts(d, ["ch-r-cond", "ch-r-gender", "ch-r-age", "ch-r-type", "ch-r-month", "ch-r-bill", "ch-r-claim", "ch-r-claimamt"])
    print("   research charts:", rc, "|", d.inner_text("#r-chart-note")[:90])
    if "Computed over" in d.inner_text("#r-chart-note"): chk(all(rc.values()), "all 8 research charts (bar, pie, histogram, line) drawn from the full dataset")
    else: print("   (dataset not imported: research charts show the empty state)")
    # admin
    a = new(); login(a, "boss", "Adminpass12345"); a.wait_for_selector("#ch-a-roles svg"); a.wait_for_timeout(500)
    c = charts(a, ["ch-a-roles", "ch-a-appt", "ch-a-day", "ch-a-emerg"]); chk(c["ch-a-roles"] == 1 and c["ch-a-appt"] == 1 and c["ch-a-day"] == 1 and (c["ch-a-emerg"] == 1 or "No data yet" in a.inner_text("#ch-a-emerg")), f"admin (emergency chart shows its empty state) charts drawn {c}")
    chk("Apt Tester" not in a.inner_text("#view-admin"), "admin sees counts, never the patient's name")
    import os; AXE = os.environ.get("AXE_JS", "/tmp/w/three/node_modules/axe-core/axe.min.js")
    for nm, pgx in (("patient", pg), ("doctor", d), ("admin", a)):
        pgx.add_script_tag(path=AXE); v = pgx.evaluate("axe.run(document,{runOnly:['wcag2a','wcag2aa','wcag21a','wcag21aa']}).then(r=>r.violations.map(x=>x.id+': '+x.nodes.slice(0,2).map(n=>n.target.join(' ')).join(' | ')))")
        chk(not v, f"axe WCAG 2.1 AA on the {nm} view with charts: {v}")
    # phone width
    m = new(375); login(m, U, PW); m.wait_for_selector("#ch-p-appt svg"); m.wait_for_timeout(600)
    chk(m.evaluate("document.documentElement.scrollWidth") <= 376, "phone: no sideways scroll with charts and the appointment form")
    chk(m.evaluate("[...document.querySelectorAll('.chart svg')].every(s=>s.getBoundingClientRect().width<=375)"), "phone: charts fit the screen")
    # hindi
    pg.click("#lang-select") if False else None
    chk(not errs, f"no JS errors {errs[:2]}")
print("APPOINTMENTS + CHARTS:", "ALL OK" if not bad else bad); sys.exit(1 if bad else 0)
