"""Architecture maps: flat map (click, flows, list) and 3D map (WebGL, click via list, flows). Server on :8011 first."""
import sys
from playwright.sync_api import sync_playwright
B = "http://localhost:8011/app/"; bad = []
def chk(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: bad.append(m)
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"]); errs = []
    pg = b.new_context(viewport={"width": 1280, "height": 900}).new_page()
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto(B + "architecture.html"); pg.wait_for_selector("#svg .node")
    chk(pg.locator("#svg .node").count() == 23, "flat map: 23 boxes")
    pg.locator("#svg .node").first.click(); chk("frontend/js/app.js" in pg.inner_text("#panel") and "async function enter" in pg.inner_text("#panel"), "click a box: shows file, line and real code")
    pg.click("#flows button:has-text('Doctor opens a record')"); chk(pg.locator("#svg .badge").count() == 6 and pg.locator("#svg .node.dim").count() > 10, "flow: numbered steps and the rest dimmed")
    pg.press("#svg .node >> nth=8", "Enter"); chk("Doctor routes" in pg.inner_text("#panel") or "Consent" in pg.inner_text("#panel"), "keyboard Enter opens a box")
    pg.click("#list button >> nth=18"); chk("Hash-chained ledger" in pg.inner_text("#panel") and "is_chain_valid" in pg.inner_text("#panel"), "list button opens the ledger box with is_chain_valid")
    m = b.new_context(viewport={"width": 375, "height": 800}).new_page(); m.goto(B + "architecture.html"); m.wait_for_selector("#svg .node")
    chk(m.evaluate("document.documentElement.scrollWidth") <= 376, "phone: page does not scroll sideways (map scrolls inside its box)")
    g = b.new_context(viewport={"width": 1280, "height": 900}).new_page(); g.on("pageerror", lambda e: errs.append(str(e))); g.goto(B + "architecture3d.html"); g.wait_for_selector("#stage canvas"); g.wait_for_timeout(800)
    chk(g.evaluate("window.__arch3d && window.__arch3d.nodes") == 23, "3D map: 23 blocks built")
    chk(g.evaluate("(()=>{const c=document.querySelector('#stage canvas');return c.width>100&&c.height>100})()"), "3D canvas has size")
    px = g.evaluate("(()=>{const c=document.createElement('canvas');const s=document.querySelector('#stage canvas');c.width=s.width;c.height=s.height;return 1})()"); 
    g.mouse.move(600, 500); g.mouse.down(); g.mouse.move(700, 520, steps=5); g.mouse.up()
    g.click("#flows button:has-text('Grant consent')"); chk("Flow: Grant consent" in g.inner_text("#panel"), "3D: flow selected")
    g.click("#list button >> nth=3"); chk("backend/main.py" in g.inner_text("#panel"), "3D: list opens a block")
    g.screenshot(path="/mnt/user-data/outputs/screenshot_architecture_3d.png"); pg.screenshot(path="/mnt/user-data/outputs/screenshot_architecture_map.png")
    mm = b.new_context(viewport={"width": 1280, "height": 900}).new_page(); mm.on("pageerror", lambda e: errs.append(str(e))); mm.goto(B + "mindmaps.html"); mm.wait_for_selector("#mm .mm-node")
    n0 = mm.locator("#mm .mm-node").count(); chk(n0 >= 5, f"mind map: first level drawn ({n0} nodes)")
    mm.click("#expand"); n1 = mm.locator("#mm .mm-node").count(); chk(n1 > n0 + 20, f"mind map: expand all ({n1} nodes)")
    mm.click("#collapse"); chk(mm.locator("#mm .mm-node").count() == n0, "mind map: collapse back")
    mm.click("#picker button >> nth=1"); mm.wait_for_timeout(200); chk("Proof" in mm.inner_text("#outline") or "proof" in mm.inner_text("#outline"), "mind map: switch to the blockchain concepts map")
    mm.screenshot(path="/mnt/user-data/outputs/screenshot_mindmap.png")
    chk(not errs, f"no JS errors {errs[:2]}")
print("ARCHITECTURE:", "ALL OK" if not bad else bad); sys.exit(1 if bad else 0)
