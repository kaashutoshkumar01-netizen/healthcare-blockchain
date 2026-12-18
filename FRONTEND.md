# Frontend + full stack

One-page app (plain HTML/CSS/JS, no build step) served by the same FastAPI server, so there is no CORS setup.

## Run (no SQL needed anywhere)
```bash
cd backend
export HEALTHCARE_SECRET_KEY="$(python -c 'import secrets;print(secrets.token_hex(32))')"
python create_admin.py boss        # first admin: you type a 12+ character password
python -m uvicorn main:app --port 8001
```
Open **http://localhost:8001/app/** and log in as `boss`. Then, all from the screen:
1. **Create accounts**: doctor, lab, pharmacy, insurance (admin screen).
2. **Import real datasets** button: loads 55,500 admissions + 1,000 claims (files are in `backend/datasets/real_data/`).
3. **Emergency toggle** next to each doctor: enables break-glass access (replaces the old manual SQL insert).
4. Register a patient on the login page, create the record, and grant consent to the staff you made.

API docs: http://localhost:8001/docs

## Screens by role
| Role | What they can do | API |
|---|---|---|
| Patient | Own record; grant/revoke doctor, lab, pharmacy, insurer; see lab results, prescriptions; see who accessed the record; download own data; submit and track insurance claims | `/patients`, `/staff`, `/grant-consent`, `/revoke-consent`, `/my-consents`, `/my/lab-results`, `/my/prescriptions`, `/claims`, `/my/claims` |
| Doctor | Open a patient (needs consent), see lab results and prescriptions, prescribe, emergency access, research data | `/doctor/patient/{id}`, `/lab/results/{id}`, `/doctor/prescriptions`, `/emergency-access`, `/research/*` |
| Lab | View and add lab results (needs consent) | `/lab/results` |
| Pharmacy | View prescriptions and mark dispensed (needs consent) | `/pharmacy/prescriptions/{id}`, `/pharmacy/dispense/{id}` |
| Insurance | View a patient's claims and approve/reject (needs consent) | `/insurance/claims/{id}`, `/insurance/claims/{id}/decision` |
| Admin | Create accounts, disable/enable accounts, emergency toggle, emergency log, stats, import datasets. **Cannot read patient records.** | `/admin/*` |
| Everyone | Ledger integrity and recent blocks | `/ledger/status`, `/ledger/blocks` |

Every staff action is checked against the patient's latest consent, and every grant, denial and change is a ledger block (ids and event types only).

## Patient transparency (new)
- **Who accessed my data**: the patient screen lists every access, refusal, emergency and consent change for their record, read back from the ledger (`GET /my/access-history`). Other patients' events never appear.
- **Download my data**: one JSON file with the record, consent history, lab results, prescriptions, claims and access history (`GET /my/export`).
- **Fabric line** in the ledger panel (only when `FABRIC_MIRROR=1`): sent / failed / waiting.
- **Accessibility**: skip link, labelled form fields (checked in the browser: none unlabeled), visible keyboard focus, reduced-motion respected.
- `frontend/package.json`: `npm run serve` (separate frontend server on port 3000) and `npm run check`.

## Languages, design system, print (new)
- **Phones and tablets**: `e2e/ui_devices.py` runs the page in 14 emulated phone/tablet profiles (portrait and landscape, touch, 320 px up to 1194 px wide): no sideways scroll, tap targets of 44 px, viewport tag. It found and fixed one real bug (the header overflowed a 320 px screen). This is emulation in Chromium, **not a real phone or tablet**.
- **English and Hindi**: language box in the header, remembered in the browser. All labels, hints, statuses, empty-table messages and the page's own messages are translated; tables and badges added later are translated too. `npm run check` fails if any visible string lacks a Hindi translation. Server messages (errors and confirmations) are translated too, and `backend/test_server_messages.py` fails if the API gets a message without a Hindi version. The Hindi is machine-written and **not reviewed by a native speaker**: see `TRANSLATION_REVIEW.md`.
- **Design system**: all colours, spacing, radius and type sizes are tokens in `css/tokens.css`; `design-system.html` shows palette, type, buttons, badges, forms, table and messages in light and dark. Contrast measured on that page: text 16.0:1 (light) / 13.9:1 (dark), hint text 5.4:1 / 6.8:1, accent 6.3:1 / 6.5:1, danger 6.5:1 / 6.0:1 (WCAG AA needs 4.5:1).
- **Theme**: auto / light / dark button, remembered.
- **Print my summary**: print stylesheet shows only the patient's cards (no buttons, forms or ledger).
- **Emergency reason**: in "Who accessed my data" the patient now sees the doctor's written reason and when the emergency access ended. The reason is read from the database; the ledger itself still holds only ids and event types.
- **Download my data** now contains: record, consent history (with staff names), lab results (which lab), prescriptions (doctor and pharmacy), **insurance claims (with who decided them)**, emergency accesses with reasons, access history, and a summary of counts.

