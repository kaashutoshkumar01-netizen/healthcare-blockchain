"""6-digit code screen in the real Forgot-password flow (server-emailed code, wrong code refused, right code opens the new-password form).
Server on :8011 started with its log in /tmp/w/uv.log (dev mode prints the code there)."""
import re, sys, time
from playwright.sync_api import sync_playwright
B = "http://localhost:8011/app/"; bad = []; PW = "Passw0rd-long-1"
def chk(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: bad.append(m)
def vals(pg): return pg.eval_on_selector_all(".otp-boxes input", "e=>e.map(x=>x.value).join('')")
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    ctx = b.new_context(viewport={"width": 1200, "height": 800}, bypass_csp=True, permissions=["clipboard-read", "clipboard-write"])
    # real flow: register with email, forgot password, read the code from the server log, verify, set new password, log in
    U = "otp" + str(int(time.time()))[-6:]; EM = U + "@example.com"; log0 = open("/tmp/w/uv.log").read().count("code ")
    a = ctx.new_page(); a.on("pageerror", lambda e: errs.append(str(e))); a.goto(B + "index.html")
    a.fill("#register-form [name=username]", U); a.fill("#register-form [name=password]", PW); a.fill("#register-form [name=email]", EM); a.check("#register-form [name=agree]"); a.click("#register-form button:not(.pw-toggle)"); a.wait_for_selector("#toast.good")
    a.click("#show-forgot"); a.fill("#forgot-form [name=email]", EM); a.click("#forgot-form button"); a.wait_for_selector("dialog.otp-glass[open]")
    chk(a.locator(".otp-boxes input").count() == 6, "6 digit boxes (not 4)")
    time.sleep(0.5); logs = open("/tmp/w/uv.log").read(); m = re.findall(rf"{re.escape(EM)}:.*\| code (\d{{6}})", logs); code = m[-1] if m else None
    chk(bool(code), f"server emailed (logged) a 6-digit code {code}")
    wrong = "000000" if code != "000000" else "000001"
    for ch in wrong: a.keyboard.type(ch)
    a.click(".otp-go"); a.wait_for_selector(".otp-status.err", timeout=8000); chk("not correct" in a.inner_text(".otp-status"), "real server: wrong code is refused")
    for ch in code: a.keyboard.type(ch)
    a.click(".otp-go"); a.wait_for_selector(".otp-card.success", timeout=8000); a.wait_for_selector("dialog.otp-glass", state="detached")
    chk(a.locator("#reset-form").is_visible(), "right code opens the new-password form")
    a.fill("#reset-form [name=password]", "BrandNewPass12345"); a.click("#reset-form button:not(.pw-toggle)"); a.wait_for_selector("#toast.good")
    a.fill("#login-form [name=username]", U); a.fill("#login-form [name=password]", "BrandNewPass12345"); a.click("#login-form button:not(.pw-toggle)"); a.wait_for_selector("#view-patient", state="visible"); chk(True, "signed in with the new password")
    chk(not [e for e in errs if "400" not in e and "404" not in e], f"no JS errors {errs[:2]}")
print("OTP:", "ALL OK" if not bad else bad); sys.exit(1 if bad else 0)
