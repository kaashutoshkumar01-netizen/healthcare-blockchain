"""Optional privacy-minimized audit mirroring to a Hyperledger Fabric network.

Disabled by default. Enable with FABRIC_MIRROR=1 and the required environment
settings. Approved audit event categories are submitted asynchronously through
the Fabric peer CLI using the RecordEvent chaincode function.

Privacy rules:
- Only explicitly allowlisted event categories are mirrored.
- Patient IDs, doctor IDs, request IDs, reasons, and other event payload fields
  are discarded before an event enters the submission queue.
- Unknown event categories are rejected.
- LEDGER_ANCHOR is handled separately: its hash, height, timestamp, key ID,
  Ed25519 public key, and signature are retained after backend validation.
- Detailed application audit records remain in the local ledger.

The background worker retries failed submissions and tracks in-memory counts.
This does not guarantee delivery if the process stops or the Fabric network
remains unavailable. Anchor signatures are validated by this backend before
submission; independent chaincode-side signature verification is separate.

Settings:
  FABRIC_PEER_BIN, FABRIC_CFG_PATH, FABRIC_MSP_ID, FABRIC_MSP_DIR,
  FABRIC_PEER_A_ADDR, FABRIC_PEER_A_TLS_CA,
  FABRIC_PEER_B_ADDR, FABRIC_PEER_B_TLS_CA,
  FABRIC_ORDERER_ADDR, FABRIC_ORDERER_CA,
  FABRIC_CHANNEL (default healthchannel),
  FABRIC_CC (default healthcare)
"""
import json
import logging
import os
import queue
import subprocess
import threading

log = logging.getLogger("fabric_mirror")
_q = queue.Queue()
_worker = None
_stats = {"sent": 0, "failed": 0}
_lock = threading.Lock()
RETRIES = 3



# Explicit allowlist: only the event category is shared with Fabric.
# Identifiers and other event fields remain in the local ledger.
SAFE_EVENT_TYPES = frozenset({
    "ACCESS_GRANTED", "ACCESS_DENIED",
    "CONSENT_GRANTED", "CONSENT_REVOKED",
    "EMERGENCY_APPROVED", "EMERGENCY_DENIED",
    "APPOINTMENT_REQUESTED", "APPOINTMENT_CANCELLED",
    "APPOINTMENT_RESCHEDULED", "APPOINTMENT_CONFIRMED",
    "APPOINTMENT_DECLINED", "APPOINTMENT_COMPLETED",
    "LAB_RESULT_ADDED", "PRESCRIPTION_CREATED",
    "PRESCRIPTION_DISPENSED", "CLAIM_SUBMITTED",
    "CLAIM_APPROVED", "CLAIM_REJECTED",
    "FHIR_EXPORT", "FHIR_EXPORT_INTEGRITY_BLOCKED",
    "TRAVEL_SHARE_CREATED", "TRAVEL_SHARE_REVOKED",
    "TRAVEL_SHARE_OPENED", "TRAVEL_VISIT_NOTE",
    "TRAVEL_DOCUMENT_READ", "DOCUMENT_INTEGRITY_FAILED",
    "NETWORK_PEER_ADDED", "NETWORK_ANCHOR_RECEIVED",
    "NETWORK_ANCHOR_MISMATCH", "NETWORK_ANCHOR_VERIFIED",
    "NETWORK_PEER_REMOVED",
    "USER_CREATED", "USER_DISABLED", "USER_ENABLED",
    "PASSWORD_RESET_BY_ADMIN", "PASSWORD_CHANGED",
    "LOGOUT", "PASSWORD_RESET_BY_EMAIL",
    "REFRESH_TOKEN_REUSE_DETECTED",
    "INTEGRITY_BLOCKED", "EMERGENCY_INTEGRITY_BLOCKED",
    "RESEARCH_DATA_IMPORTED",
    "RESEARCH_OPTIN", "RESEARCH_OPTOUT",
    "DELETION_REQUESTED", "DELETION_COMPLETED",
    "EMERGENCY_PERMISSION_ENABLED", "EMERGENCY_PERMISSION_DISABLED",
    "HEALTH_PROFILE_UPDATED",
})

