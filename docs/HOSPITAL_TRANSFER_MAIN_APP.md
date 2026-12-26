# Hospital-to-hospital transfer in the main app dashboard

Runs on the main app's own database and ledger. Hyperledger Fabric is not involved and was not changed.

Where: Doctor dashboard > "Send a document to another hospital". API: `GET /transfers/hospitals`, `POST /transfers`, `GET /transfers/outbox|inbox|all`, `GET /transfers/{id}/receive`, `PUT /transfers/staff-hospital` (admin).

Rules enforced on the server:
- The sender needs the patient's current consent (documents scope); the document must belong to that patient.
- The receiving hospital gets it only if a doctor there also holds the patient's consent, otherwise the transfer is stored as DENIED.
- The receiver must hold consent at the moment of receipt; the file is read back, its SHA-256 is compared with the hash recorded at transfer time (mismatch: refused).
- Ledger events: HOSPITAL_TRANSFER_DELIVERED / _DENIED / _RECEIVED, with ids, hospital names and hashes only (no patient data).

Test (backend/test_hospital_transfer.py, real HTTP API in a throw-away directory): 6 hospitals, all 30 ordered pairs deliver identical bytes with SHA-256 verified;
DENIED without consent at the receiver; sender without consent refused; revoked consent blocks receipt; wrong hospital cannot receive; ledger holds the events, no patient data.
Browser check: doctor at Hospital A sent to Hospital B (DELIVERED) and Hospital E (DENIED, no consent); doctor at Hospital B received and saw SHA-256 VERIFIED.
Honest scope: hospitals are names assigned to doctors (Admin > Set hospital); documents stay on the app's own encrypted storage; a transfer shares access, it does not copy the file.
