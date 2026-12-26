# 06 Implementation plan (how it was built, with checks)

| Step | Build | Check |
|---|---|---|
| 1 | Hash-chained ledger (blocks, linking, proof of work, validation) | `test_blockchain.py` |
| 2 | Users, roles, JWT login, bcrypt | `test_password.py`, `test_security.py` |
| 3 | Patient records, consent grant/revoke with ledger events | `test_frontend_api.py` |
| 4 | One consent gate and doctor access | `test_review_fixes.py` |
| 5 | Emergency (break-glass) access with expiry and review | emergency tests, walkthrough |
| 6 | Lab, pharmacy, insurance workflows | `test_services_admin.py` |
| 7 | Sessions: refresh rotation, logout, cutoffs | `test_sessions.py` |
| 8 | Patient transparency: access history, export | `test_patient_transparency.py` |
| 9 | Compliance: privacy, terms, contact, deletion, 404, SEO | `test_compliance.py`, `ui_launch_audit.py` |
| 10 | Frontend: tokens, palettes, 3D site, Hindi, charts | `ui_walkthrough.py`, `ui_welcome.py`, `ui_contrast.py`, `ui_devices.py` |
| 11 | Security checklist (19 items) incl. SQL injection | `test_security_audit.py`, `docs/SECURITY_REVIEW.md` |
| 12 | Appointments and charts | `test_appointments.py`, `ui_appointments_charts.py` |
| 14 | Launch: demo banner, Docker + Caddy sample, guides | `docs/LAUNCH_GUIDE.md` |

## Definition of done for each step
Code, a test that fails without it, docs updated, Hindi added for new text, accessibility checked.

## Next (not built)
Digital signatures per hospital; Byzantine-fault-tolerant consensus; Merkle root when batching events; real database with backups; shared rate-limit store; real-device and Firefox testing; lawyer and Hindi review; real HTTPS launch.
