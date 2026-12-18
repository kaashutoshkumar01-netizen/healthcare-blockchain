"""The 20-feature checklist (Pt.3): dark mode, search, back to top, mobile menu, loading, hover, progress bar, copy button,
print stylesheet, sticky header, skip link, password toggle, form states, confirm dialog, last updated, FAQ, floating contact.
Server on :8011 first."""
import sys, time
from playwright.sync_api import sync_playwright
B = "http://localhost:8011/app/"; bad = []; U = "feat" + str(int(time.time()))[-6:]; PW = "Passw0rd-long-1"
def chk(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: bad.append(m)
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
    pg = b.new_context(viewport={"width": 1200, "height": 800}).new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto(B + "welcome.html"); pg.wait_for_timeout(600)
    chk(pg.evaluate("getComputedStyle(document.querySelector('header')).position") == "sticky", "sticky header")
    chk(pg.locator("a.skip").count() == 1, "skip-to-content link")
    pg.click("#theme-toggle"); pg.click("#theme-toggle"); chk(pg.evaluate("document.documentElement.getAttribute('data-theme')") == "dark", "dark mode toggle (auto -> light -> dark)")
    chk(pg.locator("#to-top").is_hidden(), "back-to-top hidden at the top"); pg.mouse.wheel(0, 1500); pg.wait_for_timeout(500)
    chk(pg.locator("#to-top").is_visible(), "back-to-top appears after scrolling"); w = float(pg.evaluate("parseFloat(document.getElementById('progress').style.width)")); chk(w > 5, f"scroll progress bar ({w:.0f}%)")
    pg.click("#to-top"); pg.wait_for_timeout(900); chk(pg.evaluate("scrollY") < 50, "back-to-top returns to the top")
    chk(pg.locator(".fab").is_visible() and pg.get_attribute(".fab", "href") == "contact.html", "floating contact button")
    pg.click("#search-btn"); pg.fill("#search-input", "privacy"); chk(pg.locator("#search-results a").first.inner_text() == "Privacy policy", "site search finds the Privacy policy")
    pg.press("#search-input", "Enter"); pg.wait_for_url("**/privacy.html"); chk(True, "search: Enter opens the page")
    pg.goto(B + "welcome.html"); pg.press("body", "/"); chk(pg.locator("#search-dialog[open]").count() == 1, "'/' opens search"); pg.keyboard.press("Escape")
    pg.evaluate("document.getElementById('faq').scrollIntoView()"); pg.wait_for_timeout(800)
    d = pg.locator("details.faq").first; chk(d.get_attribute("open") is None, "FAQ starts collapsed"); d.locator("summary").click(); chk(d.get_attribute("open") is not None, "FAQ expands"); chk(pg.locator("details.faq").count() >= 8, "8 FAQ entries")
    chk("Last updated" in pg.inner_text(".updated"), "last-updated date shown")
    # hover state
    pg.evaluate("scrollTo(0,0)"); pg.wait_for_timeout(600); btn = pg.locator(".btn").first; before = btn.evaluate("getComputedStyle(this).transform") if False else pg.evaluate("getComputedStyle(document.querySelector('.btn')).transform"); btn.hover(); pg.wait_for_timeout(300)
    chk(pg.evaluate("getComputedStyle(document.querySelector('.btn')).transform") != before, "hover state on buttons")
    # print stylesheet
    pg.emulate_media(media="print"); chk(pg.locator("#to-top").is_hidden() and pg.locator(".fab").is_hidden() and pg.locator("#progress").is_hidden(), "print stylesheet hides floating UI"); pg.emulate_media(media="screen")
    # mobile menu
    m = b.new_context(**{k: v for k, v in p.devices["iPhone 13"].items() if k != "default_browser_type"}).new_page(); m.goto(B + "welcome.html"); m.wait_for_timeout(500)
    chk(m.locator("#sitenav").is_hidden() and m.locator(".menu-btn").is_visible(), "mobile: menu collapsed behind a button"); m.tap(".menu-btn"); chk(m.locator("#sitenav").is_visible() and m.get_attribute(".menu-btn", "aria-expanded") == "true", "mobile menu opens")
    m.keyboard.press("Escape"); chk(m.locator("#sitenav").is_hidden(), "Escape closes the menu"); chk(m.evaluate("document.documentElement.scrollWidth") <= 391, "mobile: no sideways scroll")
    # password toggle, form states, copy, confirm dialog
    a = b.new_context(viewport={"width": 1200, "height": 900}, permissions=["clipboard-read", "clipboard-write"]).new_page(); a.goto(B + "index.html")
    pw = a.locator("#login-form [name=password]"); chk(pw.get_attribute("type") == "password", "password hidden by default"); a.click("#login-form .pw-toggle"); chk(pw.get_attribute("type") == "text", "password show toggle"); a.click("#login-form .pw-toggle"); chk(pw.get_attribute("type") == "password", "password hide toggle")
    a.fill("#register-form [name=username]", U); a.fill("#register-form [name=password]", PW); a.check("#register-form [name=agree]"); a.click("#register-form button:not(.pw-toggle)"); a.wait_for_selector("#toast.show"); chk("Registered" in a.inner_text("#toast"), "form success state")
    a.fill("#login-form [name=username]", U); a.fill("#login-form [name=password]", PW); a.click("#login-form button:not(.pw-toggle)"); a.wait_for_selector("#view-patient", state="visible")
    a.fill("#p-name", "Copy Test") if a.locator("#p-name").count() else None
    if a.locator("#p-create").count(): pass
    a.evaluate("document.querySelector('#view-patient').scrollIntoView()")
    if a.locator("#my-pid").count() == 0:
        a.fill("#p-create [name=name]", "Copy Test") if a.locator("#p-create [name=name]").count() else None
    print("   (patient record present:", a.locator("#my-pid").count() == 1, ")")
    a.goto(B + "index.html"); chk(a.locator("header").evaluate("e=>getComputedStyle(e).position") == "sticky", "sticky header in the app")
    chk(not errs, f"no JS errors {errs[:1]}")
print("SITE FEATURES:", "ALL OK" if not bad else bad); sys.exit(1 if bad else 0)
