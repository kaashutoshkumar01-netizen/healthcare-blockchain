# Blockchain in Healthcare — Simulation Project

A runnable Python project demonstrating a blockchain-based approach to
cross-border, patient-controlled, multimodal healthcare data sharing —
built around a research gap identified across 25 papers (2024–2026): no
existing work combines cross-border governance, patient-held consent, and
multimodal data support in one verifiable architecture.

---

## Abstract

Healthcare data today is mostly locked inside single-hospital, single-country
databases. When a patient is treated in more than one country, or when
hospitals want to combine data to train AI models, there is no safe, legal,
patient-controlled way to do it. This project implements a small but complete
answer: a permissioned blockchain that gives each hospital network a
tamper-evident ledger, a patient-held encryption key that gates who can read
a record, a Cross-Border Consent Protocol (CBCP) that verifies access without
a live re-prompt for routine care, and a break-glass mechanism for the
unconscious-patient emergency case. The system is exercised against **real,
downloaded healthcare datasets** (55,500 patient admission records and 1,000
claims/transaction records), not only hand-typed examples.

---

## Literature Survey (Summary)

Based on a review of 25 well-cited papers on blockchain in healthcare,
published between 2024 and 2026, research consistently clusters around six
themes: security and privacy protection, blockchain combined with AI,
interoperability across systems, IoT and remote monitoring, adoption
barriers, and healthcare data management frameworks.

Across that same set of papers:
| Concept searched | Papers covering it (of 25) |
|---|---|
| Cross-border / jurisdiction | 0 |
| Multimodal data (scans + genomic + wearable together) | 0 |
| Patient-controlled access | 0 |
| Federated learning | 2 |
| GDPR mentioned | 1 |
| HIPAA mentioned | 2 |

**Gap:** no paper in the set combines cross-border governance, patient-held
consent, and multimodal data support in one working design. This project's
architecture is built specifically to close that combined gap.

---

## Architecture

```
                    ┌───────────────────────────────┐
                    │   Shared AI Learning Layer     │   (federated learning)
                    └───────────────┬────────────────┘
                    ┌───────────────┴────────────────┐
        ┌───────────▼───────────┐       ┌────────────▼───────────┐
        │  Country A Blockchain │◄─────►│  Country B Blockchain  │
        │  (Hyperledger-style)  │  ZK   │  (Hyperledger-style)   │
        └───────────┬───────────┘ Bridge└────────────┬───────────┘
                    ┌───────────────┴────────────────┐
                    │  Patient Identity & Consent     │  (patient holds the key)
                    └───────────────┬────────────────┘
                    ┌───────────────┴────────────────┐
                    │  Data Sources: EHR, scans, DNA, │
                    │  wearables                      │
                    └─────────────────────────────────┘
```

| Layer | File | What it does in this project |
|---|---|---|
| Data Sources | `main.py`, `real_data_loader.py` | Real patient admission records (name, doctor, hospital, diagnosis) |
| Patient Identity & Consent | `security.py`, `cbcp.py`, `consent_manager.py` | Patient-held Fernet key; tiered consent (basic auto-share vs. full history opt-in) |
| National Blockchain | `blockchain.py`, `node_server.py` | SHA-256 hash-linked blocks; real independent HTTP node processes for genuine multi-node consensus |
| Cross-Border Bridge | `cbcp.py` | Full 7-step Cross-Border Consent Protocol, `consent_i = (v_i, H_i)` |
| Emergency Access | `emergency_access.py` | Break-glass access for unconscious patients — critical fields only, mandatory post-hoc review |
| Multimodal / Off-Chain | `offchain_store.py` | Large files (imaging) stored off-chain; only a hash committed on-chain |
| Shared AI Learning | `federated.py` | Federated weight-averaging across hospitals, using real per-hospital admission counts |
| Operational store | `sql_database.py` | Fast day-to-day transactional store used alongside the ledger in `hospital_node.py` |

---

## Security Analysis

- **Confidentiality:** records are encrypted with a Fernet symmetric key
  before ever being written to the blockchain.
- **Integrity:** each block's hash depends on its own content and the
  previous block's hash — tampering is detectable by `is_chain_valid()`,
  measured at 100% detection accuracy across 30 trials (see `evaluate.py`).
- **Access control:** tiered — a basic profile auto-shares on hospital
  check-in, while full history requires explicit patient opt-in (see
  `consent_manager.py`).
