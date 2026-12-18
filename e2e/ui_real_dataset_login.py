# Needs a server on :8043 started with DEMO_LOGIN=1 DEMO_PASSWORD='Demo-pass-12345' on a DB seeded with:
#   python seed_real_accounts.py --patients 15 --shared-password 'Demo-pass-12345' --demo-list
# Logs in as an admin, a doctor, a patient, an insurer, a lab and a pharmacy from the demo list and prints what each sees.
from playwright.sync_api import sync_playwright
import sys
B = "http://127.0.0.1:8043"; OUT = sys.argv[1] if len(sys.argv) > 1 else "."
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    for role in ("admin", "doctor", "patient", "insurance", "lab", "pharmacy"):
        ctx = b.new_context(viewport={"width": 1100, "height": 1100}); pg = ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(B + "/app/"); pg.wait_for_selector("#demo-box:not([hidden])", timeout=8000)
        opt = pg.locator(f"#demo-pick option").filter(has_text={"admin": "Admin", "doctor": "Doctor:", "patient": "Patient:", "insurance": "Insurer:", "lab": "Lab", "pharmacy": "Pharmacy"}[role]).first
        label = opt.inner_text(); pg.select_option("#demo-pick", opt.get_attribute("value")); pg.click("#demo-fill")
        if role == "admin": pg.screenshot(path=f"{OUT}/screenshot_demo_login.png")
        pg.click("#login-form button:not(.pw-toggle)"); pg.wait_for_selector(f"#view-{role}:not([hidden])", timeout=10000); pg.wait_for_timeout(1200)
        print(f"{role:9s} logged in as: {label}")
        if role == "patient":
            pg.wait_for_timeout(800); print("   patient page shows:", pg.inner_text("#p-record")[:160].replace("\n", " | ") if pg.locator("#p-record").count() else "")
            pg.screenshot(path=f"{OUT}/screenshot_dataset_patient.png", full_page=False)
        ctx.close()
    print("errors:", errs); b.close()
