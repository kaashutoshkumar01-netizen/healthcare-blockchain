# Threat Model & Security Analysis

This document names *which* attacks this architecture defends against,
*how*, and — just as importantly — which attacks it does **not** defend
against in its current prototype form. A security claim without this
second half is not a credible security claim.

---

## 1. Assets Being Protected

- **Confidentiality** of patient medical records (diagnoses, medications,
  imaging, genomic data)
- **Integrity** of medical records (no undetected tampering)
- **Availability** of records to authorized parties when needed (including
  emergencies)
- **Accountability** — a provable record of who accessed what, and why

---

## 2. Threats Considered, and How Each Is Addressed

| # | Threat | Defended? | Mechanism |
|---|---|---|---|
| T1 | A stolen/leaked copy of the blockchain reveals patient data | ✅ Yes | Every record is encrypted client-side with a patient-held Fernet key before being written. A full copy of the chain reveals nothing without that key (`security.py`). |
| T2 | A hospital or insider silently edits a past record | ✅ Yes | Each block's hash depends on its own content and the previous block's hash. Editing any past record breaks `is_chain_valid()` (`blockchain.py`). Measured: 30/30 (100%) tamper attempts caught in `evaluate.py`. |
| T3 | A hospital not authorized by the patient tries to access a record | ✅ Yes | The Cross-Border Consent Protocol checks `hospital ∈ approvedHospitals` before any decryption is attempted (`cbcp.py`). |
| T4 | A patient wants to revoke access after granting it | ✅ Yes | `revoke_all()` bumps the consent version; the next access check fails immediately, with no need to re-encrypt already-stored data (`cbcp.py`, tested in `test_suite.py::test_revoked_hospital_loses_access`). |
| T5 | An unauthorized role (e.g. admin) tries to create/edit medical records | ✅ Yes | Role-based access control rejects the action before it reaches the ledger (`hospital_node.py`). |
| T6 | Someone bypasses the application and edits the SQL row directly | ✅ Yes (detected, not prevented) | `verify_integrity()` cross-checks the blockchain-recorded hash against current SQL content and flags any mismatch (`hospital_node.py`). Note: this *detects* the tamper after the fact — it does not *prevent* the SQL edit from happening. |
| T7 | Off-chain (imaging/genomic) files are altered without altering the on-chain record | ✅ Yes | The on-chain commitment is a hash of the off-chain content. Any change to the off-chain file is caught by re-hashing and comparing (`offchain_store.py`, `test_suite.py::test_verify_fails_after_tampering`). |
| T8 | A patient is unconscious and cannot grant live consent | ✅ Yes (by design trade-off) | Break-glass access releases a minimal critical subset only, requires clinician identity + justification, and is logged for mandatory post-hoc review (`emergency_access.py`). This trades live consent for accountability — it does not pretend the trade-off doesn't exist. |
| T9 | A hospital wants to know who accessed a patient's record and why | N/A (this is a feature, not a threat) | `get_audit_log_for_patient()` restricts this specifically to the patient (`consent_manager.py`). |

---

## 3. Threats NOT Yet Defended Against (honest limitations)

| # | Threat | Current status | What would be needed |
|---|---|---|---|
| L1 | **Sybil attack** — an attacker registers many fake "hospital" identities to game consensus | Not defended | Real Fabric CA-issued certificates (see `fabric_healthcare/` package) — identity is credential-based, not self-declared, in the real deployment. |
| L2 | **Replay attack** — a previously valid, now-revoked access grant is resubmitted | Partially defended | The version check in `ConsentRecord`/`ConsentManager` catches stale grants *if the version is checked at request time*, which it is. Not yet tested against an attacker replaying an old *signed* request in the real network layer. |
| L3 | **Man-in-the-middle on the Cross-Border Bridge** | Not defended in the Python prototype | `node_server.py`'s HTTP is plaintext. The real Fabric deployment uses TLS between all peers, orderers, and CAs by default (`fabric_healthcare/README.md`, Step 1: `-ca` flag). |
| L4 | **Key loss** — if the patient loses their private key, their data becomes permanently unreadable | Not defended | No key-recovery mechanism exists in this prototype. A production system would need a secret-sharing or guardian-based recovery scheme — this is an open problem, not just an oversight. |
| L5 | **Malicious clinician invoking break-glass without genuine cause** | Detected, not prevented | The system does not verify the *truthfulness* of the justification at request time — it can only be checked in the mandatory post-hoc review. A determined bad actor can still see the critical fields once; the system's guarantee is that they cannot do so without leaving a permanent, reviewable record. |
| L6 | **Compromise of the off-chain storage provider itself** (not just tampering, but denial of the data) | Not defended | If the off-chain store (real system: IPFS/MinIO) goes down or refuses to serve the file, the on-chain hash proves nothing was *tampered with*, but cannot make the file reappear. Redundant pinning/replication would be needed. |
| L7 | **The "ZK proof" in `cbcp.py` is simulated**, not a real zero-knowledge circuit | Explicitly documented | It is a hash commitment standing in for a real zk-SNARK. It demonstrates *where* a real proof would go in the protocol flow, and does not currently provide the actual zero-knowledge property (hiding the approved-hospital list from the verifier). |

