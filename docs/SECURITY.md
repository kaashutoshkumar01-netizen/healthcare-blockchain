# Security measures (what exists and where it is tested)

| Risk | Measure | Code | Test |
|---|---|---|---|
| Replay of a captured request | `X-Request-Nonce` + `X-Timestamp` (5 minute window); `REPLAY_STRICT=1` makes them mandatory for consent and emergency endpoints | `backend/guards.py` | `test_guards.py` |
| Double submit / flaky network | `Idempotency-Key`: the first answer is stored and returned again, the action runs once; same key + different request = 422 | `backend/guards.py`; the web app sends it on every write and retries once after a network drop | `test_guards.py` |
| API abuse | Per-user write limit (`WRITE_LIMIT_PER_MINUTE`, default 60) with `429` + `Retry-After`; login/register/OTP/reset limits per address | `guards.py`, `ratelimit.py` | `test_guards.py`, `test_compliance.py` |
| Bad input | Pydantic limits on every request model (lengths, ranges, patterns, list sizes); upload size limits | `backend/schemas.py`, `main.py` | existing API tests |
| Access control | Role checks on every route; consent gate before any record is read; patients can only manage their own records | `routers/*`, `access.py` | `test_blockchain.py`, `test_frontend_api.py` |
| Stolen token | Token ids (`jti`) are revoked at logout | `routers/authentication.py` | existing tests |
| Browser attacks | Strict Content-Security-Policy, no inline scripts, `X-Frame-Options`, `nosniff` | `main.py` | existing tests |
| Tampering | Hash-chained, signed blocks, Merkle proofs, on-chain anchors | `ledger_proof.py`, `onchain.py` | `test_onchain.py` |

Set in production: `REPLAY_STRICT=1`, `RATELIMIT_DB=/path/file` (limits survive restarts), `FORCE_HTTPS=1`.

Known limits: the write limit is per server process (several servers need a shared store such as Redis); the replay and
idempotency tables are in the main database; the demo has not had an independent penetration test.
