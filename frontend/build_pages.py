"""Builds the small static pages (privacy, terms, contact, 404) from one template so header, footer, meta tags and
breadcrumbs stay identical. Run: python build_pages.py"""
import os
SITE = os.environ.get("SITE_URL", "https://YOUR-DOMAIN.example")   # replace at deployment (canonical + sitemap + og:url)
HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{site}/app/{file}">
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<link rel="icon" href="favicon.ico" sizes="any">
<link rel="apple-touch-icon" href="apple-touch-icon.png">
<link rel="manifest" href="manifest.webmanifest">
<meta name="theme-color" content="#0d2b45">
<meta property="og:title" content="{title}"><meta property="og:description" content="{desc}"><meta property="og:type" content="website">
<meta property="og:url" content="{site}/app/{file}"><meta property="og:image" content="{site}/app/og-image.png"><meta name="twitter:card" content="summary_large_image">
{robots}<link rel="stylesheet" href="css/tokens.css">
<link rel="stylesheet" href="css/style.css">
<link rel="stylesheet" href="css/welcome.css">
<script src="js/theme.js"></script>
</head>
<body class="site">
<a class="skip" href="#top">Skip to content</a>
<header>
  <h1><a class="brand" href="welcome.html"><svg class="mark" viewBox="0 0 32 32" width="28" height="28" aria-hidden="true"><rect x="2" y="12" width="8" height="8" rx="2"/><rect x="12" y="12" width="8" height="8" rx="2"/><rect x="22" y="12" width="8" height="8" rx="2"/><path d="M10 16h2M20 16h2"/></svg>Healthcare Blockchain</a></h1>
  <button class="menu-btn" type="button" aria-expanded="false" aria-controls="sitenav">Menu</button>
  <nav id="sitenav" class="sitenav" aria-label="Main"><a href="welcome.html">Website</a><a href="index.html">App</a><a href="privacy.html">Privacy policy</a><a href="terms.html">Terms of service</a><a href="contact.html">Contact</a><button id="search-btn" class="ghost" type="button" aria-label="Search">Search</button></nav>
  <div class="tools"><select id="palette-select" aria-label="Palette"><option value="clinical">Clinical</option><option value="midnight">Midnight</option><option value="editorial">Editorial</option><option value="mocha">Mocha</option></select><select id="lang-select" aria-label="Language"></select><button id="theme-toggle" class="ghost" type="button">Theme: auto</button></div>
</header>
<main id="top" tabindex="-1" class="doc">
{crumbs}
"""
FOOT = """</main>
<p class="updated">Last updated: 24 October 2026</p>
<footer class="sitefoot"><a href="welcome.html">Website</a> · <a href="index.html">Open the app</a> · <a href="privacy.html">Privacy policy</a> · <a href="terms.html">Terms of service</a> · <a href="contact.html">Contact</a> · <a href="licenses.html">Licences</a></footer>
<script src="js/site.js"></script>
<script src="js/config.js"></script>
<script src="js/i18n.js"></script>
{script}</body>
</html>
"""
def crumbs(name): return f'<nav class="crumbs" aria-label="Breadcrumb"><a href="welcome.html">Website</a> <span aria-hidden="true">/</span> <span aria-current="page">{name}</span></nav>'
PAGES = {}
PAGES["privacy.html"] = ("Privacy policy", "How the Healthcare Blockchain project handles personal and health data: what is stored, who can see it, and how to delete it.", """<h2>Privacy policy</h2>
<p class="hint">Last updated 24 October 2026. This is a college project, not a commercial service. This text is a plain-language template and has not been reviewed by a lawyer.</p>
<h3>What we store</h3>
<p>Your username, a hashed password and, if you add one, your email. For patients: name, age, gender and phone, plus the consent, lab, prescription and insurance entries made about you.</p>
<h3>Who can see it</h3>
<p>Only people you allow. Doctors, labs, pharmacies and insurers see nothing until you grant access, and you can take it back. A doctor with emergency permission can open a record for a stated reason; this is logged and shown to you. Administrators manage accounts and cannot read patient records.</p>
<h3>The ledger</h3>
<p>Every consent change and access is written to a hash-chained ledger. The ledger holds event types and numeric ids, not names, so it can stay intact when personal data is erased.</p>
<h3>Location</h3>
<p>Location is optional and only used when you press a button. Your own location stays in your browser: it is used to sort doctors by distance or to open a map search in a new tab, and it is not sent to this server or written to the ledger. A doctor may choose to publish a clinic name, city and map point; that is shown to signed-in patients.</p>
<h3>Cookies and browser storage</h3>
<p>This site sets no cookies. Your browser keeps a login token for the current tab, and remembers your language, theme and palette on your device. There is no advertising, no analytics and no third-party script, so no cookie banner is needed.</p>
<h3>Children</h3>
<p>If the patient is under 18, a parent or guardian must create and manage the record and give consent on the child's behalf.</p>
<h3>Your rights</h3>
<p>You can download everything held about you (button "Download my data") and ask for your personal data to be deleted (button "Request deletion of my data"). Deletion removes your name, age, gender, phone and email and closes the account; ledger entries stay, but they contain only ids.</p>
<h3>Contact</h3>
<p>Questions or requests: <a href="contact.html">contact page</a>.</p>
""")
PAGES["terms.html"] = ("Terms of service", "Terms for using the Healthcare Blockchain demo: what it is, what it is not, and the rules for using it.", """<h2>Terms of service</h2>
<p class="hint">Last updated 24 October 2026. College project template, not reviewed by a lawyer.</p>
<h3>What this is</h3>
<p>A demonstration of consent-controlled health records on a hash-chained ledger. It is not a medical device and must not be used for real treatment decisions.</p>
<h3>Your account</h3>
<p>Keep your password private. Accounts for doctors, labs, pharmacies, insurers and admins are created by an administrator. Misuse, such as trying to read records without consent, can lead to the account being disabled.</p>
<h3>Payments and refunds</h3>
<p>There are no payments, subscriptions, fees or hidden charges, so no refund policy applies.</p>
<h3>No promises</h3>
<p>The service is provided as it is. Data in a demo may be reset. Do not enter real patient data unless the project owners have set the service up for that purpose.</p>
<h3>Changes</h3>
<p>These terms may change; the date above shows the latest version.</p>
""")
PAGES["contact.html"] = ("Contact the project team", "Contact the Healthcare Blockchain project team at DSATM, Bengaluru.", """<h2>Contact</h2>
<p>Send us a message and an administrator will read it. Use this page for questions, privacy requests, or to report a problem.</p>
<form id="contact-form" novalidate>
  <div class="hp" aria-hidden="true"><label>Leave this empty <input name="website" tabindex="-1" autocomplete="off"></label></div>
  <label>Your name <input name="name" required minlength="2" maxlength="80" autocomplete="name"><span class="field-error" role="alert"></span></label>
  <label>Your email <input name="email" type="email" required autocomplete="email"><span class="field-error" role="alert"></span></label>
  <label>Message <textarea name="message" required minlength="10" maxlength="2000"></textarea><span class="field-error" role="alert"></span></label>
  <button>Send message</button>
