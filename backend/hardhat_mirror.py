"""Optional: copy every ledger event onto the replicated Hardhat nodes (several nodes + sequencer gateway).

ON by default (turn off with HARDHAT_MIRROR=0). Start hardhat-ledger/multinode (cluster.js + gateway.js), or use docker compose.
If the gateway is not running the events are counted as failed in the dashboard and the app carries on.
Settings: HARDHAT_GATEWAY (default http://127.0.0.1:8600), HARDHAT_GATEWAY_KEY (optional shared secret).
Only the event type, the patient id (hashed by the gateway) and a hash of the non-identifying fields are sent.
Events are sent by a background thread, so a stopped gateway never slows or breaks an API call.
"""
import hashlib
import json
import logging
import os
import queue
import threading

import requests

log = logging.getLogger("hardhat_mirror")
_q = queue.Queue()
_worker = None
_stats = {"sent": 0, "failed": 0, "last_block": None}
_lock = threading.Lock()


def enabled() -> bool:
    return os.environ.get("HARDHAT_MIRROR", "1") != "0"


def gateway() -> str:
    return os.environ.get("HARDHAT_GATEWAY", "http://127.0.0.1:8600").rstrip("/")


def _headers():
    k = os.environ.get("HARDHAT_GATEWAY_KEY")
    return {"X-Gateway-Key": k} if k else {}


def stats() -> dict:
    return {"enabled": enabled(), **_stats, "queued": _q.qsize()}


def call(path, body=None, timeout=30):
    r = requests.request("POST" if body is not None else "GET", gateway() + path, json=body, headers=_headers(), timeout=timeout)
    data = r.json()
    if r.status_code >= 400:
        raise RuntimeError(data.get("error", f"gateway HTTP {r.status_code}"))
    return data


def to_payload(event: dict) -> dict:
    """Send identifiers and hashes only; consent uses its shared SHA-256 commitment."""
    pid = event.get("patient_id", event.get("patient"))

    if event.get("type") in ("CONSENT_GRANTED", "CONSENT_REVOKED"):
        commitment = event.get("consent_commitment")
        if (
            event.get("commitment_version") != 1
            or isinstance(event.get("commitment_version"), bool)
            or not isinstance(commitment, str)
            or len(commitment) != 64
            or any(c not in "0123456789abcdef" for c in commitment)
        ):
            raise ValueError("Invalid consent commitment")
        h = "0x" + commitment
    else:
        rest = {
            k: v for k, v in event.items()
            if k not in ("type", "patient_id", "patient")
        }
        h = "0x" + hashlib.sha256(
            json.dumps(rest, sort_keys=True, default=str).encode()
        ).hexdigest()

    return {
        "event_type": str(event.get("type", "UNKNOWN"))[:64],
        "patient_id": pid,
        "data_hash": h,
    }


def _run():
    while True:
        ev = _q.get()
        ok = False
        for _ in range(3):
            try:
                r = call("/event", to_payload(ev))
                ok = bool(r.get("agreed"))
                _stats["last_block"] = r.get("block")
                if ok:
                    break
            except Exception as exc:
                log.warning("hardhat gateway error: %s", exc)
        with _lock:
            _stats["sent" if ok else "failed"] += 1
        _q.task_done()


def submit(event: dict) -> None:
    global _worker
    if not enabled():
        return False
    with _lock:
        if _worker is None:
            _worker = threading.Thread(target=_run, daemon=True, name="hardhat-mirror")
            _worker.start()
    _q.put(dict(event))
    return True


def _wait_queue_idle(timeout=60):
    done = threading.Event()
    threading.Thread(target=lambda: (_q.join(), done.set()), daemon=True).start()
    return done.wait(timeout)


def wait_idle(timeout=120):
    try:
        import durable_outbox
        if not durable_outbox.wait_target_idle("hardhat", timeout): return False
    except Exception:
        pass
    return _wait_queue_idle(timeout)
