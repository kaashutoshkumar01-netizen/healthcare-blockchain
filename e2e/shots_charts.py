import sys
from playwright.sync_api import sync_playwright
O="/mnt/user-data/outputs/"
with sync_playwright() as p:
    b=p.chromium.launch(); res=[]
    def run(user,pw,sel,name,theme="light",w=1200,lang=None):
        c=b.new_context(viewport={"width":w,"height":900},bypass_csp=True); pg=c.new_page()
        pg.add_init_script(f"try{{localStorage.setItem('hb_theme','{theme}')}}catch(e){{}}")
        pg.goto("http://localhost:8011/app/index.html"); pg.evaluate(f"document.documentElement.setAttribute('data-theme','{theme}')")
        if lang: pg.evaluate(f"localStorage.setItem('hb_lang','{lang}')")
        pg.fill("#login-form [name=username]",user); pg.fill("#login-form [name=password]",pw); pg.click("#login-form button:not(.pw-toggle)")
        pg.wait_for_selector(sel+" svg"); pg.wait_for_timeout(900)
        pg.locator(sel).first.scroll_into_view_if_needed(); pg.wait_for_timeout(500)
        pg.locator(sel.rsplit(" ",1)[0] if False else "#r-charts" if "ch-r" in sel else ".chart-grid:visible").first.screenshot(path=O+name)
        # axe
        pg.add_script_tag(path="/tmp/w/user/fixed/healthcare-blockchain/frontend/node_modules/axe-core/axe.min.js") if False else None
    run("docapp","Passw0rd-long-1","#ch-r-cond","screenshot_charts_research_light.png")
    run("docapp","Passw0rd-long-1","#ch-r-cond","screenshot_charts_research_dark.png","dark")
    run("boss","Adminpass12345","#ch-a-roles","screenshot_charts_admin.png")
print("done")
