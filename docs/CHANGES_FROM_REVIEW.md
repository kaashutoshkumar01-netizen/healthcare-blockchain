# Changes made during review (all Python changes tested: 37 tests pass = your 30 + 3 new)

| File | Change | Why |
|---|---|---|
| backend/ledger_bridge.py (new) | Routers now append events to the hash-chained ledger: consent grant/revoke, doctor access allowed AND denied, emergency approved/denied. Only ids and event types are stored. | The API was SQL-only; no router touched the blockchain. |
| backend/routers/consent.py, doctor.py, emergency.py | One call each to `ledger_bridge.record_event` | Same |
| backend/main.py | Split: FastAPI app only. The old demo moved to backend/demo_main.py. Added GET /ledger/status (counts and validity only). | main.py contained two programs; the demo imports ran when the API started. |
| backend/models.py | Added `EmergencyClinician` (table `emergency_clinicians`) | Table was never defined; /emergency-access returned HTTP 500 on a fresh database. |
| backend/schemas.py | `ConsentCreate.status` optional (ignored) | Clients had to send a useless `status` field. |
| backend/hospital_node.py | `tx_counter` continues from the ledger after a restart | Transaction ids repeated (TX0001 twice). |
| blockchain/chaincode/healthcare/healthcare.go | Rewritten (see header comment in the file) | Original: one consent per patient (second doctor overwrote the first), no caller check, emergency always "granted", patient name/age on the ledger. **Only gofmt-checked; not compiled or run.** |
| backend/test_review_fixes.py, tests_review_fixes_script.py (new) | 3 tests: full API flow + ledger events + tamper refused on reload; tx id uniqueness; main.py has no demo code | Regression tests for the above |

Failure policy of the bridge: the SQL change always takes effect first. If the ledger append fails, the event is queued in memory (`pending_events`) and retried on the next event; it is visible in /ledger/status. After a process crash queued events are lost, so a durable outbox table would be the next improvement.

Not changed (still open): no login rate-limit or token revocation; docker-compose has hard-coded postgres admin/admin and no backend/Dockerfile; Fabric network never run; consent and audit tables in SQL are still editable by anyone with database access (the ledger copy is what exposes an edit); `access_audit` rows in hospital_sim.db are not hash-chained.

## Second round (Fabric chaincode and scripts)
| File | Change | Why |
|---|---|---|
| hyperledger-fabric/chaincode/healthcare/lib/healthcareContract.js | (a) grant/revoke only for the patient (certificate attribute `patient.id`); (b) the requesting hospital comes from the caller's certificate, not from an argument; (c) record creation needs an approved hospital; (d) a denied access is RETURNED, not thrown (a thrown error discards the audit write in Fabric); (e) time comes from the transaction timestamp, not `new Date()` (which differs between endorsing peers) | Bugs found in the original (which came from my first delivery): any org could grant consent, a hospital could claim to be another, denials were never stored, endorsement could fail |
| hyperledger-fabric/chaincode/healthcare/test/contract.test.js (new) | Logic test with a mock Fabric context. Passes on the fixed code and FAILS on the original code. | Evidence that the fixes matter. It is NOT a network test. |
| blockchain/scripts/deploy.sh, invoke.sh | Deploy the JavaScript chaincode on `healthcare-channel` with the real test-network environment; examples for the new functions. **Untested** (no Docker). | The old deploy.sh deployed the Go chaincode, but backend/blockchain_client.py calls the JavaScript functions; invoke.sh used a different channel and the old signature |
| requirements.txt | added numpy, httpx, bcrypt==4.0.1 | tests and password hashing need them |

Still open: `backend/blockchain_client.py` uses organisation names and paths for a custom network (HospitalA, hospitala.healthcare.com). With fabric-samples test-network use Org1/Org2 and the paths in invoke.sh. The Go chaincode in blockchain/chaincode/healthcare is an alternative that nothing calls; use the JavaScript one for the demo.

