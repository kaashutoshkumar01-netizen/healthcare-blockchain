"""Replace the placeholder domain everywhere (canonical, og:url, sitemap, robots, schema).
Usage: python set_domain.py https://health.example.org"""
import sys, glob
new = sys.argv[1].rstrip("/"); old = "https://YOUR-DOMAIN.example"
for f in glob.glob("*.html") + ["sitemap.xml", "robots.txt", "build_pages.py"]:
    s = open(f, encoding="utf8").read()
    if old in s: open(f, "w", encoding="utf8").write(s.replace(old, new)); print("updated", f)
