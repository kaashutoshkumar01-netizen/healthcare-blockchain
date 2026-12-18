import base64
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import fabric_mirror


def test_patient_identifiers_are_removed():
    event = {
        "type": "ACCESS_DENIED",
        "patient_id": 123,
        "doctor_id": 456,
        "reason": "no valid consent",
        "role": "doctor",
    }

    result = fabric_mirror._sanitize_event(event)

    assert result == {"type": "ACCESS_DENIED"}


def test_unknown_events_are_rejected():
    assert fabric_mirror._sanitize_event({
        "type": "UNKNOWN_PRIVATE_EVENT",
        "patient_id": 123,
    }) is None


def test_patient_fingerprints_are_rejected():
    assert fabric_mirror._sanitize_event({
        "type": "PATIENT_RECORD_FINGERPRINT",
        "event_id": "a" * 64,
        "patient_id": 123,
        "version": 1,
        "fingerprint": "b" * 64,
    }) is None


def test_signed_anchor_preserves_verification_fields():
    import hashlib
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )

    anchor = {
        "type": "LEDGER_ANCHOR",
        "height": 10,
        "head_hash": "a" * 64,
        "merkle_root": "b" * 64,
        "created_at": 1790000000.123,
        "key_id": hashlib.sha256(public_key).hexdigest()[:16],
        "algorithm": "Ed25519",
        "public_key": base64.b64encode(public_key).decode(),
    }

    message = (
        f"healthcare-ledger-anchor|{anchor['height']}|"
        f"{anchor['head_hash']}|{anchor['merkle_root']}|"
        f"{anchor['created_at']}"
    ).encode()

    anchor["signature"] = base64.b64encode(
        private_key.sign(message)
    ).decode()

    result = fabric_mirror._sanitize_event(anchor)

    assert result == anchor


def test_malformed_anchor_is_rejected():
    anchor = {
        "type": "LEDGER_ANCHOR",
        "height": 10,
        "head_hash": "invalid",
        "merkle_root": "b" * 64,
        "created_at": 1790000000.123,
        "key_id": "c" * 16,
        "algorithm": "Ed25519",
        "public_key": base64.b64encode(b"k" * 32).decode(),
        "signature": base64.b64encode(b"s" * 64).decode(),
    }

    assert fabric_mirror._sanitize_event(anchor) is None


def test_newly_approved_events_remove_all_payload_fields():
    event_types = [
        "INTEGRITY_BLOCKED",
        "EMERGENCY_INTEGRITY_BLOCKED",
        "RESEARCH_DATA_IMPORTED",
    ]

    for event_type in event_types:
        event = {
            "type": event_type,
            "patient_id": 123,
            "doctor_id": 456,
            "request_id": 789,
            "by_admin": 10,
            "reason": "private test data",
            "integrity_status": "FAILED",
        }

        result = fabric_mirror._sanitize_event(event)

        assert result == {"type": event_type}, (
            f"Unexpected payload retained for {event_type}: {result}"
        )
