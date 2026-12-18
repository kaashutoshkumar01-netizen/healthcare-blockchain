"""WCAG contrast of every palette x theme. Run the server on :8011 first. AA = 4.5:1 for text."""
import sys, re
from playwright.sync_api import sync_playwright
def rgb(s):
    s=s.strip()
    if s.startswith("#"): s=s[1:]; return [int(s[i:i+2],16) for i in (0,2,4)] if len(s)==6 else [int(c*2,16) for c in s]
    return [int(x) for x in re.findall(r"\d+",s)[:3]]
def lum(c):
    r=[x/255 for x in c]; r=[x/12.92 if x<=.03928 else ((x+.055)/1.055)**2.4 for x in r]; return .2126*r[0]+.7152*r[1]+.0722*r[2]
def ratio(a,b):
    l1,l2=sorted([lum(rgb(a)),lum(rgb(b))],reverse=True); return (l1+.05)/(l2+.05)
PAIRS=[("--ink","--card"),("--mute","--card"),("--mute","--bg"),("--accent","--card"),("--on-accent","--accent"),("--danger","--card"),("--hero-ink","--hero-a"),("--hero-ink","--hero-b")]
bad=0
with sync_playwright() as p:
    pg=p.chromium.launch().new_page(); pg.goto("http://localhost:8011/app/")
    for pal in ("clinical","midnight","editorial","mocha"):
        for th in ("light","dark"):
            pg.evaluate("([p,t])=>{const r=document.documentElement;p==='clinical'?r.removeAttribute('data-palette'):r.setAttribute('data-palette',p);r.setAttribute('data-theme',t)}",[pal,th])
            v=pg.evaluate("n=>n.map(x=>getComputedStyle(document.documentElement).getPropertyValue(x).trim())",[x for pr in PAIRS for x in pr])
            out=[]
            for i,(a,b) in enumerate(PAIRS):
                r=ratio(v[2*i],v[2*i+1]); out.append(f"{a[2:]}/{b[2:]} {r:.1f}")
                if r<4.5: bad+=1; out[-1]+=" FAIL"
            print(f"{pal:10s}{th:6s}", " | ".join(out))
print("CONTRAST:", "ALL AA" if not bad else f"{bad} FAILURES"); sys.exit(1 if bad else 0)
