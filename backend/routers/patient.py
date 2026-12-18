from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import Patient, User
from schemas import PatientCreate
from routers.authentication import get_current_user
from patient_integrity_service import (
    enqueue_patient_fingerprint,
    process_pending_events,
)
from patient_integrity_verification import verify_patient_integrity

router = APIRouter()


@router.post("/patients")
def create_patient(
    patient: PatientCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Create a patient record for the authenticated patient account.
    """

    if current_user.role != "patient":
        raise HTTPException(
            status_code=403,
            detail="Only patient accounts can create patient records"
        )

    existing_patient = (
        db.query(Patient)
        .filter(Patient.user_id == current_user.id)
        .first()
    )

    if existing_patient:
        raise HTTPException(
            status_code=409,
            detail="A patient record is already linked to this account"
        )

    new_patient = Patient(
        user_id=current_user.id,
        name=patient.name,
        age=patient.age,
        gender=patient.gender,
        phone=patient.phone
    )

    try:
        db.add(new_patient)
        db.flush()

        # Create a fingerprint and durable outbox event.
        outbox_event = enqueue_patient_fingerprint(
            db,
            new_patient
        )

        # Save patient and outbox event in the same SQL transaction.
        db.commit()
        db.refresh(new_patient)

    except Exception:
        import logging
        logging.getLogger(__name__).exception(
            "PATIENT SQL/FINGERPRINT CREATION FAILED"
        )
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not create patient record"
        )

    # Process this patient's blockchain event.
    try:
        process_pending_events(
            db,
            event_id=outbox_event.event_id
        )
        db.refresh(outbox_event)

    except Exception:
        # SQL registration is already committed.
        # The outbox event remains available for retry.
        import logging
        logging.getLogger(__name__).exception(
            "Unexpected patient fingerprint processing error"
        )

    integrity_status = outbox_event.status
    return {
        "patient_id": new_patient.patient_id,
        "name": new_patient.name,
        "age": new_patient.age,
        "gender": new_patient.gender,
        "integrity_status": integrity_status,
        "message": "Patient record created successfully"
    }


@router.get("/patients")
def get_my_patient_record(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Return only the patient record linked to the authenticated account.
    """

    if current_user.role != "patient":
        raise HTTPException(
            status_code=403,
            detail="Only patient accounts can access this endpoint"
        )

    patient = (
        db.query(Patient)
        .filter(Patient.user_id == current_user.id)
        .first()
    )

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="No patient record is linked to this account"
        )

    # Verify the SQL patient record against its blockchain fingerprint.
    verification = verify_patient_integrity(db, patient)

    return {
        "patient_id": patient.patient_id,
        "name": patient.name,
        "age": patient.age,
        "gender": patient.gender,
        "phone": patient.phone,
        "integrity_status": verification["status"],
        "integrity_message": verification["message"]
    }

@router.get("/patients/verify")
def verify_my_patient_record(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Verify the authenticated patient's record against the blockchain.
    """

    # Only authenticated patients can verify their own records.
    if current_user.role != "patient":
        raise HTTPException(
            status_code=403,
            detail="Only patient accounts can verify their records"
        )

    # Find the patient linked to this account.
    patient = (
        db.query(Patient)
        .filter(Patient.user_id == current_user.id)
        .first()
    )

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="No patient record is linked to this account"
        )

    # Perform blockchain integrity verification.
    verification = verify_patient_integrity(db, patient)

    return {
        "patient_id": patient.patient_id,
        "integrity_status": verification["status"],
        "message": verification["message"],
        "version": verification.get("version"),
        "block_index": verification.get("block_index")
    }
