"""Upload / retrieve flow shared by the dashboard (/fabric/storage/*) and the terminal tool (tools/fabric_cli.py).

upload: SHA-256 of the file -> (optional) AES-256-GCM encryption with a random document key -> store the bytes in IPFS or
MinIO -> wrap the key for every hospital with X25519 -> write pointer + SHA-256 to Fabric (CreateMedicalRecord).
retrieve (as any hospital, default B): chaincode consent check + audit entry -> fetch -> unwrap key with that hospital's private key -> decrypt ->
compare SHA-256 with the hash on Fabric."""
import json
import os
import threading

import fabric_client as fc
import keywrap
import storage_backends as sb

_STORE = os.environ.get("FABRIC_STORE_FILE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "fabric_store.json"))
_lock = threading.Lock()


def _store():
    return os.environ.get("FABRIC_STORE_FILE", _STORE)


def load():
    try:
        with open(_store()) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(d):
    tmp = _store() + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, _store())


def upload(patient_id, record_id, filename, data: bytes, backend=None, encrypt=True, from_hospital="A"):
    digest = sb.sha256_hex(data)
    stored, wrapped = data, {}
    if encrypt:
        key, stored = keywrap.encrypt_document(data)
        wrapped = {"Hospital" + x: keywrap.wrap_for("Hospital" + x, key) for x in fc._orgs_all()}
    pointer, used = sb.put(stored, filename, backend)
    rec = fc.create_record(patient_id, record_id, pointer, digest, from_hospital)
    with _lock:
        d = load()
        d[f"{patient_id}|{record_id}"] = {"filename": filename, "size": len(data), "backend": used, "pointer": pointer, "encrypted": encrypt, "wrapped": wrapped}
        _save(d)
    return {"success": True, "storage": used.upper(), "blockchain": "Hyperledger Fabric", "hospital": "Hospital" + from_hospital + "MSP", "patient_id": patient_id,
            "record_id": record_id, "filename": filename, "file_size": len(data), "pointer": pointer, "sha256": "sha256:" + digest,
            "encrypted": encrypt, "key_wrapped_for": list(wrapped), "fabric_committed": True,
            "fabric_transaction": (rec or {}).get("txId") or "see audit", "fabric_record": rec}


def retrieve(patient_id, record_id, to_hospital="B"):
    acc = fc.cross_hospital_request(patient_id, record_id, to_hospital)
    out = {"hospital": acc["hospital"], "patient_id": patient_id, "record_id": record_id,
           "fabric_authorization": "GRANTED" if acc["allowed"] else "DENIED", "fabric_channel": fc._common()["channel"],
           "fabric_transaction": acc.get("transaction_id"), "consent_version": acc.get("consent_version"), "reason": acc.get("reason")}
    if not acc["allowed"]:
        out.update(success=False, integrity="NOT-FETCHED", message="Chaincode denied access: the patient has not approved this hospital (the denial is on the ledger).")
        return out
    rows = fc.audit(patient_id)["audit"]
    out["fabric_audit_verified"] = any(r.get("action") == "ACCESS_GRANTED" and r.get("details", {}).get("recordId") == record_id for r in rows)
    meta = load().get(f"{patient_id}|{record_id}", {})
    blob = sb.get(acc["cid"])
    plain = blob
    if meta.get("encrypted"):
        try:
            plain = keywrap.decrypt_document(keywrap.unwrap("Hospital" + to_hospital, meta["wrapped"]["Hospital" + to_hospital]), blob)
        except Exception:
            out.update(success=False, integrity="DECRYPTION-FAILED", message="The stored file could not be decrypted: it was changed after upload or the key does not match.")
            return out
    got, want = sb.sha256_hex(plain), (acc.get("hash") or "").replace("sha256:", "")
    ok = got == want
    out.update(success=ok, integrity="SHA256-VERIFIED" if ok else "HASH-MISMATCH", verified_sha256=got, chain_sha256=want, downloaded_size=len(plain),
               storage="MINIO" if acc["cid"].startswith("minio://") else "IPFS", filename=meta.get("filename", "record.bin"),
               decrypted_with="Hospital " + to_hospital + " private key (X25519 unwrap)" if meta.get("encrypted") else "not encrypted", data=plain if ok else None,
               message="The backend confirmed that the downloaded file matches the hash stored on Hyperledger Fabric." if ok else
                       "Do NOT use this file: its hash differs from the one on the blockchain.")
    return out
