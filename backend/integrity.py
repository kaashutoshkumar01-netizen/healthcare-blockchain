"""Blockchain-backed data integrity.

The ledger stores a keyed SHA-256 (HMAC) fingerprint of each clinical row at the moment it is created
(never the data itself). Later, the row in the normal database can be re-hashed and compared
with the fingerprint on the ledger. If someone edits the database directly (the classic insider
attack), the two no longer match and a DATA_INTEGRITY_FAILED event is written to the ledger.
"""
import hashlib
import hmac
import json
import os

import ledger_bridge


def fingerprint(kind: str, **fields) -> str:
    body = json.dumps({"kind": kind, **fields}, sort_keys=True, separators=(",", ":"), default=str)
    # keyed (HMAC) so the fingerprint on the public ledger cannot be guessed offline from likely lab values
    key = hashlib.sha256(b"ledger-data-fingerprint|" + os.environ.get("HEALTHCARE_SECRET_KEY", "").encode()).digest()
    return hmac.new(key, body.encode(), hashlib.sha256).hexdigest()


def lab_fp(r) -> str:
    return fingerprint("lab", patient_id=r.patient_id, lab_user_id=r.lab_user_id, test_name=r.test_name, result=r.result)


def rx_fp(r) -> str:
    # status/dispensed fields are meant to change, so only the prescribed content is fingerprinted
    return fingerprint("rx", patient_id=r.patient_id, doctor_id=r.doctor_id, medication=r.medication, dosage=r.dosage)


def verify(event_type: str, id_key: str, row_id: int, recomputed: str) -> dict:
    found = ledger_bridge.find_event(event_type, id_key, row_id)
    if not found:
        return {"status": "NO_LEDGER_ANCHOR", "message": "No ledger fingerprint exists for this record (it predates the integrity feature)."}
    idx, block_hash, rec = found
    recorded = rec.get("data_hash")
    if not recorded:
        return {"status": "NO_LEDGER_ANCHOR", "block": idx, "message": "The ledger entry for this record has no fingerprint (older record)."}
    ok = recorded == recomputed
    out = {"status": "MATCH" if ok else "TAMPERED", "block": idx, "block_hash": block_hash,
           "ledger_fingerprint": recorded, "database_fingerprint": recomputed,
           "message": "Database record matches the fingerprint written on the ledger." if ok
           else "The database record was changed after it was written to the ledger."}
    if not ok:
        ledger_bridge.record_event("DATA_INTEGRITY_FAILED", ref_event=event_type, ref_id=row_id, ref_block=idx)
    return out
