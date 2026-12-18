"""WebKit (Safari engine) check with Selenium. Linux: sudo apt install webkit2gtk-driver xvfb; pip install selenium.
Run the server, create the accounts of ui_walkthrough.py / ui_patient_transparency.py first, then: xvfb-run -a python e2e/ui_webkit.py"""
import time, sys
from selenium import webdriver
from selenium.webdriver.webkitgtk.options import Options
from selenium.webdriver.webkitgtk.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait
import json, urllib.request, urllib.parse
def api(path, data=None, token=None, form=False):
    h = {"Content-Type": "application/json"}
    if token: h["Authorization"] = "Bearer " + token
    body = urllib.parse.urlencode(data).encode() if form else (json.dumps(data).encode() if data is not None else None)
    if form: h["Content-Type"] = "application/x-www-form-urlencoded"
    try: return json.load(urllib.request.urlopen(urllib.request.Request("http://localhost:8011" + path, body, h)))
    except urllib.error.HTTPError as e: return {"err": e.code}
# set up its own accounts: needs the admin 'boss' (Adminpass12345) from create_admin.py
_tok = lambda u, pw: api("/auth/login", {"username": u, "password": pw}, form=True)["access_token"]
api("/admin/users", {"username": "wk_doc", "password": "Passw0rd-long-1", "role": "doctor"}, _tok("boss", "Adminpass12345"))
api("/auth/register", {"username": "pat_one", "password": "Passw0rd-long-1", "role": "patient"})
_pt = _tok("pat_one", "Passw0rd-long-1")
_pid = api("/patients", {"name": "Asha", "age": 30, "gender": "F", "phone": "111"}, _pt).get("patient_id") or (api("/my/export", None, _pt).get("patient") or {}).get("patient_id")
_did = [u["id"] for u in api("/doctors", None, _pt)] if False else None
_docs = api("/doctors", None, _pt); _docs = _docs if isinstance(_docs, list) else []
_did = next((d.get("doctor_id") for d in _docs if d.get("username") == "wk_doc"), None)
if _pid and _did: api("/grant-consent", {"patient_id": _pid, "doctor_id": _did}, _pt)
U="http://localhost:8011/app/"
o=Options(); o.binary_location="/usr/lib/x86_64-linux-gnu/webkit2gtk-4.1/MiniBrowser"; o.add_argument("--automation")
d=webdriver.WebKitGTK(options=o, service=Service(executable_path="/usr/bin/WebKitWebDriver"))
W=lambda f,t=20: WebDriverWait(d,t).until(f)
try:
    d.get(U); d.execute_script("localStorage.clear();sessionStorage.clear()"); d.get(U); time.sleep(1.2)   # let the entrance animation finish
    print("engine:", d.execute_script("return navigator.userAgent")[-60:])
    print("login h2:", d.find_element(By.CSS_SELECTOR,"#view-auth h2").text)
    Select(d.find_element(By.ID,"lang-select")).select_by_value("hi"); print("hindi h2:", d.find_element(By.CSS_SELECTOR,"#view-auth h2").text)
    Select(d.find_element(By.ID,"lang-select")).select_by_value("en")
    d.find_element(By.CSS_SELECTOR,"#login-form [name=username]").send_keys("pat_one"); d.find_element(By.CSS_SELECTOR,"#login-form [name=password]").send_keys("Passw0rd-long-1"); d.find_element(By.CSS_SELECTOR,"#login-form button:not(.pw-toggle)").click()
    W(lambda x: "CONSENT" in x.find_element(By.ID,"p-access").text.upper() or "ACCESS" in x.find_element(By.ID,"p-access").text.upper())
    print("patient name shown:", "Asha" in d.find_element(By.ID,"p-record").text)
    print("access table:", d.find_element(By.CSS_SELECTOR,"#p-access tbody").text.replace("\n"," | ")[:160])
    print("ledger:", d.find_element(By.ID,"ledger").text.replace("\n"," ")[:70])
    d.find_element(By.ID,"theme-toggle").click(); print("theme attr:", d.execute_script("return document.documentElement.getAttribute('data-theme')"))
    # revoke through the UI, then the status must change
    d.find_element(By.CSS_SELECTOR,"#p-consent button[data-act=revoke]").click(); W(lambda x: x.find_element(By.ID,"confirm-ok").is_displayed()); d.find_element(By.ID,"confirm-ok").click()
    W(lambda x: "REVOKED" in x.find_element(By.ID,"p-consents").text); print("revoke works: REVOKED shown")
    d.find_element(By.ID,"logout").click(); W(lambda x: x.find_element(By.ID,"view-auth").is_displayed()); print("logout ok")
    d.save_screenshot("webkit.png"); print("WEBKIT: ALL OK")
except Exception:
    print("PAGE STATE:", d.execute_script("return document.body.innerText").replace("\n"," | ")[:600]); raise
finally:
    d.quit()
