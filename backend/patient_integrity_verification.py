import hmac
import logging

from sqlalchemy.orm import Session

from models import PatientIntegrityOutbox
from patient_integrity import calculate_patient_fingerprint
import ledger_bridge

log = logging.getLogger("patient_integrity_verification")


def verify_patient_integrity(db: Session, patient):
    """
    Verify the current SQL patient record against its latest
    signed blockchain fingerprint.
    """

    try:
        # 1. Retrieve the latest fingerprint from blockchain.
        anchored = ledger_bridge.latest_patient_fingerprint(
            patient.patient_id
        )

        if anchored is None:
            return {
                "status": "UNVERIFIED",
                "message": "No blockchain fingerprint exists."
            }

        # 2. Find the corresponding SQL outbox event.
        outbox = (
            db.query(PatientIntegrityOutbox)
            .filter(
                PatientIntegrityOutbox.event_id == anchored["event_id"],
                PatientIntegrityOutbox.patient_id == patient.patient_id,
                PatientIntegrityOutbox.version == anchored["version"],
                PatientIntegrityOutbox.status == "ANCHORED"
            )
            .first()
        )

        if outbox is None:
            return {
                "status": "UNVERIFIED",
                "message": "Blockchain event has no matching anchored SQL outbox record."
            }

        # 3. Confirm SQL outbox references the same blockchain block.
        if not hmac.compare_digest(
            outbox.block_hash or "",
            anchored["block_hash"]
        ):
            return {
                "status": "UNVERIFIED",
                "message": "SQL outbox and blockchain block references disagree."
            }

        # 4. Confirm fingerprint agrees with SQL outbox.
        if not hmac.compare_digest(
            outbox.fingerprint,
            anchored["fingerprint"]
        ):
            return {
                "status": "UNVERIFIED",
                "message": "SQL outbox fingerprint and blockchain fingerprint disagree."
            }

        # 5. Calculate fingerprint from the current SQL patient record.
        current_fingerprint = calculate_patient_fingerprint(patient)

        # 6. Compare current record with blockchain fingerprint.
        if not hmac.compare_digest(
            current_fingerprint,
            anchored["fingerprint"]
        ):
            return {
                "status": "TAMPERED",
                "message": "Patient record does not match its blockchain fingerprint."
            }

        return {
            "status": "VALID",
            "message": "Patient record integrity verified successfully.",
            "version": anchored["version"],
            "block_index": anchored["block_index"],
            "signature_valid": anchored["signature_valid"],
            "chain_valid": anchored["chain_valid"]
        }

    except Exception:
        log.exception(
            "Patient integrity verification failed for patient ID %s",
            patient.patient_id
        )

        return {
            "status": "UNVERIFIED",
            "message": "Integrity verification could not be completed."
        }
