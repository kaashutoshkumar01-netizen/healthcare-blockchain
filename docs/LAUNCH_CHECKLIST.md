# Launch checklist: the three reel lists applied to this project

Sources: three screenshots you sent (legal/compliance list, SEO list, "real and safe" launch list). Each item is marked
**Done** (built and checked), **N/A** (does not apply to this project, with the reason), or **Open** (not done, with what is needed).
This is an engineering checklist, not legal advice; the legal pages are templates that a lawyer has not reviewed.

## List 1: legal and compliance (20)
| # | Item | Status | Where / note |
|---|---|---|---|
| 1 | Privacy policy | Done | `privacy.html` |
| 2 | Terms of service | Done | `terms.html` |
| 3 | Refund policy | N/A | No payments exist; stated in `terms.html` ("Payments and refunds") |
| 4 | Cookie policy | Done | Section "Cookies and browser storage" in `privacy.html` |
| 5 | Cookie consent banner | N/A | The site sets no cookies and has no analytics or ads, so none is needed. Add one if you ever add analytics |
| 6 | Check form consents | Done | Register form needs a ticked box for Terms + Privacy; consent to share records is the app's core feature |
| 7 | No unnecessary data | Done | Only username, hashed password, optional email, and the patient fields the demo needs |
| 8 | Audit third-party SDKs | Done | None used. `e2e/ui_launch_audit.py` proves every page makes only same-origin requests. three.js is bundled, listed in `licenses.html` |
| 9 | Remove dark patterns | Done | No countdowns, pre-ticked boxes or hidden opt-outs; consent box starts unticked; every button says what it does |
| 10 | Remove hidden fees | N/A | No fees at all |
| 11 | Remove fake reviews | Done | None on any page; no testimonials |
| 12 | Remove unsupported claims | Done | Headline changed from "Proven" to "Verifiable"; "nobody sees your data" now says "except a doctor in a logged emergency"; numbers on the site (15 min tokens, 55,500 admissions, AA contrast) are measured facts |
| 13 | Accessibility alt text | Done | The only image (`og-image.png`) is not shown on pages; icons are `aria-hidden`; the 3D scene has a text label. axe check passes |
| 14 | Fix colour contrast | Done | `e2e/ui_contrast.py`: all 4 palettes x light/dark pass AA |
| 15 | Keyboard navigation | Done | Audit tabs through login, Enter submits, focus ring visible; skip link on every page |
| 16 | Add business details | Done (partly) | `contact.html` names the team and college. **Open:** add a real postal address / email if a business ever runs it |
| 17 | Age consent for kids' data | Done (notice only) | Register form says a parent/guardian registers under-18 patients; stated in privacy policy. No age verification is built |
| 18 | Unsubscribe link in emails | N/A | The only emails are password-reset emails the user asked for (transactional). Add an unsubscribe link before sending any marketing email |
| 19 | License fonts/images | Done | System fonts only, logo and icons drawn for this project, three.js is MIT (`vendor/three.LICENSE`, `licenses.html`) |
| 20 | Data deletion request | Done | Patient button "Request deletion of my data" -> admin "Complete deletion" wipes name, age, gender, phone, email, closes the account; ledger keeps ids only. Tested in `test_compliance.py` |

