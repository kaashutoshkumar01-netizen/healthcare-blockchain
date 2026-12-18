import logging
import secrets
import threading

from datetime import datetime
from sqlalchemy.orm import Session

from models import PatientIntegrityOutbox
from patient_integrity import calculate_patient_fingerprint
import ledger_bridge


log = logging.getLogger("patient_integrity_service")

_PROCESS_LOCK = threading.Lock()


def enqueue_patient_fingerprint(db: Session, patient):
    """
    Create a durable SQL outbox event for a newly registered patient.

    The caller controls the SQL transaction.
    """

    fingerprint = calculate_patient_fingerprint(patient)

    event = PatientIntegrityOutbox(
        event_id=secrets.token_hex(32),
        patient_id=patient.patient_id,
        version=1,
        fingerprint=fingerprint,
        status="PENDING",
        attempts=0,
    )

    db.add(event)
    db.flush()

    return event


def process_pending_events(db: Session, limit=100, event_id=None):
    """
    Process pending events.

    SQL remains the durable source for retries.
    Blockchain writes are idempotent by event_id.
    """

    if limit < 1:
        raise ValueError("Limit must be positive")

    result = {
        "processed": 0,
        "anchored": 0,
        "failed": 0,
    }

    with _PROCESS_LOCK:

        query = db.query(PatientIntegrityOutbox).filter(
            PatientIntegrityOutbox.status == "PENDING"
        )

        if event_id is not None:
            query = query.filter(
                PatientIntegrityOutbox.event_id == event_id
        )

        event_ids = [
            row.id
            for row in query.order_by(
                PatientIntegrityOutbox.id.asc()
            ).limit(limit).all()
        ]

        for event_id in event_ids:

            row = db.get(PatientIntegrityOutbox, event_id)

            if row is None or row.status != "PENDING":
                continue

            row.attempts += 1

            try:
                db.commit()

                block_hash = ledger_bridge.record_patient_fingerprint(
                    event_id=row.event_id,
                    patient_id=row.patient_id,
                    version=row.version,
                    fingerprint=row.fingerprint,
                )

                if not block_hash:
                    raise RuntimeError("Blockchain did not return a block hash")

                row = db.get(PatientIntegrityOutbox, event_id)

                if row is None:
                    raise RuntimeError("Outbox event disappeared")

                row.block_hash = block_hash
                row.status = "ANCHORED"
                row.anchored_at = datetime.utcnow()
                row.last_error = None

                db.commit()

                result["anchored"] += 1

            except Exception as exc:

                db.rollback()

                row = db.get(PatientIntegrityOutbox, event_id)

                if row is not None:
                    row.status = "PENDING"
                    row.last_error = str(exc)[:500]

                    try:
                        db.commit()
                    except Exception:
                        db.rollback()
                        log.exception(
                            "Could not save outbox failure for event %s",
                            event_id,
                        )

                result["failed"] += 1
                log.exception(
                    "Patient fingerprint anchoring failed for outbox event %s",
                    event_id,
                )

            result["processed"] += 1

    return result
