import time
HP="hist_pat"+time.strftime("%H%M%S")
"""Browser test: patient sees who accessed the record (read from the ledger) and downloads their data.
Needs the walkthrough accounts first (run ui_walkthrough.py once on a fresh server)."""
import json
from playwright.sync_api import sync_playwright
U="http://localhost:8011/app/"; PW="Passw0rd-long-1"
with sync_playwright() as pw:
    b=pw.chromium.launch(); ctx=b.new_context(accept_downloads=True,viewport={"width":1000,"height":1500}); pg=ctx.new_page(); errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto(U); pg.evaluate("sessionStorage.clear()")
    # patient_a from the walkthrough: log in via API-created accounts (reset lock by restarting not needed: use new patient)
    pg.reload(); pg.fill("#register-form [name=username]",HP); pg.fill("#register-form [name=password]",PW); pg.check("#register-form [name=agree]"); pg.click("#register-form button:not(.pw-toggle)"); pg.wait_for_selector("#toast.good")
    pg.fill("#login-form [name=username]",HP); pg.fill("#login-form [name=password]",PW); pg.click("#login-form button:not(.pw-toggle)"); pg.wait_for_selector("#p-create:not([hidden])")
    pg.fill("#p-create [name=name]","Hema"); pg.fill("#p-create [name=age]","29"); pg.fill("#p-create [name=phone]","555"); pg.click("#p-create button"); pg.wait_for_selector("#p-record dl"); pid=pg.inner_text("#p-record dd b")
    pg.select_option("#p-doctor",index=0); pg.click("#p-consent button[data-act=grant]"); pg.wait_for_selector("#p-consents .GRANTED")
    pg.click("#logout"); pg.fill("#login-form [name=username]","doctor_a"); pg.fill("#login-form [name=password]",PW); pg.click("#login-form button:not(.pw-toggle)"); pg.wait_for_selector("#d-open")
    pg.fill("#d-pid",pid); pg.click("#d-open button"); pg.wait_for_selector("#d-result .ok")
    pg.fill("#e-pid",pid); pg.fill("#e-reason","unconscious patient, no ID"); pg.click("#d-emergency button"); pg.wait_for_selector("#e-result .badge")
    pg.click("#logout"); pg.fill("#login-form [name=username]",HP); pg.fill("#login-form [name=password]",PW); pg.click("#login-form button:not(.pw-toggle)"); pg.wait_for_selector("#p-access tbody tr")
    pg.wait_for_function("document.querySelector('#p-access').innerText.includes('ACCESS GRANTED')")
    print("ACCESS HISTORY:"); print(pg.inner_text("#p-access tbody"))
    pg.click("#p-access [data-verify-block]"); pg.wait_for_selector("#toast.good",timeout=8000); assert 'is in the ledger' in pg.inner_text('#toast'); print("verify button: entry proven in the ledger (checked in browser)")
    with pg.expect_download() as d: pg.click("#p-export")
    path=d.value.path(); data=json.load(open(path)); print("download:",d.value.suggested_filename, list(data.keys()), "name:",data["patient"]["name"], "access rows:",len(data["access_history"]))
    unlabeled=pg.evaluate("[...document.querySelectorAll('input,select,textarea')].filter(e=>!e.closest('label') && !e.getAttribute('aria-label') && e.type!='hidden').map(e=>e.id||e.name)")
    print("form fields without a label:",unlabeled)
    pg.screenshot(path="history.png",full_page=True); print("js errors:",errs)