## List 2: SEO / technical (20)
| # | Item | Status | Note |
|---|---|---|---|
| 1 | Server-side rendering | N/A | Pages are plain static HTML, so crawlers read the content directly; no client-side framework |
| 2 | robots.txt | Done | `/robots.txt` (blocks `/auth/`, `/admin/`, `/my/`) |
| 3 | sitemap.xml | Done | `/sitemap.xml`, 6 pages. **Open:** run `python set_domain.py https://your.domain` in `frontend/` to replace the placeholder |
| 4 | Unique title tags | Done | Checked on all 6 pages |
| 5 | Meta descriptions | Done | 50-170 characters each, checked |
| 6 | One H1 per page | Done | Checked |
| 7 | Canonical tags | Done | On every page (uses the placeholder domain until replaced) |
| 8 | Open Graph images | Done | `og-image.png` (1200x630, 53 KB), og + twitter tags |
| 9 | Custom 404 page | Done | `404.html`, served with status 404; API still returns JSON |
| 10 | 301 redirects | Done (one) | `/welcome` -> `/app/welcome.html` (301). Add more if URLs change |
| 11 | Alt text | Done | See list 1 #13 |
| 12 | WebP images | N/A | The page has no photos; the one PNG is palette-compressed |
| 13 | Lazy loading | N/A | No below-the-fold images; the 3D scene pauses off-screen |
| 14 | Organization schema | Done | JSON-LD on `welcome.html` |
| 15 | Breadcrumbs | Done | On privacy, terms, contact, licences |
| 16 | Internal links | Done | Footer on every page links website, app, privacy, terms, contact, licences |
| 17 | Google Analytics | Open, on purpose | Not added: it would put a third-party tracker on a health project and need a cookie banner. Add only with a privacy decision |
| 18 | Search Console | Open | Needs your real domain and a Google account; add the verification tag after deployment |
| 19 | Privacy policy | Done | See list 1 #1 |
| 20 | Working contact form | Done | `contact.html` -> `/contact` -> stored; admin reads them in the Admin screen; rate-limited (5 per 5 min) |