- **Full threat model:** see `../docs/THREAT_MODEL.md` for defended and explicitly
  undefended attack classes (Sybil identity, MITM, key loss, the simulated
  ZK proof's current limitations).
- **Known limitations of the single-process prototype** (the multi-node
  demo below addresses the first point):
  - `blockchain.py` alone is single-process — no real network. `node_server.py`
    fixes this with genuinely independent HTTP processes and real consensus.
  - Proof-of-work difficulty is deliberately tiny so demos run instantly;
    production would use Hyperledger Fabric's ordering service instead
    (see the companion `fabric_healthcare/` deployment package).
  - Key management is simplified — a real system would use a patient-held
    hardware wallet or self-sovereign identity provider.

---

## Real Datasets (not synthetic)

`real_data_loader.py` loads two **real, downloaded** datasets (not generated
by this project):

| File | Records | Source |
|---|---|---|
| `real_data/healthcare_patients_dataset.csv` | 55,500 (verified by row count) | Kaggle "Healthcare Dataset" (prasad22), mirrored at `github.com/imranbdcse/healthcaredatasets` |
| `real_data/healthcare_claims_transactions.xlsx` | 1,000 (verified) | `github.com/shivaprasad1808/Healthcare_claims_dataset` |

The patient dataset includes real patient names, ages, blood types, medical
conditions, **40,341 unique doctor names**, **39,876 unique hospital names**,
insurance providers, and billing amounts. The claims dataset includes real
claim IDs, billed/allowed/paid amounts, and claim outcomes.

`main.py` and `gap_closing_demo.py` both pull a real patient record and two
real, distinct hospital names from this dataset instead of placeholder
strings.

`scale_test_real_data.py` characterizes how the system performs when loaded
with these real records at full volume (55,500 and 1,000 rows respectively).
`dataset_generator.py` and `scale_test.py` are earlier synthetic-data
versions, kept only for reference.

Run it:
```bash
python3 real_data_loader.py        # sanity-check both datasets load correctly
python3 scale_test_real_data.py    # load performance at real-world volume
```

---

## Real Multi-Node Network (not a simulation)

`node_server.py` is a genuine, independent blockchain node — built on
Python's standard library `http.server` only. Running two instances of it as
separate OS processes gives you a real distributed system: separate memory,
communication only over HTTP, and real consensus via the longest-valid-chain
rule.

`run_real_network_demo.py` launches two such processes, registers them as
peers, submits a transaction to one, mines a real proof-of-work block, and
shows the second node adopting it purely through network consensus — never
through shared memory.

Run it:
```bash
python3 run_real_network_demo.py
```

---

## Single-Node Continuous Transaction Simulation

`hospital_node.py` and `run_node_simulation.py` model one hospital node
continuously processing real staff transactions. Every transaction is
written to the SQL table (the fast, operational, day-to-day store) and the
blockchain ledger (the tamper-evident accountability record) together.

A role-based access control (RBAC) table governs every action:

| Role | Allowed actions |
|---|---|
| Doctor | Create record, update record, read record, issue prescription |
| Nurse | Read record, record vitals |
| Admin | Read record, manage users — **cannot** create or edit medical records |
| External hospital | Read record (subject to the separate cross-border consent check) |
| Patient | Read own record |

The demo also has someone bypass the application and edit a SQL row
directly. `verify_integrity()` cross-checks that row's current content
against the hash the blockchain recorded at write time, and flags the
mismatch immediately. Every action (approved or denied) is written to an
audit log.

Run it:
```bash
python3 run_node_simulation.py
```

---

## Privacy, Emergency Access & Tiered Consent

`consent_manager.py`, `emergency_access.py`, and `privacy_emergency_demo.py`
address four specific design questions directly:

- **Privacy mechanism:** encryption + tiered data minimization + mandatory
  purpose-of-access tagging on every request.
- **Unconscious-patient emergencies:** `emergency_access.py` implements
  break-glass access — no live consent is possible, so a clinician instead
  supplies identity + justification, and receives *only* a minimal critical
  subset (blood type, allergies, chronic conditions, current medications),
  never the full history. The event is logged and flagged for mandatory
  post-hoc review.
- **Cross-border friction:** `consent_manager.py` makes hospital *check-in*
  itself the authorization for a basic profile — no separate consent prompt
  for routine care. Full history still requires an earlier, explicit opt-in.
- **Patient-only audit visibility:** `get_audit_log_for_patient()` returns
  the full "who accessed what, and why" log only to the patient themself —
  any other caller is denied.

Run it:
```bash
python3 privacy_emergency_demo.py
```

---

## The Flagship Demonstration — All Three Gaps, One Run, Real Data

`gap_closing_demo.py` proves the whole research contribution end to end,
using a **real patient record and two real hospital names** pulled from the
dataset:

- **Step 1 (Gap 3 — Multimodal):** a 64MB imaging file is stored off-chain;
  only its content hash goes on the blockchain.
- **Step 2 (Gaps 1 & 2 — Cross-Border, Patient-Controlled):** the real
  "abroad" hospital requests access; the CBCP runs all 6 steps live in the
  terminal, and only then is the real diagnosis note decrypted.
- **Step 3 (Gap 2, continued):** the patient revokes consent; the next
  access attempt is denied instantly.
- **Step 4 (Gap 3, continued):** the off-chain imaging file is tampered
  with; the on-chain hash catches it immediately.
- **Step 5 (bonus):** federated learning across the two real hospitals,
  using their *real* admission counts from the dataset as the local data
  size, not an arbitrary number.

Run it:
```bash
python3 gap_closing_demo.py
```

---

## Automated Tests & Formal Evaluation

`tests/test_suite.py` — 30 automated `pytest` assertions covering every
module (blockchain tamper detection, encryption round-trips, CBCP
grant/deny/revoke, off-chain integrity, tiered consent, break-glass access,
federated averaging). Run with:
```bash
pytest tests/test_suite.py -v
```

`evaluate.py` — formal evaluation with 30 repeated trials per metric
(mean, standard deviation, min, max), not single-run anecdotes:
```bash
python3 evaluate.py
```

---

## Project Structure

```
healthcare_blockchain_sim/
├── blockchain.py                # Block + HealthcareBlockchain classes
├── sql_database.py              # SQLite operational store (used by hospital_node.py)
├── security.py                  # Encryption, hashing, consent-check helpers
├── hospital_node.py             # Single node: RBAC + writes to both ledger and SQL
├── run_node_simulation.py       # Continuous transactions, access control, tamper test, audit log
├── cbcp.py                      # Cross-Border Consent Protocol (the core algorithm)
├── offchain_store.py            # Off-chain multimodal storage simulation
├── federated.py                 # Federated learning aggregation simulation
├── gap_closing_demo.py          # FLAGSHIP: all three research gaps, real data
├── main.py                      # Cross-border, two-country demo, real data
├── node_server.py               # Real independent HTTP blockchain node
├── run_real_network_demo.py     # Two real node processes + real consensus
├── consent_manager.py           # Tiered consent, purpose logging, patient-only audit
├── emergency_access.py          # Break-glass emergency access control
├── privacy_emergency_demo.py    # Privacy / emergency / consent scenarios end to end
├── real_data_loader.py          # Loads the two real datasets below
├── scale_test_real_data.py      # Load performance test on real data
├── evaluate.py                  # Formal evaluation, 30 trials per metric
├── requirements.txt             # Python dependencies
├── (docs/THREAT_MODEL.md)              # Named defended / undefended attack classes
├── dataset_generator.py         # (superseded) synthetic data generator
├── scale_test.py                # (superseded) load test on synthetic data
├── tests/
│   └── test_suite.py            # 30 automated pytest assertions
├── real_data/
│   ├── healthcare_patients_dataset.csv       # 55,500 real records
│   └── healthcare_claims_transactions.xlsx   # 1,000 real transaction records
└── README.md                    # This file
```

## How to Run (Linux / any system with Python 3)

```bash
# one-time setup
pip install -r requirements.txt

# core demos
python3 main.py                    # cross-border demo, real patient/hospital data
python3 run_node_simulation.py     # RBAC, tamper detection, audit log
python3 gap_closing_demo.py        # FLAGSHIP: all 3 gaps, real data
python3 run_real_network_demo.py   # real 2-process network + consensus
python3 privacy_emergency_demo.py  # privacy, break-glass, tiered consent
python3 real_data_loader.py        # verify real datasets load correctly
python3 scale_test_real_data.py    # load performance test, real data

# quality assurance
pytest tests/test_suite.py -v      # 30 automated assertions
python3 evaluate.py                # formal 30-trial metrics
```

Place `healthcare_patients_dataset.csv` and `healthcare_claims_transactions.xlsx`
inside a `real_data/` folder alongside these scripts before running anything
that imports `real_data_loader` (`main.py`, `gap_closing_demo.py`,
`scale_test_real_data.py`).
