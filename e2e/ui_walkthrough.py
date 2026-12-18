"""Browser walk-through of all six roles (needs: pip install playwright; playwright install chromium).
Start a FRESH server first, with a fresh admin:
    cd backend && python create_admin.py boss      # password: Adminpass12345
    python -m uvicorn main:app --port 8011
Then:  python e2e/ui_walkthrough.py     (prints each step; no output errors = pass)
"""
from playwright.sync_api import sync_playwright
U="http://localhost:8011/app/"; PW="Passw0rd-long-1"
def login(pg,u,p=PW):
    pg.goto(U); pg.evaluate("sessionStorage.clear()"); pg.reload()
    pg.fill("#login-form [name=username]",u); pg.fill("#login-form [name=password]",p); pg.click("#login-form button:not(.pw-toggle)")
def out(label,v): print(f"{label}: {v}")
with sync_playwright() as pw:
    b=pw.chromium.launch(); pg=b.new_context(bypass_csp=True,viewport={"width":1000,"height":1400}).new_page();   # bypass_csp only because Playwright waits use string eval; the CSP itself is checked in ui_launch_audit.py
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e))); pg.on("dialog",lambda d:d.accept())   # confirm dialogs are answered explicitly below
    # ADMIN
    login(pg,"boss","Adminpass12345"); pg.wait_for_selector("#a-users")
    for name,role in [("doctor_a","doctor"),("lab_a","lab"),("pharm_a","pharmacy"),("insur_a","insurance")]:
        pg.fill("#a-user",name); pg.fill("#a-pass",PW); pg.select_option("#a-role",role); pg.click("#a-create button:not(.pw-toggle)"); pg.wait_for_function(f"document.querySelector('#a-users').innerText.includes('{name}')")
    out("users",pg.inner_text("#a-users tbody").replace("\n"," ").replace("\t"," ")[:160])
    pg.click("#a-import"); pg.click("#confirm-ok"); pg.wait_for_function("document.querySelector('#a-stats').innerText.includes('55500')",timeout=120000); out("stats",pg.inner_text("#a-stats").replace("\n"," "))
    pg.click("[data-emerg]"); pg.wait_for_selector("text=On · turn off"); out("emergency toggle","on")
    # PATIENT
    login(pg,"x"); 
    pg.goto(U); pg.evaluate("sessionStorage.clear()"); pg.reload()
    pg.fill("#register-form [name=username]","patient_a"); pg.fill("#register-form [name=password]",PW); pg.check("#register-form [name=agree]"); pg.click("#register-form button:not(.pw-toggle)"); pg.wait_for_selector("#toast.show")
    login(pg,"patient_a"); pg.wait_for_selector("#p-create:not([hidden])")
    pg.fill("#p-create [name=name]","Asha"); pg.fill("#p-create [name=age]","34"); pg.fill("#p-create [name=phone]","999"); pg.click("#p-create button"); pg.wait_for_selector("#p-record dl")
    pid=pg.inner_text("#p-record dd b"); out("patient id",pid)
    opts=pg.eval_on_selector_all("#p-doctor option","o=>o.map(x=>[x.value,x.text])"); out("staff options",[o[1] for o in opts])
    # lab denied before consent, then grant to all 4
    def grant_all():
        for v,t in opts:
            pg.select_option("#p-doctor",v); pg.click("#p-consent button[data-act=grant]"); pg.wait_for_timeout(500)
    # --- lab without consent
    login(pg,"lab_a"); pg.wait_for_selector("#l-open"); pg.fill("#l-pid",pid); pg.click("#l-open button"); pg.wait_for_selector("#l-msg .bad"); out("lab no consent",pg.inner_text("#l-msg"))
    login(pg,"patient_a"); pg.wait_for_selector("#p-consent"); grant_all(); out("consents",pg.inner_text("#p-consents tbody").replace("\n"," ").replace("\t"," "))
    # --- lab
    login(pg,"lab_a"); pg.fill("#l-pid",pid); pg.click("#l-open button"); pg.wait_for_selector("#l-msg .ok"); pg.fill("#l-test","Blood sugar"); pg.fill("#l-result","110 mg/dL"); pg.click("#l-add button"); pg.wait_for_function("document.querySelector('#l-table').innerText.includes('Blood sugar')"); out("lab ok","result saved")
    # --- doctor
    login(pg,"doctor_a"); pg.wait_for_selector("#d-open"); pg.fill("#d-pid",pid); pg.click("#d-open button"); pg.wait_for_selector("#d-more:not([hidden])"); out("doctor sees lab",pg.inner_text("#d-lab tbody").replace("\n"," ").replace("\t"," "))
    pg.fill("#rx-med","Metformin"); pg.fill("#rx-dose","500mg twice daily"); pg.click("#d-prescribe button"); pg.wait_for_function("document.querySelector('#d-rx').innerText.includes('Metformin')"); out("prescribed","ok")
    pg.fill("#e-pid",pid); pg.fill("#e-reason","unconscious patient in ER"); pg.click("#d-emergency button"); pg.wait_for_selector("#e-result .badge"); out("emergency",pg.inner_text("#e-result").replace("\n"," ")[:70])
    # --- pharmacy
    login(pg,"pharm_a"); pg.wait_for_selector("#ph-open"); pg.fill("#ph-pid",pid); pg.click("#ph-open button"); pg.wait_for_selector("[data-dispense]"); pg.click("[data-dispense]"); pg.wait_for_function("document.querySelector('#ph-table').innerText.includes('DISPENSED')"); out("pharmacy","dispensed")
    # --- patient claim
    login(pg,"patient_a"); pg.wait_for_selector("#p-claim"); pg.fill("#c-amount","2500"); pg.fill("#c-desc","Diabetes check-up"); pg.click("#p-claim button"); pg.wait_for_function("document.querySelector('#p-claims').innerText.includes('SUBMITTED')")
    out("patient sees lab",pg.inner_text("#p-lab tbody").replace("\n"," ").replace("\t"," ")); out("patient sees rx",pg.inner_text("#p-rx tbody").replace("\n"," ").replace("\t"," "))
    # --- insurance
    login(pg,"insur_a"); pg.wait_for_selector("#i-open"); pg.fill("#i-pid",pid); pg.click("#i-open button"); pg.wait_for_selector("[data-decide=APPROVED]"); pg.click("[data-decide=APPROVED]"); pg.wait_for_function("document.querySelector('#i-table').innerText.includes('APPROVED')"); out("insurance","approved")
    pg.screenshot(path="insurance.png",full_page=True)
    # --- doctor research + revoke -> denied
    login(pg,"patient_a"); pg.wait_for_selector("#p-consent"); pg.select_option("#p-doctor",opts[0][0]); pg.click("#p-consent button[data-act=revoke]"); pg.click("#confirm-ok"); pg.wait_for_selector("#p-consents .REVOKED")
    login(pg,"doctor_a"); pg.fill("#d-pid",pid); pg.click("#d-open button"); pg.wait_for_selector("#d-result .bad"); out("doctor after revoke",pg.inner_text("#d-result"))
    pg.wait_for_selector("#r-table tbody tr td"); out("research",pg.inner_text("#r-page"))
    # --- logout revokes token
    tok=pg.evaluate("sessionStorage.getItem('hb_token')"); pg.click("#logout"); pg.wait_for_selector("#view-auth:not([hidden])")
    status=pg.evaluate("(t)=>fetch('/doctor/dashboard',{headers:{Authorization:'Bearer '+t}}).then(r=>r.status)",tok); out("old token after logout",status)
    # --- rate limit via UI
    pg.goto(U); pg.evaluate("sessionStorage.clear()"); pg.reload()
    for i in range(6):
        pg.fill("#login-form [name=username]","patient_a"); pg.fill("#login-form [name=password]","wrong-password-x"); pg.click("#login-form button:not(.pw-toggle)"); pg.wait_for_selector("#toast.show"); pg.wait_for_timeout(250)
    out("rate limit toast",pg.inner_text("#toast"))
    # admin screenshot + ledger
    login(pg,"boss","Adminpass12345"); pg.wait_for_selector("#a-users"); pg.wait_for_timeout(800); pg.screenshot(path="admin.png",full_page=True)
    out("ledger",pg.inner_text("#ledger").replace("\n"," ")[:90])
    out("js errors",errs); b.close()