</form>
<div id="thanks" class="card thanks" hidden role="status"><h3>Thank you</h3><p>Your message was received. We will reply by email.</p><p><a href="welcome.html">Back to the website</a></p></div>
<p id="contact-info" hidden><span class="mail">Email: <a href="#"></a></span> <span class="addr"></span></p>
<h3>Who we are</h3>
<p>Team: Ashutosh Kumar, Pratik Patil, Yashaswini Kulkarni, Swayam Waghe. Department of CSE (ICB), Dayananda Sagar Academy of Technology and Management, Bengaluru, India.</p>
""")
PAGES["licenses.html"] = ("Licences and third-party code", "Third-party software used by the Healthcare Blockchain frontend and backend, with licences.", """<h2>Licences</h2>
<p>The page loads nothing from other websites. The only third-party code in the browser is bundled in the project:</p>
<ul><li><b>three.js</b> (3D scene), MIT licence, copyright the three.js authors. Licence text: <a href="vendor/three.LICENSE">vendor/three.LICENSE</a>.</li></ul>
<p>Fonts are the ones already on your device (no web fonts). Icons and the logo are drawn in the page and were made for this project. The backend uses open-source Python packages listed in <code>requirements.txt</code>.</p>
""")
PAGES["404.html"] = ("Page not found", "This page does not exist. Go back to the Healthcare Blockchain website or open the app.", """<h2>Page not found</h2>
<p>The page you asked for does not exist or has moved.</p>
<p class="cta"><a class="btn" href="/app/welcome.html">Back to the website</a><a class="btn" href="/app/index.html">Open the app</a></p>
""")
for f, (title, desc, body) in PAGES.items():
    robots = '<meta name="robots" content="noindex">\n' if f == "404.html" else ""
    script = '<script src="js/contact.js"></script>\n' if f == "contact.html" else ""
    html = HEAD.format(title=title, desc=desc, file=f, site=SITE, robots=robots, crumbs=crumbs(title)) + body + FOOT.format(script=script)
    if f == "404.html":   # absolute asset paths so it works at any URL depth
        html = html.replace('<a href="welcome.html">Website</a><a href="index.html">App</a><a href="privacy.html">Privacy policy</a><a href="terms.html">Terms of service</a><a href="contact.html">Contact</a>', '<a href="/app/welcome.html">Website</a><a href="/app/index.html">App</a><a href="/app/privacy.html">Privacy policy</a><a href="/app/terms.html">Terms of service</a><a href="/app/contact.html">Contact</a>')
        for a in ("css/", "js/", "favicon.svg", "favicon.ico", "apple-touch-icon.png", "manifest.webmanifest"): html = html.replace('"' + a, '"/app/' + a)
        html = html.replace('href="welcome.html"', 'href="/app/welcome.html"').replace('href="index.html"', 'href="/app/index.html"').replace('href="privacy.html"', 'href="/app/privacy.html"').replace('href="terms.html"', 'href="/app/terms.html"').replace('href="contact.html"', 'href="/app/contact.html"').replace('href="licenses.html"', 'href="/app/licenses.html"')
    open(f, "w", encoding="utf8").write(html)
pages = ["welcome.html", "index.html", "privacy.html", "terms.html", "contact.html", "licenses.html", "architecture.html", "architecture3d.html", "mindmaps.html"]
open("sitemap.xml", "w").write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(f"  <url><loc>{SITE}/app/{p}</loc></url>\n" for p in pages) + "</urlset>\n")
open("robots.txt", "w").write(f"User-agent: *\nAllow: /app/\nDisallow: /auth/\nDisallow: /admin/\nDisallow: /my/\nSitemap: {SITE}/sitemap.xml\n")
print("built", list(PAGES))
