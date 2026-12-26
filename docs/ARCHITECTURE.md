# Architecture

```mermaid
flowchart LR
  B[Browser app / Fabric dashboard / Verify page] -->|HTTPS + JWT| G[FastAPI middleware: guards, security headers]
  G --> R[Routers: patient, doctor, consent, emergency, documents, fhir, admin, fabric_*]
  R --> S[(SQL database: users, patients, consents)]
  R --> L[ledger_bridge: hash-chained ledger + signatures + Merkle]
  L --> O[durable_outbox: retry with backoff]
  O --> F[Hyperledger Fabric 2-org network: Hospital A / Hospital B, channel healthchannel]
  O -.optional.-> H[Hardhat replicated nodes]
  R --> I[(IPFS: encrypted files; hash + CID on-chain)]
  L -->|Merkle root| E[EVM contract: anchorBatch / verifyLedgerProof]
```

## Layers (and where to read the code)

| Layer | Files | Rule |
|---|---|---|
| HTTP entry | `backend/main.py`, `backend/guards.py` | middleware only: rate limit, replay check, idempotency, headers |
| Routes | `backend/routers/*.py` | parse the request, check the role, call the layer below, shape the response |
| Domain rules | `backend/domain/` (appointments done; same pattern for the rest: no HTTP types, raise `DomainError`) |
| Domain logic (older) | `consent_manager.py`, `access.py`, `emergency_access.py`, `integrity.py`, `keywrap.py` | no HTTP types |
| Ledger | `ledger_bridge.py`, `ledger_proof.py`, `blockchain.py`, `durable_outbox.py` | append, sign, Merkle, mirror |
| Chains | `fabric_client.py`, `routers/fabric_ops.py`, `routers/fabric_proof.py`, `onchain.py`, `hardhat-ledger/` | talk to Fabric and EVM |
| Storage | `storage_backends.py`, `offchain_store.py`, `documents.py` | IPFS default, MinIO optional, hash on every read |
| Data | `models.py`, `schemas.py`, `database.py` | SQLAlchemy models, Pydantic validation |
| Frontend | `frontend/js/app.js` (app), `fabric-dashboard.js`, `merkle.js`; shared look: `css/tokens.css` + `css/hc-shared.css` | no inline scripts (strict CSP) |

## Request flow: patient grants consent

1. Browser sends `POST /grant-consent` with JWT, `Idempotency-Key`, `X-Request-Nonce`, `X-Timestamp` (`app.js`).
2. `guards.py`: rate limit → timestamp window → nonce not seen → idempotency key not seen (else replay the stored answer).
3. `schemas.ConsentCreate` validates ids, scopes, purpose. `consent.py` checks that the caller is the patient.
4. A commitment (SHA-256 of scopes, purpose, expiry, nonce) is appended to the local ledger as `CONSENT_GRANTED`; a revoke appends `CONSENT_REVOKED` that references the grant (`referenced_consent_id`): history is never edited.
5. `durable_outbox` delivers the event to Fabric (retry with backoff, at-least-once). Status is visible in `GET /ledger/status`.
6. Anyone can take the block hash, fetch `/ledger/proof/{index}` and recompute the root (`merkle.html`).

## Shared UI

`css/tokens.css` defines fonts, colours (light/dark, four palettes), spacing and radius. The app uses it directly; the Fabric dashboard
loads it with `data-theme="dark"` plus `css/hc-shared.css` (type scale 12/14/16/18/20, spacing 4–24, one accent, one primary button).
Primary navigation on every page: Website · App · Fabric dashboard · Verify proof (legal links are in the footer).