## Round 3: frontend and full stack
- New working frontend in `frontend/` (see `FRONTEND.md`), served at `/app/` by `main.py`.
- New endpoints: `GET /my-consents` (patient only, current + history), `GET /doctors` (id and username).
- Fix: `create_doctor.py` crashed if run before the server had created the tables. It now creates them.
- Removed the old mock pages (`pages/*.html`) and `alert("Login Successful")` login.
- Tested in a real browser: register, create record, grant, doctor sees record, revoke, doctor denied, emergency denied for a doctor not on the list, ledger valid. New test `test_frontend_api.py` (37 tests pass).

- Frontend round 2: research data screen (paged), recent-blocks viewer (`GET /ledger/blocks`), configurable API address (`frontend/js/config.js`), opt-in CORS (`CORS_ORIGINS`), real datasets added to `backend/datasets/real_data/` (fixes the demos that needed them).

## Round 3b: admin, services, rate limit, revocation (37 tests)
- Admin role (`routers/admin.py`, `create_admin.py`): create staff, disable accounts, emergency toggle (no SQL), emergency log, stats, dataset import button.
- Lab / pharmacy / insurance workflows (`routers/services.py`, `access.py`): all consent-gated, all ledgered. Consent can now target any staff role (`GET /staff`).
- Login rate limit (`ratelimit.py`) and token revocation (`jti`, `POST /auth/logout`, disabled accounts).
- New tables: `lab_results`, `prescriptions`, `insurance_claims`, `revoked_tokens`, `disabled_users`.
- Test `test_services_admin.py`; full browser walk-through of all six roles passed.

## Round 3c (37 tests)
- Change password, admin password reset, session timer and auto-logout, Dockerfile and compose (untested), `DATABASE_URL` env, `e2e/ui_walkthrough.py`, mobile check.

## Round 3d (37 tests)
- Refresh tokens with rotation and reuse detection (`POST /auth/refresh`); access token now 15 minutes.
- Fixed: change-password only revoked the current token. Now `token_cutoffs` ends sessions on every device (also on admin reset, email reset, disable).
- Email password reset (`/auth/forgot-password`, `/auth/reset-password`, `mailer.py`), email on register and in "My account".
- Frontend: silent refresh, forgot/reset screens, email fields. Verified in a browser (two browser contexts for the 'other device' case).
- Docker: compose file validated with `docker compose config`; image not built (registries blocked).

## Round 4: Fabric end-to-end and Docker (39 pytest + chaincode mock test)
- `hyperledger-fabric/native-network/`: real Fabric 2.5.10 network without Docker; chaincode deployed and tested (14/14), see `TEST_OUTPUT.txt`.
- Chaincode: new `RecordEvent` / `GetEvents` (generic audit events); mock test extended.
- `backend/fabric_mirror.py` + `ledger_bridge.py`: optional background mirror of every ledger event to Fabric (`FABRIC_MIRROR=1`); a stopped network never breaks the API. `/ledger/status` shows `fabric` counters. Test `test_fabric_mirror.py` (stub peer).
- Docker: image built and run with `docker compose up` (stand-in Python base image because registries were blocked); page, consent flow and volume persistence verified.

## Round 5 (39 pytest)
- Patient transparency: `GET /my/access-history` (ledger events for the patient), `GET /my/export`; frontend panels, Fabric status line, accessibility pass, `frontend/package.json`, `e2e/ui_patient_transparency.py`.

## Round 6 (39 pytest)
- Phone/tablet emulation test `e2e/ui_devices.py` (fixed a header overflow on 320 px screens; emulated, not real hardware). 41 pytest tests pass.
- Hindi translations (including server messages, `backend/test_server_messages.py`, review sheet `TRANSLATION_REVIEW.md`) (`js/i18n.js`, coverage check `check_i18n.js`), design tokens + `design-system.html`, theme switch, print stylesheet.
- Emergency reason and expiry shown to the patient; export enriched (insurance decisions, staff names, emergency accesses, summary).
- Tested in WebKit (Selenium) in addition to Chromium; Firefox not testable here.
