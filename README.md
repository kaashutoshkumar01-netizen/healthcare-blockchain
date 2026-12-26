# HealthChain: consent-first health records on a blockchain ledger

Patients decide who may read their record. Every grant, revoke and access is written to a hash-chained ledger, mirrored to a
two-hospital **Hyperledger Fabric** network (Hospital A / Hospital B), and can be proven with a Merkle proof that anyone can
re-check in a browser or on an EVM chain. Medical files stay off-chain (IPFS); only their SHA-256 and pointer go on-chain.

| Part | What it is | Where |
|---|---|---|
| Healthcare app | FastAPI + SQLite/Postgres backend, static web app (patient, doctor, lab, pharmacy, insurance, admin) | `backend/`, `frontend/` |
| Fabric dashboard | Admin command centre for the 2-org Fabric network: status, real invokes, cross-hospital access, IPFS documents, **transaction/block proof** | `frontend/fabric-dashboard.html`, `backend/routers/fabric_*.py` |
| AI assistant | Floating "Ask AI": chat (Groq, Gemini fallback), image, animated clip | `backend/assistant.py`, `backend/ai_providers.py`, `frontend/js/assistant-widget.js` |
| Verify proof | Live Merkle proof page, recomputed in the browser, optional on-chain check | `frontend/merkle.html`, `backend/onchain.py` |
| Fabric network | Native 2-org network + Go chaincode | `hyperledger-fabric/` |
| EVM ledger | Solidity contract, tests, anchoring script (local Hardhat or Sepolia) | `hardhat-ledger/` |

## Run it (local)

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export HEALTHCARE_SECRET_KEY=$(python -c 'import secrets;print(secrets.token_hex(32))')
# 32-byte key used to fingerprint patient records (keep it outside the repo, mode 600)
mkdir -p ~/.config/healthcare-blockchain && head -c 32 /dev/urandom > ~/.config/healthcare-blockchain/patient_record_hmac.key
chmod 600 ~/.config/healthcare-blockchain/patient_record_hmac.key
cd backend && python create_admin.py boss && uvicorn main:app --port 8001
```
Open http://localhost:8001/app/ (app), http://localhost:8001/fabric-dashboard (Fabric), http://localhost:8001/app/merkle.html (proof).
Docker: `docker compose up --build`. Production sample: `docker-compose.prod.yml` (never started with a real domain, see the file header).

## Tests

```bash
cd backend && PATIENT_RECORD_HMAC_KEY_FILE=/path/to/32-byte.key HEALTHCARE_SECRET_KEY=test-key-0123456789abcdef0123456789 python -m pytest -q
cd hardhat-ledger && npm ci && npx hardhat test
```
Tests that need a live Fabric network or a public DNS name are skipped or fail without them (see `docs/FEATURES.md`).

## Configuration (environment)

| Variable | Purpose |
|---|---|
| `HEALTHCARE_SECRET_KEY` | JWT signing key (required) |
| `PATIENT_RECORD_HMAC_KEY_FILE` | 32-byte key file, mode 600, for patient-record fingerprints (required) |
| `DATABASE_URL`, `LEDGER_DB`, `RATELIMIT_DB`, `DURABLE_OUTBOX_DB` | storage locations |
| `SERVER_ID`, `SHARED_RATE_LIMIT`, `SERVER_HEARTBEAT_SECONDS` | multi backend server (see docs/DECENTRALIZATION.md) |
| `FABRIC_NORGS`, `FABRIC_NORDERERS`, `FABRIC_POLICY_K`, `FABRIC_WORK` | N-hospital Fabric network |
| `HH_NODE_COUNT`, `HH_STAKES`, `HH_QUORUM`, `HH_HOST`, `HH_CATCHUP_MS` | N-node Hardhat cluster |
| `APP_ENV=production`, `FORCE_HTTPS=1`, `CORS_ORIGINS`, `APP_BASE_URL` | deployment |
| `REPLAY_STRICT=1` | make `X-Request-Nonce` + `X-Timestamp` mandatory on grant/revoke/emergency |
| `WRITE_LIMIT_PER_MINUTE` | per-user write rate limit (default 60) |
| `ONCHAIN_RPC_URL` | EVM JSON-RPC used by `/ledger/onchain/verify/{index}` |
| `FABRIC_MIRROR=1`, `FABRIC_WORK`, `FABRIC_CFG_PATH` | mirror ledger events to Fabric |
| `STORAGE_BACKEND=auto` (IPFS if reachable, else MinIO) / `ipfs` / `minio`, `IPFS_API`, `MINIO_ENDPOINT/ACCESS_KEY/SECRET_KEY/BUCKET` | off-chain file storage (`docker compose` runs MinIO) |
| `HARDHAT_MIRROR` (ON unless `0`), `HARDHAT_GATEWAY`, `HARDHAT_GATEWAY_KEY` | replicated EVM nodes: start `hardhat-ledger/multinode`, or use `docker compose` |
| `SMTP_*`, `MAIL_DEV_OUTBOX` | password-reset e-mail |
| `GROQ_API_KEY`, `GEMINI_API_KEY`, `AI_PROVIDER`, `GROQ_MODEL`, `GEMINI_MODEL`, `IMAGE_API_URL`, `IMAGE_API_KEY` | AI assistant, Groq then Gemini automatically (see `docs/AI_ASSISTANT.md`) |
| `SEPOLIA_RPC_URL`, `PRIVATE_KEY` (hardhat only) | public testnet anchoring with a throw-away wallet |

Never commit `.env`, keys or certificates (`.gitignore` already excludes them).

## Documentation

Start at [`docs/INDEX.md`](docs/INDEX.md): architecture, feature status, security, on-chain anchoring, Fabric proof, threat model, launch guide.