## List 3: "looks finished" vs "real and safe" (20)
| # | Item | Status | Note |
|---|---|---|---|
| 1 | Custom 404 page | Done | |
| 2 | Meta title per page | Done | |
| 3 | Meta description per page | Done | |
| 4 | CTA above the fold | Done | "Open the app" in the 3D hero, visible without scrolling |
| 5 | Favicon set | Done | SVG, ICO, PNG, apple-touch icon, web manifest |
| 6 | robots.txt | Done | |
| 7 | sitemap.xml | Done | |
| 8 | Open Graph image | Done | |
| 9 | Alt text on every image | Done | |
| 10 | Mobile breakpoints | Done | 14 emulated phone/tablet profiles pass (`ui_devices.py`, `ui_welcome.py`) |
| 11 | Sticky mobile CTA | Done | Fixed "Open the app" bar on phones on the website |
| 12 | Loading states | Done | Buttons disable and show a spinner while a request runs |
| 13 | Form error states | Done | Inline messages under the field, `aria-invalid`, focus moves to the first error; English and Hindi |
| 14 | Thank-you page | Done | Contact form shows a thank-you card; registration shows a confirmation |
| 15 | Privacy policy page | Done | |
| 16 | Terms and conditions | Done | |
| 17 | Cookie banner | N/A | No cookies set (see list 1 #5) |
| 18 | Analytics installed | Open, on purpose | See list 2 #17 |
| 19 | Real contact address | Open | Team and college are named; add a real email/address before public launch. The contact form works meanwhile |
| 20 | Compressed images | Done | Only one image, 53 KB |

## List 4: 20 website features
| # | Item | Status | Where / note |
|---|---|---|---|
| 1 | Dark mode toggle | Done | Header button; also 4 palettes, light/dark, follows the system |
| 2 | Cookie banner | N/A | The site sets no cookies and no tracking. Add one only if analytics is added |
| 3 | Site search | Done | Header search (press `/`), searches pages and FAQ |
| 4 | Back-to-top button | Done | Appears after scrolling |
| 5 | Mobile menu | Done | Collapses behind a button on phones, closes with Escape |
| 6 | Loading animations | Done | Spinners on buttons while a request runs |
| 7 | Hover states | Done | Buttons, links, cards |
| 8 | Scroll progress bar | Done | Top of the page |
| 9 | Copy button | Done | For ids and hashes |
| 10 | Print stylesheet | Done | Hides floating UI when printing |
| 11 | Sticky header | Done | Welcome page and app |
| 12 | Skip to content | Done | First tab stop |
| 13 | Password visibility toggle | Done | Sign-in, register, reset forms |
| 14 | UTM tracking | N/A on purpose | No analytics, by privacy choice |
| 15 | Form success state | Done | Toast on success |
| 16 | Form error state | Done | Toast and field errors |
| 17 | Confirmation modals | Done | Accessible dialog before revoke, delete etc. |
| 18 | Last updated date | Done | Welcome page and legal pages |
| 19 | Expandable FAQ | Done | 8 questions, with FAQPage schema |
| 20 | Floating contact button | Done | Goes to the contact form |

## List 5: 19 security holes
| # | Item | Status | Where / note |
|---|---|---|---|
| 1 | Row level security | N/A | SQLite, not Supabase. Equivalent: every query is scoped by role and consent in code, tested |
| 2 | Auth on every API route | Done | `test_security_audit.py` walks every route |
| 3 | Never trust the frontend | Done | Roles, ownership and consent are checked on the server |
| 4 | Rate limiting | Done | Login, register, reset, forgot-password, contact. In memory: resets on restart, one process only |
| 5 | Sanitize input | Done | Pydantic length limits; output escaped in the page |
| 6 | Parameterized queries | Done | SQLAlchemy only, no string-built SQL |
| 7 | Lock down CORS | Done | Explicit origin list, tested |
| 8 | HTTPS everywhere | Partly | `FORCE_HTTPS=1` redirects and sends HSTS behind a proxy. A sample setup is in `docker-compose.prod.yml` + `Caddyfile` (Caddy gets the certificate). Written from the docs, not run with a real domain here |
| 9 | Stop IDOR | Done | Tested: one patient cannot read another's record |
| 10 | Debug off in production | Done | `APP_ENV=production` hides /docs, /redoc, /openapi.json |
| 11 | CAPTCHA on public forms | Partly | Hidden honeypot field plus rate limit instead of a real CAPTCHA |
| 12 | Log admin actions | Done | Written to the ledger |
| 13 | Private storage buckets | N/A | No file storage |
| 14 | Hide admin pages | Done | Admin data is blocked by the server, not by hiding the link |
| 15 | Update vulnerable packages | Done | pip-audit and npm audit run; python-jose replaced by PyJWT |
| 16 | Check file uploads | N/A | No uploads (dataset import is admin-only JSON/CSV parsed in memory, 1 MB body limit) |
| 17 | Security review | Done | See `SECURITY_REVIEW.md` |
| 18 | Security headers | Done | CSP (no inline scripts), X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy |
| 19 | Verify webhook signatures | N/A | No webhooks |

## Before a public launch (the Open items)
1. Replace the placeholder domain `YOUR-DOMAIN.example` (canonical, og:url, sitemap, robots).
2. Put a real contact email/postal address on `contact.html`.
3. Have a lawyer review `privacy.html` and `terms.html` (and check the DPDP Act 2023 duties if real Indian patients' data is used).
4. Decide on analytics and Search Console; if analytics is added, add a cookie-consent banner first.
5. (done) icons are in place.
6. Real Hindi review: see `TRANSLATION_REVIEW.md`.
7. Put the app behind HTTPS: edit `Caddyfile` with your domain and use `docker-compose.prod.yml` (sets `APP_ENV=production` and `FORCE_HTTPS=1`). Untested with a real certificate.
8. For more than one server process, move rate limits out of memory.

## How this was checked
- `backend/test_compliance.py`: contact form (valid, invalid, rate limit, admin-only), deletion request and completion (data wiped, sessions ended, ledger holds no name/phone), 404, robots, sitemap, 301.
- `e2e/ui_launch_audit.py` (76 checks): titles, descriptions, one H1, canonical/OG/favicon, alt text, no third-party requests, no JS errors, axe WCAG 2.1 AA on 6 pages, schema, breadcrumbs, footer links, robots/sitemap, 404, 301, inline form errors (English and Hindi), keyboard, deletion request, contact thank-you, sticky mobile CTA.

- [ ] `/healthz` answers ok behind the proxy; Docker HEALTHCHECK is green.
- [ ] Encrypted backup scheduled and a `verify` run passes (`BACKUP_AND_KEYS.md`).
- [ ] Signing key stored outside the data backups; a signed anchor saved off the server.
