"""
ledger_bridge.py
----------------
Connects the FastAPI routers to the hash-chained ledger (blockchain.py).
Every consent change, doctor access decision (allowed OR denied) and emergency decision
is appended as a block. Blocks hold ONLY ids, the event type and a status; never names,
phone numbers or diagnoses.

Failure policy: the SQL change is committed first and always takes effect (a revoke must never
be blocked by a ledger problem). If the ledger append fails, the failure is logged and the
event is queued in memory (`pending_events`) so it can be retried; it is not silently lost.
"""
import json
import logging
import os
import sqlite3
import threading
import time

from blockchain import HealthcareBlockchain
import fabric_mirror
import hardhat_mirror
import durable_outbox
import ledger_proof

log = logging.getLogger("ledger_bridge")
_lock = threading.Lock()
_ledger = None
pending_events = []


def _ledger_path():
    return os.environ.get("LEDGER_DB", "ledger.db")


def _ensure_table(path):
    with sqlite3.connect(path) as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS blockchain_blocks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                block_index INTEGER NOT NULL UNIQUE,
                timestamp REAL NOT NULL,
                patient_record TEXT NOT NULL,
                previous_hash TEXT NOT NULL,
                nonce INTEGER NOT NULL,
                block_hash TEXT NOT NULL)"""
        )


def get_ledger():
    global _ledger
    if _ledger is None:
        path = _ledger_path()
        _ensure_table(path)
        _ledger = HealthcareBlockchain(difficulty=2, db_path=path)
    return _ledger


def reset_for_tests():
    global _ledger
    _ledger = None
    ledger_proof.reset_key()
    pending_events.clear()


def record_event(event_type, **fields):
    """Append one event block. Returns the block hash, or None if it had to be queued."""
    event = {"type": event_type, **fields}
    with _lock:
        # Retry older local-ledger failures without making the current event
        # depend on their success.
        for old in list(pending_events):
            try:
                get_ledger().add_patient_record(old)
                pending_events.remove(old)
            except Exception:
                log.exception("Earlier local ledger event is still pending")
                break

        # Only a local append failure queues this event. Mirror failures must
        # never cause a second local copy of an already-appended event.
        try:
            blk = get_ledger().add_patient_record(event)
        except Exception:
            log.exception("ledger append failed; event queued")
            pending_events.append(event)
            return None

        h = blk.hash
        _sign_safely(blk)

        try:
            durable_outbox.enqueue(event)
        except Exception:
            log.exception("Durable mirror outbox enqueue failed for %s", event_type)

        return h


def _sign_safely(block):
    try:
        ledger_proof.sign_block(_ledger_path(), block)
    except Exception:                                  # a signing problem must never block an event
        log.exception("could not sign block %s", block.index)


def _chain():
    return list(get_ledger().chain)


def merkle():
    with _lock:
        hs = [b.hash for b in _chain()]
        return {"blocks": len(hs), "root": ledger_proof.merkle_root(hs)}


def proof(index):
    with _lock:
        hs = [b.hash for b in _chain()]
        return {"index": index, "block_hash": hs[index], "blocks": len(hs), "root": ledger_proof.merkle_root(hs),
                "path": ledger_proof.merkle_proof(hs, index)}


def public_key():
    return ledger_proof.public_info(_ledger_path())


def anchor_now(store=True):
    with _lock:
        ledger_path = _ledger_path()
        a = ledger_proof.make_anchor(ledger_path, _chain(), store=store)
        info = ledger_proof.public_info(ledger_path)

    if store:
        durable_outbox.enqueue({
            "type": "LEDGER_ANCHOR",
            **a,
            "algorithm": info["algorithm"],
            "public_key": info["public_key"],
        }, targets=("fabric",))
    return a



def anchor_at(height):
    """Return a signed historical checkpoint without storing a new anchor."""
    with _lock:
        chain = _chain()
        if not isinstance(height, int) or isinstance(height, bool):
            raise ValueError("Anchor height must be an integer.")
        if not 0 <= height < len(chain):
            raise ValueError("Anchor height is outside the current chain.")
        return ledger_proof.make_anchor_at_height(
            _ledger_path(), chain, height
        )


def anchors():
    return ledger_proof.list_anchors(_ledger_path())


def check_anchor(a):
    with _lock:
        ok, why = ledger_proof.check_anchor(_ledger_path(), _chain(), a)
    return {"valid": ok, "message": why}


def status():
    with _lock:
        led = get_ledger()
        ok, msg = led.is_chain_valid()
        return {"blocks": len(led.chain), "valid": ok, "message": msg, "pending_events": len(pending_events),
                "fabric": fabric_mirror.stats(), "outbox": durable_outbox.status(), "signatures": ledger_proof.signature_report(_ledger_path(), led.chain)}


def blocks(limit=20):
    """Newest blocks first: index, time, event type and hashes only (events hold ids, no personal data)."""
    with _lock:
        out = []
        for b in reversed(get_ledger().chain[-limit:]):
            rec = b.patient_record
            if isinstance(rec, str):
                try:
                    rec = json.loads(rec)
                except Exception:
                    rec = {}
            out.append({"index": b.index, "timestamp": b.timestamp,
                        "event": (rec or {}).get("type", "GENESIS" if b.index == 0 else "UNKNOWN"),
                        "hash": b.hash, "previous_hash": b.previous_hash})
        return out


def events_for_patient(patient_id, limit=200):
    """Newest first: every ledger event that mentions this patient id (consent, access, denial, emergency...)."""
    with _lock:
        out = []
        for b in reversed(get_ledger().chain):
            rec = b.patient_record
            if isinstance(rec, str):
                try:
                    rec = json.loads(rec)
                except Exception:
                    continue
            if isinstance(rec, dict) and rec.get("patient_id") == patient_id:
                out.append({"block": b.index, "timestamp": b.timestamp, "event": rec.get("type", "UNKNOWN"),
                            "user_id": rec.get("doctor_id"), "role": rec.get("role"),
                            "action": rec.get("action"), "reason": rec.get("reason"),
                            "request_id": rec.get("request_id"),
                            "hospital": rec.get("hospital"),
                            "patient_hospital": rec.get("patient_hospital"),
                            "cross_hospital": bool(rec.get("cross_hospital"))})
                if len(out) >= limit:
                    break
        return out


def record_patient_fingerprint(event_id, patient_id, version, fingerprint):
    """Persist and sign a patient fingerprint with safe, idempotent retries."""

    import re

    if not isinstance(event_id, str) or not re.fullmatch(r"[a-f0-9]{64}", event_id):
        raise ValueError("Invalid event ID")

    if not isinstance(fingerprint, str) or not re.fullmatch(r"[a-f0-9]{64}", fingerprint):
        raise ValueError("Invalid patient fingerprint")

    patient_id = int(patient_id)
    version = int(version)

    if patient_id <= 0 or version <= 0:
        raise ValueError("Patient ID and version must be positive")

    with _lock:
        ledger = get_ledger()

        for block in ledger.chain:
            record = block.patient_record

            if isinstance(record, str):
                try:
                    record = json.loads(record)
                except Exception:
                    continue

            if not isinstance(record, dict):
                continue

            if record.get("event_id") != event_id:
                continue

            expected = {
                "type": "PATIENT_RECORD_FINGERPRINT",
                "event_id": event_id,
                "patient_id": patient_id,
                "version": version,
                "fingerprint": fingerprint,
            }

            if record != expected:
                raise ValueError("Event ID already exists with different data")

            # Retry signing if a previous attempt stored the block
            # but failed before storing its signature.
            ledger_proof.sign_block(_ledger_path(), block)

            report = ledger_proof.signature_report(_ledger_path(), [block])

            if report["signed"] != 1 or report["bad"] != 0:
                raise RuntimeError("Existing fingerprint block signature is invalid")

            return block.hash

        event = {
            "type": "PATIENT_RECORD_FINGERPRINT",
            "event_id": event_id,
            "patient_id": patient_id,
            "version": version,
            "fingerprint": fingerprint,
        }

        block = ledger.add_patient_record(event)

        # Signing failure raises an exception. The durable SQL outbox
        # will retry and find this already-persisted block.
        ledger_proof.sign_block(_ledger_path(), block)

        report = ledger_proof.signature_report(_ledger_path(), [block])

        if report["signed"] != 1 or report["bad"] != 0:
            raise RuntimeError("Fingerprint block signature verification failed")

        # Fabric is an optional mirror, not the source of local truth.
        try:
            fabric_mirror.submit(event)
        except Exception:
            log.exception("Optional Fabric mirror submission failed")

        return block.hash

def latest_patient_fingerprint(patient_id):
    """
    Retrieve and verify the latest patient fingerprint event.

    Returns None if no fingerprint event exists.
    Raises RuntimeError if blockchain integrity or signature verification fails.
    """

    patient_id = int(patient_id)

    if patient_id <= 0:
        raise ValueError("Patient ID must be positive")

    with _lock:
        ledger = get_ledger()

        # 1. Verify the complete blockchain.
        chain_valid, message = ledger.is_chain_valid()

        if not chain_valid:
            raise RuntimeError(
                f"Blockchain integrity verification failed: {message}"
            )

        # 2. Find all fingerprint events for this patient.
        matches = []

        for block in ledger.chain:
            record = block.patient_record

            if isinstance(record, str):
                try:
                    record = json.loads(record)
                except Exception:
                    continue

            if not isinstance(record, dict):
                continue

            if record.get("type") != "PATIENT_RECORD_FINGERPRINT":
                continue

            if record.get("patient_id") != patient_id:
                continue

            matches.append((block, record))

        if not matches:
            return None

        # 3. Select the highest version, then latest block.
        block, record = max(
            matches,
            key=lambda item: (
                int(item[1].get("version", 0)),
                item[0].index
            )
        )

        # 4. Validate the fingerprint event structure.
        event_id = record.get("event_id")
        fingerprint = record.get("fingerprint")
        version = record.get("version")

        if (
            not isinstance(event_id, str)
            or len(event_id) != 64
            or not isinstance(fingerprint, str)
            or len(fingerprint) != 64
            or not isinstance(version, int)
            or version <= 0
        ):
            raise RuntimeError(
                "Patient fingerprint event has invalid data"
            )

        # 5. Verify the digital signature of this specific block.
        report = ledger_proof.signature_report(
            _ledger_path(),
            [block]
        )

        if report["signed"] != 1 or report["bad"] != 0:
            raise RuntimeError(
                "Patient fingerprint block signature is invalid"
            )

        return {
            "patient_id": patient_id,
            "event_id": event_id,
            "version": version,
            "fingerprint": fingerprint,
            "block_hash": block.hash,
            "block_index": block.index,
            "signature_valid": True,
            "chain_valid": True
        }


# Additive live-ledger lookup helpers merged from the demo package.
def _rec(b):
    rec = b.patient_record
    if isinstance(rec, str):
        try:
            rec = json.loads(rec)
        except Exception:
            rec = {}
    return rec or {}


def find_event(event_type, key, value):
    """Newest-first search for one event by type and one field. Returns (index, hash, record) or None."""
    with _lock:
        for b in reversed(get_ledger().chain):
            r = _rec(b)
            if r.get("type") == event_type and r.get(key) == value:
                return b.index, b.hash, r
    return None


_SAFE_FIELDS = ("role", "status", "action", "scope", "data_hash", "hospital", "cross_hospital", "ref_event", "ref_block")


def block_detail(index):
    """Public detail of one block: no ids, no personal data. Includes the nonce so the hash can be recomputed by hand."""
    with _lock:
        led = get_ledger()
        if index < 0 or index >= len(led.chain):
            return None
        b = led.chain[index]
        r = _rec(b)
        sig = {}
        try:
            ledger_proof.ensure_tables(_ledger_path())
            pub = ledger_proof.public_info(_ledger_path())["public_key"]
            with sqlite3.connect(_ledger_path()) as c:
                row = c.execute("SELECT key_id, signature FROM block_signatures WHERE block_index=?", (b.index,)).fetchone()
            if row:
                msg = ledger_proof._block_msg(b.index, b.hash)
                sig = {"algorithm": "Ed25519", "key_id": row[0], "signature": row[1], "message": msg.decode() if isinstance(msg, bytes) else msg,
                       "public_key": pub, "valid": bool(ledger_proof._verify(pub, row[1], msg if isinstance(msg, bytes) else msg.encode()))}
        except Exception:
            sig = {}
        return {"index": b.index, "timestamp": b.timestamp, "event": r.get("type", "GENESIS" if b.index == 0 else "UNKNOWN"),
                "nonce": b.nonce, "hash": b.hash, "previous_hash": b.previous_hash,
                "fields": {k: r[k] for k in _SAFE_FIELDS if k in r}, "field_names": sorted(k for k in r if k != "type"),
                "has_patient_id": "patient_id" in r, "signature": sig}


SECURITY_EVENTS = ("ACCESS_DENIED", "EMERGENCY_ACCESS", "EMERGENCY_ACCESS_GRANTED", "DOCUMENT_INTEGRITY_FAILED", "DATA_INTEGRITY_FAILED",
                   "REFRESH_TOKEN_REUSE_DETECTED", "PEER_CHECK")


def stats():
    """Public counters for the live monitor: totals per event type, security signals, timing."""
    with _lock:
        led = get_ledger()
        counts, now = {}, time.time()
        last_min = 0
        for b in led.chain:
            t = _rec(b).get("type", "GENESIS")
            counts[t] = counts.get(t, 0) + 1
            if now - b.timestamp < 60:
                last_min += 1
        ch = led.chain
        return {"blocks": len(ch), "first_timestamp": ch[0].timestamp if ch else None, "last_timestamp": ch[-1].timestamp if ch else None,
                "blocks_last_minute": last_min, "by_event": dict(sorted(counts.items(), key=lambda x: -x[1])),
                "security_signals": {k: counts.get(k, 0) for k in SECURITY_EVENTS if counts.get(k)}, "difficulty": led.difficulty}