def _sanitize_event(event: dict):
    """Return privacy-minimized Fabric payload, or None if not approved."""
    import base64
    import hashlib
    import math
    import re
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    if not isinstance(event, dict):
        return None

    event_type = event.get("type")
    if not isinstance(event_type, str):
        return None

    if event_type in ("CONSENT_GRANTED", "CONSENT_REVOKED"):
        # Only a versioned SHA-256 commitment is sent to Fabric.
        if set(event) - {
            "type", "commitment_version", "consent_commitment",
            "patient_id", "doctor_id", "consent_id", "nonce",
            "scopes", "purpose", "expires_at", "referenced_consent_id",
        }:
            return None

        version = event.get("commitment_version")
        commitment = event.get("consent_commitment")

        if version != 1 or isinstance(version, bool):
            return None
        if not isinstance(commitment, str) or not re.fullmatch(
            r"[a-f0-9]{64}", commitment
        ):
            return None

        return {
            "type": event_type,
            "commitment_version": 1,
            "consent_commitment": commitment,
        }

    if event_type in SAFE_EVENT_TYPES:
        # Deliberately discard every field except the approved event category.
        return {"type": event_type}

    if event_type != "LEDGER_ANCHOR":
        return None

    required = {
        "type", "height", "head_hash", "merkle_root",
        "created_at", "key_id", "algorithm", "public_key", "signature",
    }
    if set(event) != required:
        return None

    height = event["height"]
    created_at = event["created_at"]

    if isinstance(height, bool) or not isinstance(height, int) or height < 0:
        return None
    if isinstance(created_at, bool) or not isinstance(created_at, (int, float)):
        return None
    if not math.isfinite(created_at):
        return None

    if not re.fullmatch(r"[a-f0-9]{64}", str(event["head_hash"])):
        return None
    if not re.fullmatch(r"[a-f0-9]{64}", str(event["merkle_root"])):
        return None
    if not re.fullmatch(r"[a-f0-9]{16}", str(event["key_id"])):
        return None
    if event["algorithm"] != "Ed25519":
        return None

    try:
        public_key = base64.b64decode(event["public_key"], validate=True)
        signature = base64.b64decode(event["signature"], validate=True)
        if len(public_key) != 32 or len(signature) != 64:
            return None

        expected_key_id = hashlib.sha256(public_key).hexdigest()[:16]
        if expected_key_id != event["key_id"]:
            return None

        message = (
            f"healthcare-ledger-anchor|{height}|{event['head_hash']}|"
            f"{event['merkle_root']}|{created_at}"
        ).encode()

        Ed25519PublicKey.from_public_bytes(public_key).verify(
            signature, message
        )
    except (ValueError, TypeError, InvalidSignature):
        return None

    return dict(event)


def enabled() -> bool:
    return os.environ.get("FABRIC_MIRROR") == "1"


def stats() -> dict:
    return {"enabled": enabled(), "sent": _stats["sent"], "failed": _stats["failed"], "queued": _q.qsize()}


def _command(event: dict):
    e = os.environ
    return [
        e.get("FABRIC_PEER_BIN", "peer"), "chaincode", "invoke",
        "-o", e["FABRIC_ORDERER_ADDR"], "--tls", "--cafile", e["FABRIC_ORDERER_CA"],
        "-C", e.get("FABRIC_CHANNEL", "healthchannel"), "-n", e.get("FABRIC_CC", "healthcare"),
        "--peerAddresses", e["FABRIC_PEER_A_ADDR"],
        "--tlsRootCertFiles", e["FABRIC_PEER_A_TLS_CA"],
        "--peerAddresses", e["FABRIC_PEER_B_ADDR"],
        "--tlsRootCertFiles", e["FABRIC_PEER_B_TLS_CA"],
        "--waitForEvent", "--waitForEventTimeout", "30s",
        "-c", json.dumps({"function": "RecordEvent", "Args": [str(event.get("type", "UNKNOWN")), json.dumps(event, sort_keys=True)]}),
    ]


def _env():
    e = dict(os.environ)
    e.update({
        "CORE_PEER_TLS_ENABLED": "true", "CORE_PEER_LOCALMSPID": e.get("FABRIC_MSP_ID", ""),
        "CORE_PEER_MSPCONFIGPATH": e.get("FABRIC_MSP_DIR", ""),
        "CORE_PEER_ADDRESS": e.get("FABRIC_PEER_A_ADDR", ""),
        "CORE_PEER_TLS_ROOTCERT_FILE": e.get("FABRIC_PEER_A_TLS_CA", ""),
        "FABRIC_CFG_PATH": e.get("FABRIC_CFG_PATH", ""),
    })
    return e


def _run():
    while True:
        event = _q.get()
        ok = False
        for attempt in range(RETRIES):
            try:
                p = subprocess.run(_command(event), env=_env(), capture_output=True, text=True, timeout=60)
                if "status:200" in (p.stdout + p.stderr):
                    ok = True
                    break
                log.warning("fabric invoke failed (try %d): %s", attempt + 1, (p.stderr or p.stdout)[-300:])
            except Exception as exc:        # missing binary, timeout, ...
                log.warning("fabric invoke error (try %d): %s", attempt + 1, exc)
        with _lock:
            _stats["sent" if ok else "failed"] += 1
        _q.task_done()


def submit(event: dict) -> None:
    global _worker
    if not enabled():
        return False

    safe_event = _sanitize_event(event)
    if safe_event is None:
        log.warning("fabric mirror rejected an unapproved or invalid event")
        return False

    with _lock:
        if _worker is None:
            _worker = threading.Thread(target=_run, daemon=True, name="fabric-mirror")
            _worker.start()

    _q.put(safe_event)
    return True


def _wait_queue_idle(timeout=120):
    """Block until the queue is empty (used by tests and shutdown scripts)."""
    done = threading.Event()
    threading.Thread(target=lambda: (_q.join(), done.set()), daemon=True).start()
    return done.wait(timeout)


def wait_idle(timeout=120):
    try:
        import durable_outbox
        if not durable_outbox.wait_target_idle("fabric", timeout): return False
    except Exception:
        pass
    return _wait_queue_idle(timeout)
