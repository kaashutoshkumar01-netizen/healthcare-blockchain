"""Browser test: silent refresh, forgot/reset password (reads the link from uv.log), password change ends the other device.
Run the server from this folder with output to uv.log:  APP_BASE_URL=http://localhost:8001 python -m uvicorn main:app --port 8011 > uv.log 2>&1
(Playwright: pip install playwright; playwright install chromium)"""
import re,time
from playwright.sync_api import sync_playwright
U="http://localhost:8011/app/"
with sync_playwright() as pw:
    b=pw.chromium.launch(); pg=b.new_page(); errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto(U); pg.evaluate("sessionStorage.clear()"); pg.reload()
    pg.fill("#register-form [name=username]","mailuser"); pg.fill("#register-form [name=password]","StartPassword123"); pg.fill("#register-form [name=email]","mail@example.com"); pg.check("#register-form [name=agree]"); pg.click("#register-form button:not(.pw-toggle)"); pg.wait_for_selector("#toast.good")
    pg.fill("#login-form [name=username]","mailuser"); pg.fill("#login-form [name=password]","StartPassword123"); pg.click("#login-form button:not(.pw-toggle)"); pg.wait_for_selector("#view-patient:not([hidden])")
    # 1) background refresh: corrupt the access token, then use the app
    pg.evaluate("sessionStorage.setItem('hb_token','x.y.z')"); pg.reload(); pg.wait_for_timeout(500)
    pass
    pg.wait_for_selector("#view-patient:not([hidden])"); print("refreshed silently, app shown")
    # 2) refresh token rotated in storage
    r1=pg.evaluate("sessionStorage.getItem('hb_refresh')"); pg.evaluate("sessionStorage.setItem('hb_token','x.y.z')"); pg.reload(); pg.wait_for_selector("#view-patient:not([hidden])")
    r2=pg.evaluate("sessionStorage.getItem('hb_refresh')"); print("refresh token rotated:", r1!=r2)
    # 3) forgot password through the UI; read the DEV-mode link from the server log
    pg.click("#logout"); pg.click("#show-forgot"); pg.fill("#forgot-form [name=email]","mail@example.com"); pg.click("#forgot-form button"); pg.wait_for_selector("dialog.otp-glass[open]"); print("forgot: code screen opened")
    time.sleep(0.5); log=open("/tmp/w/uv.log").read(); code=re.findall(r"mail@example.com[^\n]*?\| code (\d{6})",log)[-1]; print("code in server log: yes")
    pg.keyboard.type(code); pg.click(".otp-go"); pg.wait_for_selector("#reset-form:not([hidden])")
    pg.fill("#reset-form [name=password]","BrandNewPassword99"); pg.click("#reset-form button:not(.pw-toggle)"); pg.wait_for_selector("#toast.good"); print("reset:",pg.inner_text("#toast"))
    pg.fill("#login-form [name=username]","mailuser"); pg.fill("#login-form [name=password]","StartPassword123"); pg.click("#login-form button:not(.pw-toggle)"); pg.wait_for_selector("#toast.err"); print("old password:",pg.inner_text("#toast"))
    pg.fill("#login-form [name=password]","BrandNewPassword99"); pg.click("#login-form button:not(.pw-toggle)"); pg.wait_for_selector("#view-patient:not([hidden])"); print("new password login ok")
    # 4) change password on one 'device' ends the other
    ctx2=b.new_context(); p2=ctx2.new_page(); p2.goto(U); p2.fill("#login-form [name=username]","mailuser"); p2.fill("#login-form [name=password]","BrandNewPassword99"); p2.click("#login-form button:not(.pw-toggle)"); p2.wait_for_selector("#view-patient:not([hidden])")
    pg.click("#view-account summary"); pg.fill("#pw-old","BrandNewPassword99"); pg.fill("#pw-new","ThirdPassword12345"); pg.click("#pw-form button:not(.pw-toggle)"); pg.wait_for_selector("#view-auth:not([hidden])")
    p2.click("#p-consent button[data-act=grant]") if False else None
    p2.evaluate("sessionStorage.setItem('hb_token','x.y.z')"); p2.reload(); p2.wait_for_timeout(1500)
    print("other device after password change:", "logged out" if p2.evaluate("!document.querySelector('#view-auth').hidden") else "STILL LOGGED IN")
    print("js errors:",errs)
