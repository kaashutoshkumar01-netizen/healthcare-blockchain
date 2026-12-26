# Feature status

Status is what was actually run, not what is intended.

| Feature | Status | Evidence |
|---|---|---|
| Consent grant / revoke, role-based access, emergency access | Works, tested | `test_consent*`, `test_security_audit.py` |
| Hash-chained signed ledger, Merkle proof, browser proof page | Works, tested | `test_ledger*`, `frontend/merkle.html` |
| Replay protection, idempotency, per-user rate limit | Works, tested | `test_guards.py` |
| EVM anchor + on-chain Merkle verification | Works on a real local EVM node; Sepolia run needs your wallet | `test_onchain.py`, `hardhat-ledger` tests |
| AI assistant (chat, image, animation) | Groq → Gemini automatic fallback tested against local stubs and in a real browser; **not yet run with real Groq/Gemini keys**. Animation is animated SVG, not video | `test_assistant.py`, `docs/AI_ASSISTANT.md` |
| Fabric transaction/block proof | Code and parsing tested with a faked peer; **not yet run against a live Fabric network** | `test_fabric_proof.py` |
| Fabric mirror, cross-hospital access, IPFS documents | Need the live 2-org network and IPFS; those tests skip without them | `docs/FABRIC_TWO_ORG_RESULTS.md` |
| Appointments, charts, places search, travel-care, research/federated | Work, tested, independent of the core. Safe to ignore in a demo | `test_travel_care`, `test_places`, `test_federated`, ... |
| Hardhat replicated nodes | **ON by default** (`HARDHAT_MIRROR=0` to stop). Real 3-node cluster tested: same block hash on 3/3, rogue node detected, resync, quorum refusal, and a backend grant mirrored to the nodes. Replication, not consensus (no BFT) | `multinode/test_multinode.js`, `hardhat_mirror.py` |
| MinIO storage | **ON in docker compose** (`STORAGE_BACKEND=minio`). Code path tested with a stand-in client; **not tested against a real MinIO server** (none in the sandbox). Run `tools/minio_smoke.py` against yours | `test_minio_backend.py`, `tools/minio_smoke.py` |
| Mininet-WiFi script | Standalone experiment, never run in CI | `hardhat-ledger/mininet_wifi_hospitals.py` |

Nothing was deleted: the optional items above are wired into other modules and covered by tests, so removing them would risk working features.

`docker-compose.yml` (backend + MinIO + replicated Hardhat nodes) was written from the docs and not started in the sandbox (no Docker there).
