# Patients, doctors, labs, pharmacies and insurers in the Hyperledger (Fabric) dashboard

Before: only an administrator could sign in to `/fabric-dashboard`. Now all three roles can; the server (`backend/routers/fabric_portal.py`, `/fabric/portal/*`) decides what each may do. Admin pages and routes are unchanged and still admin-only.

| | Patient | Doctor | Admin |
|---|---|---|---|
| Sees | own records only (Fabric id `PT<patient_id>`) | records whose on-chain consent approves the doctor's hospital, or whose home hospital it is | everything (existing pages) |
| Access (retrieve) | yes, as own home hospital | yes, as own hospital | existing pages |
| Transfer to another hospital | yes | yes (only for records the doctor may see) | existing pages |
| Upload | own record | for patients the hospital may see | existing pages |
| Consent / audit trail | own | patients the hospital may see | all |

**What / Why / How.** The doctor's Fabric hospital is the letter at the end of the hospital name an admin assigns in the main app (e.g. "Hospital C" -> C); a patient with no hospital is homed at Hospital A. A patient first presses *Enable my Fabric record* and chooses which hospitals may read it. Every access and every transfer still goes through the chaincode: a hospital the patient has not approved is DENIED and the denial is written to the ledger. The file is fetched, decrypted with that hospital's key and its SHA-256 compared with the hash on Fabric. Only hashes and pointers are on the ledger.

**Limits (honest).** Consent cannot be changed afterwards from the dashboard: the chaincode needs the patient's own Fabric certificate, which the backend does not hold. Enabling is therefore the patient's one-time choice here. Hospitals are matched by name; a doctor with no hospital assigned gets a clear message. Patient/doctor accounts of the main app are reused; the main-app consent model (per doctor) is separate from Fabric consent (per hospital).

**Tests.** `backend/test_fabric_portal.py` (offline, in-memory chaincode stand-in). Live run on a 5-hospital native Fabric network with mock IPFS: 31/31 API checks (patient sees only own, doctor sees only consented, wrong hospital 403, unapproved hospital DENIED on chaincode, SHA-256 verified, audit entries) and a Playwright browser run for patient, doctor and admin. Not tested: a real (non-mock) IPFS node, the user's own 2-org network.

## Lab, pharmacy and insurance, and the sample dataset records

- **Lab / pharmacy / insurance** sign in with their main-app account and act as the hospital an admin assigned to them. Same consent rules as a doctor: they see, access and transfer only records whose on-chain consent approves their hospital. Lab and pharmacy may upload; **insurance cannot upload or create records** (read and forward only).
- **Sample dataset records** (`backend/datasets/real_data/healthcare_patients_dataset.csv`): staff search the rows and press *Put on Fabric* (`POST /fabric/portal/dataset/import`); the row is encrypted off-chain, its hash goes on the ledger and the sample patient `DSP<row>` approves all hospitals (same as the admin transfer panel). It then shows up in every hospital's record list, can be accessed and transferred. A patient presses *Load my sample record* (`POST /fabric/portal/sample`) which puts one sample record into their own Fabric record, under their own consent. Patients cannot read other people's sample rows.
- Tested live (5 hospitals, mock IPFS): lab, pharmacy, insurance login; patient sample load; lab/pharmacy/insurance read the patient record with SHA-256 verified; hospital not approved -> 403/DENIED; lab -> hospital E transfer OK; pharmacy -> unapproved hospital DENIED; insurance upload 403; dataset import by lab, then read by doctors, pharmacy and insurance, doctor transfer; patient and insurance cannot import. 22 of 24 checks passed on the final re-run; the two "failures" were only the one-time steps (enable, load sample) repeated on an already-enabled patient, and both passed on the fresh run.

## How a transfer is secured, and what every role now sees

- **Hash:** created by the backend at upload (SHA-256 of the file); the file is AES-GCM encrypted and kept off-chain (IPFS / MinIO). Only the hash and a pointer go on Fabric (`CreateMedicalRecord`).
- **Block:** the transaction is endorsed by several hospital peers, ordered by the Raft orderers, validated by every peer (code VALID) and committed in a block. Each block header holds the previous block's hash.
- **Accept / reject:** a transfer is the transaction `RequestCrossBorderAccess`; the chaincode checks the patient's on-chain consent for the receiving hospital. Allowed -> ACCEPTED, otherwise REJECTED; both are written to the ledger (audit entry with transaction id). The receiving hospital then also accepts the file only if its SHA-256 equals the ledger hash.
- **Every role** (patient, doctor, lab, pharmacy, insurance) now has, in "My records": the explanation card, read-only **Network status** (peers, orderers, endorsement needed, ledger agreement), **Ledger activity** limited to the patients they may see, and **Prove on ledger** (block number, previous/data/header hash, validation code, hash-chain check) via `GET /fabric/portal/status|ledger|proof/{txid}`. A proof is only served for transactions that belong to a patient the account may see. Transfer results show the decision, consent version and transaction id.
- **Still admin-only on purpose:** topology / node control, Hardhat and Sepolia anchoring controls, registering arbitrary patients, submitting raw audit events, user management. Consent grant/revoke is not available to anyone in this dashboard (needs the patient's own Fabric certificate).
- **AI assistant:** floating widget in both dashboards for all roles; it now knows this transfer flow and can explain it. It never receives records.
- Live test (5 hospitals): accepted transfer in block 13 and rejected transfer in block 14, both VALID with hash chain verified; other roles get 403 for those transactions; status works for all roles. Browser run for lab and patient, no JS errors.
