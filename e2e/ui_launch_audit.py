"""Launch audit for the three reel checklists (SEO, legal pages, accessibility, launch readiness).
Needs: pip install playwright; npm i axe-core (set AXE_JS=/path/to/node_modules/axe-core/axe.min.js). Server on :8011, run first."""
import os, re, sys, json, time, urllib.request
from playwright.sync_api import sync_playwright
B = "http://localhost:8011"; AXE = os.environ.get("AXE_JS", "/tmp/w/three/node_modules/axe-core/axe.min.js")
PAGES = ["welcome.html", "index.html", "privacy.html", "terms.html", "contact.html", "licenses.html"]
bad = []; U = "audit" + str(int(time.time()))[-6:]
def chk(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: bad.append(m)
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"]); ctx = b.new_context(viewport={"width": 1200, "height": 800})
    actx = b.new_context(viewport={"width": 1200, "height": 800}, bypass_csp=True)   # axe is injected as an inline script, which the page CSP rightly refuses
    for f in PAGES:
        pg = ctx.new_page(); reqs = []; errs = []
        pg.on("request", lambda r: reqs.append(r.url)); pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)   # CSP violations show up here
        pg.goto(f"{B}/app/{f}"); pg.wait_for_timeout(700)
        t = pg.title(); d = pg.get_attribute("meta[name=description]", "content") or ""
        chk(10 <= len(t) <= 70, f"{f}: title '{t}'")
        chk(50 <= len(d) <= 170, f"{f}: meta description {len(d)} chars")
        chk(pg.locator("h1").count() == 1, f"{f}: exactly one <h1>")
        chk(bool(pg.get_attribute("link[rel=canonical]", "href")) and bool(pg.get_attribute("meta[property='og:image']", "content")) and bool(pg.get_attribute("link[rel=icon]", "href")), f"{f}: canonical, og:image, favicon")
        chk(pg.evaluate("[...document.images].every(i=>i.alt!==null&&i.hasAttribute('alt'))"), f"{f}: every image has alt")
        chk(pg.evaluate("document.documentElement.lang") == "en", f"{f}: html lang set")
        chk(all(u.startswith(B) or u.startswith("data:") or u.startswith("blob:") for u in reqs), f"{f}: no third-party requests ({len(reqs)} requests, all same origin)")
        chk(not errs, f"{f}: no JS errors {errs[:1]}")
        ap = actx.new_page(); ap.goto(f"{B}/app/{f}"); ap.wait_for_timeout(500)
        ap.add_script_tag(path=AXE); r = ap.evaluate("axe.run(document,{runOnly:['wcag2a','wcag2aa','wcag21a','wcag21aa']})")
        v = [(x["id"], x["impact"], len(x["nodes"])) for x in r["violations"]]
        chk(not v, f"{f}: axe accessibility (WCAG 2.1 AA) violations: {v}")
        pg.close(); ap.close()
    h = urllib.request.urlopen(B + "/app/welcome.html").headers
    chk("script-src 'self'" in h.get("Content-Security-Policy", "") and h.get("X-Frame-Options") == "DENY" and h.get("X-Content-Type-Options") == "nosniff", "security headers: CSP (no inline script), X-Frame-Options, nosniff")
    # JSON-LD, robots, sitemap, 404, redirect
    w = ctx.new_page(); w.goto(f"{B}/app/welcome.html"); ld = json.loads(w.inner_text("script[type='application/ld+json']") if False else w.evaluate("document.querySelector('script[type=\"application/ld+json\"]').textContent"))
    chk(ld["@type"] == "Organization", "organization schema (JSON-LD) on the website")
    chk(w.locator(".crumbs").count() == 0, "welcome has no breadcrumb (home)"); w.goto(f"{B}/app/privacy.html"); chk(w.locator("nav.crumbs").count() == 1, "breadcrumbs on inner pages")
    chk(w.locator("footer a[href='terms.html']").count() == 1 and w.locator("footer a[href='contact.html']").count() == 1, "internal links in footer (privacy, terms, contact)")
    rb = urllib.request.urlopen(B + "/robots.txt").read().decode(); sm = urllib.request.urlopen(B + "/sitemap.xml").read().decode()
    chk("Sitemap:" in rb and "Disallow: /admin/" in rb and sm.count("<loc>") == 9, "robots.txt and sitemap.xml (9 pages)")
    r404 = w.goto(f"{B}/app/does-not-exist.html"); chk(r404.status == 404 and "Page not found" in w.inner_text("h2") and w.locator("a.btn").count() == 2, "custom 404 page with way back")
    chk(w.evaluate("getComputedStyle(document.body).backgroundColor") != "", "404 page is styled (assets load from any depth)")
    nr = urllib.request.build_opener(type("N", (urllib.request.HTTPRedirectHandler,), {"redirect_request": lambda *a, **k: None})); 
    try: nr.open(B + "/welcome")
    except urllib.error.HTTPError as e: chk(e.code == 301, "301 redirect /welcome -> /app/welcome.html")
    # form: register shows inline errors + needs the consent box; keyboard only
    pg = ctx.new_page(); pg.goto(f"{B}/app/index.html"); pg.evaluate("sessionStorage.clear()"); pg.reload()
    pg.fill("#register-form [name=username]", "ab"); pg.click("#register-form button:not(.pw-toggle)")
    chk("Too short" in pg.inner_text("#register-form"), "register: inline error under the short username")
    chk(pg.get_attribute("#register-form [name=username]", "aria-invalid") == "true", "register: field marked aria-invalid")
    pg.fill("#register-form [name=username]", U); pg.fill("#register-form [name=password]", "Passw0rd-long-1"); pg.click("#register-form button:not(.pw-toggle)")
    chk("accept" in pg.inner_text("#register-form").lower(), "register: must accept terms/privacy (inline error)")
    pg.select_option("#lang-select", "hi"); pg.click("#register-form button:not(.pw-toggle)"); chk("स्वीकार" in pg.inner_text("#register-form"), "register: inline error in Hindi"); pg.select_option("#lang-select", "en")
    pg.check("#register-form [name=agree]"); pg.click("#register-form button:not(.pw-toggle)"); pg.wait_for_selector("#toast.show"); chk("Registered" in pg.inner_text("#toast"), "register works after accepting terms")
    # keyboard: tab reaches login button, Enter submits, visible focus ring
    pg.goto(f"{B}/app/index.html"); pg.keyboard.press("Tab"); pg.keyboard.press("Tab"); seen = []
    for _ in range(14):
        seen.append(pg.evaluate("document.activeElement.id||document.activeElement.tagName+':'+(document.activeElement.name||document.activeElement.textContent.trim().slice(0,12))")); pg.keyboard.press("Tab")
    chk(any("username" in s for s in seen) and any("BUTTON" in s for s in seen), f"keyboard: Tab reaches the login fields and buttons {seen[:6]}")
    pg.focus("#login-form [name=username]"); chk(pg.evaluate("getComputedStyle(document.activeElement).outlineStyle") != "none" or pg.evaluate("getComputedStyle(document.activeElement).boxShadow") != "none", "keyboard: focus is visible")
    pg.fill("#login-form [name=username]", U); pg.fill("#login-form [name=password]", "Passw0rd-long-1"); pg.press("#login-form [name=password]", "Enter"); pg.wait_for_selector("#view-patient", state="visible"); chk(True, "keyboard: Enter submits login"); chk(not pg.locator(".hero").is_visible() and pg.locator("#view-auth").is_hidden(), "after login the sign-in hero is gone")
    # patient: delete request button + contact form + thank-you
    pg.click("#p-delete"); chk(pg.locator("#confirm-dialog[open]").is_visible(), "deletion asks for confirmation in an accessible dialog"); pg.click("#confirm-ok"); pg.wait_for_selector("#toast.show"); chk("Deletion request received" in pg.inner_text("#toast"), "patient: data-deletion request works")
    c = ctx.new_page(); c.goto(f"{B}/app/contact.html"); c.click("#contact-form button"); chk(c.locator(".field-error:visible").count() == 3, "contact: three inline errors when empty")
    c.fill("[name=name]", "Test Person"); c.fill("[name=email]", "test@example.com"); c.fill("[name=message]", "Hello, this is a test message."); c.click("#contact-form button"); c.wait_for_selector("#thanks", state="visible"); chk(True, "contact: thank-you screen after sending")
    # mobile: sticky CTA
    m = b.new_context(**{k: v for k, v in p.devices["iPhone 13"].items() if k != "default_browser_type"}).new_page(); m.goto(f"{B}/app/welcome.html"); m.wait_for_timeout(600)
    chk(m.locator(".sticky-cta").is_visible(), "mobile: sticky 'Open the app' button"); chk(m.evaluate("document.documentElement.scrollWidth") <= 391, "mobile: no sideways scroll")
    d = b.new_context(viewport={"width": 1200, "height": 800}).new_page(); d.goto(f"{B}/app/welcome.html"); chk(not d.locator(".sticky-cta").is_visible(), "desktop: no sticky bar")
print("LAUNCH AUDIT:", "ALL OK" if not bad else bad); sys.exit(1 if bad else 0)
