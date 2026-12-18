import hashlib
import hmac
import json
import os
from pathlib import Path


def _load_key():
    import os
    from pathlib import Path

    key_path = Path(
        os.environ.get(
            "PATIENT_RECORD_HMAC_KEY_FILE",
            Path.home() / ".config/healthcare-blockchain/patient_record_hmac.key"
        )
    )

    if not key_path.is_file():
        raise RuntimeError("Patient HMAC key file not found")

    if os.name == "posix":
        mode = key_path.stat().st_mode & 0o777
        if mode != 0o600:
            raise RuntimeError("Patient HMAC key must have permissions 600")

    key = key_path.read_bytes()

    if len(key) != 32:
        raise RuntimeError("Patient HMAC key must be exactly 32 bytes")

    return key

def canonical_patient_record(patient):
    """Create a deterministic representation of a patient record."""

    record = {
        "schema": "patient-record-v1",
        "patient_id": patient.patient_id,
        "user_id": patient.user_id,
        "name": patient.name,
        "age": patient.age,
        "gender": patient.gender,
        "phone": patient.phone,
    }

    return json.dumps(
        record,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def calculate_patient_fingerprint(patient):
    """Generate an HMAC-SHA256 fingerprint."""

    key = _load_key()
    canonical_data = canonical_patient_record(patient)

    return hmac.new(
        key,
        canonical_data,
        hashlib.sha256,
    ).hexdigest()


def fingerprints_match(current, anchored):
    """Compare fingerprints without timing-sensitive equality."""

    return hmac.compare_digest(current, anchored)
