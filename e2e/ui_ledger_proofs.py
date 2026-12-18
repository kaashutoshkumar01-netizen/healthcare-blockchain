"""Ledger panel: signatures line, Merkle proof checked in the browser, anchor download and verify.
Needs a server on :8011 with admin boss/Adminpass12345 (any database)."""
import json, sys, requests
from playwright.sync_api import sync_playwright
B = "http://localhost:8011/app/index.html"; bad = []
def chk(c, m):
    print(("ok   " if c else "FAIL ") + m)
    if not c: bad.append(m)
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    pg = b.new_context(bypass_csp=True, accept_downloads=True, viewport={"width": 1100, "height": 1500}).new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(B); pg.fill("#login-form [name=username]", "boss"); pg.fill("#login-form [name=password]", "Adminpass12345"); pg.click("#login-form button:not(.pw-toggle)")
    pg.wait_for_selector("#ledger dl"); chk("Signatures" in pg.inner_text("#ledger"), "ledger status shows the signatures line")
    n = int(requests.get("http://localhost:8011/ledger/status").json()["blocks"])
    pg.click("#proof-box summary"); pg.fill("#proof-index", str(n - 1)); pg.click("#proof-form button"); pg.wait_for_selector("#proof-result .badge")
    chk("INCLUDED" in pg.inner_text("#proof-result") and "checked in this browser" in pg.inner_text("#proof-result"), "latest block: proof verified in the browser")
    pg.fill("#proof-index", "0"); pg.click("#proof-form button"); pg.wait_for_function("document.querySelector('#proof-result').innerText.includes('Block 0 ')")
    chk("INCLUDED" in pg.inner_text("#proof-result"), "block 0 (genesis) proof verified")
    pg.fill("#proof-index", str(n + 50)); pg.click("#proof-form button"); pg.wait_for_function("document.querySelector('#proof-result').innerText.includes('No such block')"); chk(True, "unknown block number: clear message")
    pg.click("#anchor-box summary")
    with pg.expect_download() as dl: pg.click("#anchor-get")
    path = dl.value.path(); a = json.load(open(path)); chk(a["height"] >= 0 and len(a["signature"]) > 20, "anchor downloaded")
    pg.set_input_files("#anchor-file", path); pg.wait_for_selector("#anchor-result .badge"); chk("ANCHOR HOLDS" in pg.inner_text("#anchor-result"), "good anchor verifies")
    forged = "/tmp/w/forged_anchor.json"; json.dump(dict(a, head_hash="1" * 64), open(forged, "w")); pg.set_input_files("#anchor-file", forged)
    pg.wait_for_function("document.querySelector('#anchor-result').innerText.includes('FAILS')"); chk(True, "forged anchor is rejected")
    open("/tmp/w/notjson.json", "w").write("nope"); pg.set_input_files("#anchor-file", "/tmp/w/notjson.json"); pg.wait_for_function("document.querySelector('#anchor-result').innerText.includes('not a valid anchor')"); chk(True, "non-anchor file: friendly message")
    m = b.new_context(**{k: v for k, v in p.devices["iPhone SE"].items() if k != "default_browser_type"}, bypass_csp=True).new_page(); m.goto(B)
    m.fill("#login-form [name=username]", "boss"); m.fill("#login-form [name=password]", "Adminpass12345"); m.click("#login-form button:not(.pw-toggle)"); m.wait_for_selector("#ledger dl")
    chk(m.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), "iPhone SE: no sideways scroll")
    chk(not errs, f"no JS errors {errs[:2]}")
print("LEDGER PROOFS:", "ALL OK" if not bad else bad); sys.exit(1 if bad else 0)
