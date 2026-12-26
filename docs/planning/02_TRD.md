# 02 Technical Requirements Document (TRD)

## Architecture
Browser (plain HTML/CSS/JS) -> FastAPI (security middleware, rate limits) -> routers -> consent check -> SQLite database and hash-chained ledger (optional Hyperledger Fabric mirror).

## Stack
| Part | Choice | Why |
|---|---|---|
| API | FastAPI, Pydantic, SQLAlchemy | typed, validated, parameterized queries |
| Database | SQLite | zero setup for a demo (production: a managed database) |
| Auth | PyJWT (HS256 pinned), bcrypt; access 15 min, refresh 8 h with rotation | short-lived tokens, revocation |
| Ledger | Python hash chain, SHA-256, proof of work difficulty 2 | shows linking and validation |
| Optional | Hyperledger Fabric mirror (1 peer, 1 orderer, Raft) | real permissioned network option |
| Frontend | Plain HTML/CSS/JS, three.js bundled, no CDN | strict CSP, no build step |
| Tests | pytest, Playwright, WebKit (Selenium), axe | |
| Deploy | Docker; Caddy + compose sample for HTTPS | |

## Key designs
1. **One consent gate:** `access.require_consent()` is called by every staff action; refusals are logged to the ledger.
2. **Ids only on the ledger:** no names, diagnoses or free text; the ledger never needs deleting for privacy.
3. **Tokens:** pinned algorithm, expiry, cutoffs on password change/disable, refresh rotation with theft detection.
4. **Defence layers:** rate limits (login, register, reset, contact), honeypot, 1 MB body limit, CSP without inline scripts, X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy, HSTS option, docs hidden in production.
5. **Charts and maps** are drawn as SVG/WebGL in the browser from counts the server returns; no outside library.

## Non-functional requirements
| Area | Target |
|---|---|
| Security | the 19-point checklist (`docs/SECURITY_REVIEW.md`) |
| Accessibility | WCAG 2.1 AA (axe), AA contrast in 4 palettes x light/dark |
| Responsive | 320 px to desktop, 44 px touch targets |
| Privacy | consent, download, deletion, ids-only ledger |
| Operability | `APP_ENV=production`, `FORCE_HTTPS=1`, one process (rate limits in memory) |

## Known limits
Single server ledger; in-memory rate limits; reset emails tested in dev mode; Docker built on a stand-in base image; Fabric on one machine; no real-device or Firefox test.