## Browsers tested
Chromium (Playwright): full walkthrough of all roles. **WebKit** (Safari's engine, WebKitGTK 2.52 via Selenium): login, Hindi, patient screen, access history, theme, revoke, logout (`e2e/ui_webkit.py`). **Firefox was NOT tested**: it could not be installed in the build environment.

## Also included
- **Change password** (all roles, logs you out everywhere) and **admin password reset** (for forgotten passwords).
- **Session timer** in the header; the page logs out by itself when the 30-minute login ends.
- **Mobile layout** checked at 390 px wide (no sideways scrolling).
- **Docker**: `Dockerfile` + `docker-compose.yml` (one container, data in a volume, secret from the environment). Built and run with `docker compose up`: the page loaded, the consent flow worked, and data survived a container restart. **Caveat:** Docker Hub and every other image registry were blocked in the build environment, so the base image `python:3.12-slim` was replaced by a locally made stand-in (Python 3.13 plus the requirements). On a normal internet connection the official image is used; the Dockerfile is unchanged.
- **Browser test script**: `e2e/ui_walkthrough.py` walks all six roles through the real screens.

## Security added
- **Login rate limit**: 5 wrong passwords for a username+IP in 5 minutes locks it for 5 minutes (HTTP 429). In memory, one server process (use Redis for several servers).
- **Token revocation**: tokens have an id (`jti`). Log out revokes the token on the server at once. Admin "Disable" kills an account's existing tokens and blocks login.
- All text shown is HTML-escaped. The token is in `sessionStorage`. The role on screen is for display only; the server checks the role on every call.

## Separate frontend server
See `frontend/README.md` (`CORS_ORIGINS` + `js/config.js`).

## Honest limits
Rate limit is in memory and resets when the server restarts. Roles other than patient cannot be self-registered. The ledger is the Python hash-chain, not a Fabric network (see below: it can mirror every event onto a real Fabric network). Reset emails were tested in development mode (link in the log), not against a real SMTP server. Prescriptions and lab results are stored in SQLite, only their ids go on the ledger.

## Real Hyperledger Fabric (optional)
`hyperledger-fabric/native-network/` runs a real Fabric 2.5.10 network without Docker (orderer + peer from the official release binaries, TLS, chaincode as an external service):
- `./run_all.sh` deploys the chaincode and runs 14 checks (identities with a `patient.id` certificate attribute, two organisations, denials kept in the audit log): **14 passed**.
- `./05_api_test.sh` starts this FastAPI app with `FABRIC_MIRROR=1`, runs the consent flow over HTTP, and reads the events back from the Fabric ledger (ids and event types only).
- Limits: one peer, one orderer, one computer; patient certificates made with openssl instead of Fabric CA. Saved output: `hyperledger-fabric/native-network/TEST_OUTPUT.txt`.

- **Look and feel**: hero sign-in, four palettes (Clinical, Midnight, Editorial, Mocha) x light/dark, serif+sans font pairing, motion that respects reduced-motion. See `DESIGN_NOTES.md`. `e2e/ui_contrast.py` checks every palette for WCAG AA.

- **3D website**: `welcome.html` (three.js hero, tilt cards, scroll reveal), see `DESIGN_NOTES.md`. Check with `e2e/ui_welcome.py`.

- **Launch pages**: privacy, terms, contact (working form), licences, 404, robots/sitemap, favicon, social-share image, inline form errors, data-deletion request. See `LAUNCH_CHECKLIST.md` (all 60 items from the three checklists with status). Check with `e2e/ui_launch_audit.py` (needs `npm i axe-core`).

- **Before public launch**: run `python set_domain.py https://your.domain`, set `CONTACT_EMAIL` in `js/config.js`, then see the Open list in `LAUNCH_CHECKLIST.md`.


## Appointments and charts
- `js/charts.js` draws bar, donut/pie, line and histogram as plain SVG (CSP-safe, follows palettes and dark mode, each with a text table). Colours are `--c1..--c6` in `css/style.css`.
- Appointment screens: patient card `#p-appt-card`, doctor card `#d-appt-card`. Chart data: `/admin/charts`, `/research/charts`.
- `js/site.js` adds the demo banner on every page.
- Details and the which-chart-where table: CHARTS_AND_APPOINTMENTS.md.