---

## 4. Why Disclosing L1–L7 Matters

A security analysis that only lists what's defended is a marketing
document, not an engineering one. Naming exactly where the current
prototype's guarantees stop is what makes the *rest* of the analysis
credible — and it directly maps onto the "Future Work" section any
reviewer will expect: L1 and L3 are solved by moving to the real
Hyperledger Fabric deployment (already scaffolded in `fabric_healthcare/`);
L2, L5, and L7 are solved by replacing the simulated mechanisms with their
real cryptographic counterparts (real zk-SNARKs via circom/snarkjs); L4 and
L6 are open research problems in the wider field, not gaps unique to this
project.


---

## 6. Web application and API layer (added after the simulation)

| # | Threat | Defended? | Mechanism and limit |
|---|---|---|---|
| W1 | Reading a record without consent | Yes | Every doctor, lab, pharmacy and insurance route calls `require_consent` (`access.py`); denials are ledgered. Tested. |
| W2 | Stolen access token | Partly | Access tokens last 15 minutes; logout revokes the token; changing or resetting a password ends sessions on every device (`token_cutoffs`). Tokens live in `sessionStorage`, so an XSS bug could still steal one. |
| W3 | Stolen refresh token | Partly | Opaque, hashed in the database, rotated on each use; reusing an old one ends all sessions. |
| W4 | Password guessing | Partly | 5 failures in 5 minutes lock that username and address for 5 minutes. The counter is in memory, so it resets on restart and is per server. |
| W5 | Cross-site scripting | Partly | All dynamic text is escaped before it enters the page (`esc()`); no inline event handlers, no third-party scripts. A Content-Security-Policy (scripts only from this site, no inline scripts), X-Frame-Options, nosniff and Referrer-Policy headers are set for the web pages. |
| W6 | Cross-site request forgery | Yes (by design) | Auth uses a Bearer header, not cookies, so a foreign site cannot make the browser attach it. |
| W7 | An administrator reading patient data | Yes | The admin role has no route to patient records; it manages accounts, emergency permission and datasets. |
| W8 | Misuse of emergency access | Partly | Needs an admin-enabled doctor, a written reason (10+ characters), expires in 5 minutes, and is shown to the patient. It cannot stop a listed doctor who lies about the reason. |
| W9 | Password-reset abuse | Partly | Generic answer for unknown addresses, single-use token valid 30 minutes, 5 requests per 5 minutes. Tested in development mode only, not with a real mail server. |
| W10 | Contact-form spam | Partly | 5 messages per 5 minutes per address (in memory); no CAPTCHA. |
| W11 | Personal data kept after the patient leaves | Yes | Deletion request wipes name, age, gender, phone and email and closes the account; the ledger holds only ids. Backups and copies outside the system are not covered. |
| W12 | Third-party trackers or CDNs | Yes | None used; an automated audit checks all requests are same-origin. |
| W13 | Traffic sniffing | Not defended in development | The dev server uses plain HTTP. Production needs HTTPS in front (reverse proxy) and the `Secure` handling that follows. |
| W14 | Real Hyperledger Fabric trust | Partly | Verified on one machine with one peer and one orderer; certificates are made with openssl. A multi-organisation network with Fabric CA was not built. |

### Round 2 additions (security checklist)
- Rate limits on login, register, reset, forgot-password and contact (in memory).
- Honeypot on register and contact; 1 MB request body limit.
- `APP_ENV=production` hides /docs, /redoc, /openapi.json; `FORCE_HTTPS=1` adds redirect and HSTS.
- JWT library changed from python-jose to PyJWT (unfixed CVE). See `SECURITY_REVIEW.md`.

### Appointments
- Booking needs no consent and opens no records. A doctor sees patient id, time and reason only; the record still needs consent. Admin sees counts only.
- Ledger events for appointments hold ids only (no reason text). Deletion cancels open appointments and wipes reason text.

### Email code (OTP) for password reset
- 6-digit code, keyed hash only in the database, 10 minutes, single use, 5 tries, rate limited, same error for every failure. See `OTP_UI.md`.

### Location
- The patient's location stays in the browser (not sent, not stored, not on the ledger). Doctors publish a clinic point voluntarily; it is visible to signed-in patients only. `Permissions-Policy: geolocation=(self)`. See `SEARCH_AND_LOCATION.md`.

### Rebuilding the ledger
- A person with database access could rewrite the whole chain with valid hashes. Defence: signed anchors kept outside the server (and the optional Fabric copy); the old anchor fails against a rebuilt chain. Residual risk: whoever holds the signing key. See `LEDGER_PROOFS.md`.
