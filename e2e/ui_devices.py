"""Phone/tablet EMULATION with Playwright device profiles (touch, small screens, rotation).
This is NOT a real device. Run the server on :8011 first. Usage: python e2e/ui_devices.py"""
import json, sys, time, urllib.request
from playwright.sync_api import sync_playwright
B = "http://localhost:8011"
def post(p, d):
    r = urllib.request.Request(B+p, json.dumps(d).encode(), {"Content-Type":"application/json"})
    try: return json.load(urllib.request.urlopen(r))
    except urllib.error.HTTPError as e: return {"err": e.code}
u = "dev" + str(int(time.time()))[-6:]; pw = "Passw0rd-long-1"
post("/auth/register", {"username": u, "password": pw, "role": "patient"})
DEVICES = ["iPhone SE", "iPhone 13", "Pixel 5", "Galaxy S9+", "iPad (gen 7)", "iPad Pro 11", "Galaxy Tab S4"]
bad = []
with sync_playwright() as p:
    for name in DEVICES:
        for land in (False, True):
            dn = name + (" landscape" if land else "")
            if dn not in p.devices: continue
            dev_w = p.devices[dn]["viewport"]["width"]
            ctx = p.chromium.launch().new_context(**{k: v for k, v in p.devices[dn].items() if k != "default_browser_type"})
            pg = ctx.new_page(); pg.goto(B + "/app/")
            pg.fill("#login-form [name=username]", u); pg.fill("#login-form [name=password]", pw)
            pg.tap("#login-form button:not(.pw-toggle)")
            pg.wait_for_selector("#view-patient", state="visible")
            pg.select_option("#lang-select", "hi")
            pg.fill("#login-form [name=username]", "x") if pg.is_visible("#login-form") else None
            m = pg.evaluate("""() => { const de=document.documentElement; const vw=innerWidth;
              const small=[...document.querySelectorAll('button,a,select,input:not([type=hidden])')].filter(e=>e.offsetParent&&(()=>{const r=e.getBoundingClientRect();return r.width<32||r.height<32})()).map(e=>e.id||e.textContent.trim().slice(0,20));
              return {scrollW: de.scrollWidth, vw, small, touch: 'ontouchstart' in window, viewportMeta: !!document.querySelector('meta[name=viewport]')} }""")
            ok = m["scrollW"] <= m["vw"] + 1 and m["vw"] <= dev_w and not m["small"] and m["viewportMeta"] and m["touch"]
            print(f'{dn:28s} {m["vw"]}px  hscroll={"NO" if m["scrollW"]<=m["vw"]+1 else "YES"}  touch={m["touch"]}  small-targets={len(m["small"])} {m["small"][:4]}')
            if not ok: bad.append(dn)
            ctx.browser.close()
print("DEVICE EMULATION:", "ALL OK" if not bad else "PROBLEMS " + str(bad)); sys.exit(1 if bad else 0)
