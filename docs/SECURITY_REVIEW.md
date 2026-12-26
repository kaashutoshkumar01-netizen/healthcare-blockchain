# Security review (19-point list applied)

Checked by `backend/test_security_audit.py` and the browser tests. 44 backend tests pass.

## What was tested
- Route audit: every route either needs a valid token or is on a short public list.
- Role checks: patient, doctor, lab, pharmacy, insurer, admin each get 403 on the others' routes.
- IDOR: a patient cannot read or change another patient's record; admin cannot read patient records.
- Forged, expired and wrongly signed tokens are rejected (HS256 pinned).
- Body over 1 MB gets 413. Honeypot field blocks bots. CORS only allows listed origins.
- Production mode hides the API docs.

## Dependencies
- `pip-audit` flagged python-jose (CVE-2026-85394, no fix, pulls in ecdsa). Replaced with PyJWT; tokens behave the same.
- `npm audit`: only the bundled three.js, no known issues at the time of the check.

## Known limits
- Rate limits are in memory (reset on restart, not shared between processes).
- Honeypot is not a real CAPTCHA; a determined bot could bypass it.
- HTTPS redirect and HSTS were tested with headers, not with a real certificate.
- No outside penetration test was done. This is the team's own review.

## Email code (OTP)
Tested in `backend/test_otp.py`: only an HMAC is stored, 5-try lockout, expiry, single use, no account enumeration, disabled accounts refused, rate limit.

## Location and search
Tested in `backend/test_places.py` and `e2e/ui_search_location.py`: doctor-only writes, range checks, no coordinates in requests, denied-permission path. Filters run in the browser only.

## Ledger proofs
Tested in `backend/test_ledger_proofs.py` and `e2e/ui_ledger_proofs.py`: Merkle proofs for every index, tampered proof refused, signatures and damaged-signature report, forged and rebuilt-chain anchors rejected, admin-only anchor storage. Public endpoints return block hashes only.
