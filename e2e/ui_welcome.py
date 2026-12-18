"""3D website check: WebGL canvas draws, palette recolours it, Hindi works, no JS errors, no sideways scroll on phones/tablets.
Run the server on :8011 first."""
import sys
from playwright.sync_api import sync_playwright
U = "http://localhost:8011/app/welcome.html"
bad = []
def chk(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: bad.append(m)
def painted(pg):
    # read canvas pixels through a screenshot of the element: count distinct non-background pixels
    from PIL import Image; import io
    im = Image.open(io.BytesIO(pg.locator("#scene3d").screenshot())).convert("RGB")
    px = im.resize((60, 40)).getdata(); return len(set(px))
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    pg = b.new_page(viewport={"width": 1200, "height": 760}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto(U); pg.wait_for_selector("#scene3d[data-ready='1']", timeout=15000)
    chk(pg.locator("#scene3d canvas").count() == 1, "WebGL canvas created")
    pg.wait_for_timeout(800); a = painted(pg); chk(a > 40, f"canvas shows a 3D picture ({a} distinct colours)")
    shot1 = pg.locator("#scene3d").screenshot(); pg.wait_for_timeout(700); shot2 = pg.locator("#scene3d").screenshot(); chk(shot1 != shot2, "scene is animating")
    pg.screenshot(path="/mnt/user-data/outputs/screenshot_3d_clinical.png")
    pg.select_option("#palette-select", "editorial"); pg.wait_for_timeout(900); shot3 = pg.locator("#scene3d").screenshot(); chk(shot3 != shot2, "palette change recolours the 3D scene")
    pg.screenshot(path="/mnt/user-data/outputs/screenshot_3d_editorial.png")
    pg.select_option("#lang-select", "hi"); pg.wait_for_timeout(300); chk("मरीज़" in pg.inner_text(".steps"), "Hindi text on the website")
    pg.select_option("#lang-select", "en")
    pg.evaluate("window.scrollTo(0, 900)"); pg.wait_for_timeout(900); chk(pg.locator(".tilt").first.is_visible(), "scroll reveal shows the role cards")
    pg.locator(".tilt").first.hover(); pg.wait_for_timeout(300); chk("rotate" in (pg.locator(".tilt").first.get_attribute("style") or ""), "3D tilt on hover")
    pg.screenshot(path="/mnt/user-data/outputs/screenshot_3d_roles.png")
    chk(not errs, "no JS errors " + str(errs[:2]))
    pg.goto(U); pg.click("text=Open the app >> nth=0"); chk(pg.url.endswith("/app/index.html") or pg.url.endswith("/app/"), "Open the app link works")
    # reduced motion: still image, no animation loop
    rm = b.new_context(reduced_motion="reduce", viewport={"width": 1200, "height": 760}).new_page(); rm.goto(U); rm.wait_for_selector("#scene3d[data-ready='1']", timeout=15000); rm.wait_for_timeout(500)
    s1 = rm.locator("#scene3d").screenshot(); rm.wait_for_timeout(600); chk(s1 == rm.locator("#scene3d").screenshot(), "reduced motion: scene stays still")
    # phones / tablets (emulated)
    for name in ["iPhone SE", "Pixel 5", "iPad (gen 7)", "iPad Pro 11 landscape", "Galaxy Tab S4"]:
        ctx = b.new_context(**{k: v for k, v in p.devices[name].items() if k != "default_browser_type"}); d = ctx.new_page(); d.goto(U); d.wait_for_selector("#scene3d[data-ready='1']", timeout=15000)
        w = p.devices[name]["viewport"]["width"]; sw = d.evaluate("document.documentElement.scrollWidth"); chk(sw <= w + 1, f"{name}: no sideways scroll ({sw}px of {w}px)")
        if name == "iPhone SE": d.screenshot(path="/mnt/user-data/outputs/screenshot_3d_phone.png")
print("WEBSITE 3D:", "ALL OK" if not bad else bad); sys.exit(1 if bad else 0)
