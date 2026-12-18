from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from database import get_db
from models import (
    EmergencyAccessEvent,
    EmergencyAccessLog,
    EmergencySecurityEvent,
    HealthProfile,
    Patient,
    User,
)
from routers.authentication import get_current_user
import ledger_bridge
from patient_integrity_verification import verify_patient_integrity

router = APIRouter()


class EmergencyAccessRequest(BaseModel):
    patient_id: int = Field(gt=0)
    reason: str = Field(min_length=10, max_length=500)


def emergency_permission_enabled(db: Session, user_id: int) -> bool:
    result = db.execute(
        text(
            """
            SELECT enabled
            FROM emergency_clinicians
            WHERE user_id = :user_id
            """
        ),
        {"user_id": user_id},
    ).scalar()

    return result == 1


@router.post("/emergency-access")
def request_emergency_access(
    request: EmergencyAccessRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Only authenticated doctors may request emergency access.
    if current_user.role != "doctor":
        raise HTTPException(
            status_code=403,
            detail="Only authenticated doctors can request emergency access.",
        )

    reason = request.reason.strip()

    if len(reason) < 10:
        raise HTTPException(
            status_code=422,
            detail="Provide a meaningful emergency reason of at least 10 characters.",
        )

    patient = (
        db.query(Patient)
        .filter(Patient.patient_id == request.patient_id)
        .first()
    )

    if patient is None:
        raise HTTPException(
            status_code=404,
            detail="Patient record not found.",
        )

    now = datetime.utcnow()
    authorized = emergency_permission_enabled(db, current_user.id)

    # Record the decision, including denied attempts.
    access_log = EmergencyAccessLog(
        patient_id=patient.patient_id,
        doctor_id=current_user.id,
        reason=reason,
        status="APPROVED" if authorized else "DENIED",
        created_at=now,
        expires_at=now + timedelta(minutes=5) if authorized else None,
    )

    try:
        db.add(access_log)
        db.flush()

        db.add(
            EmergencyAccessEvent(
                request_id=access_log.id,
                event_type="ACCESS_REQUESTED",
                details=f"Doctor {current_user.id} requested emergency access.",
            )
        )

        db.add(
            EmergencyAccessEvent(
                request_id=access_log.id,
                event_type="ACCESS_APPROVED" if authorized else "ACCESS_DENIED",
                details=(
                    "Emergency access approved for five minutes."
                    if authorized
                    else "Doctor is not enabled for emergency access."
                ),
            )
        )

        db.commit()
        db.refresh(access_log)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to record the emergency access decision and audit events.",
        )

    ledger_bridge.record_event(
        "EMERGENCY_APPROVED" if authorized else "EMERGENCY_DENIED",
        patient_id=patient.patient_id,
        doctor_id=current_user.id,
        request_id=access_log.id,
    )

    if not authorized:
        raise HTTPException(
            status_code=403,
            detail={
                "message": "Emergency access permission is not enabled for this doctor.",
                "request_id": access_log.id,
            },
        )

    return {
        "status": "approved",
        "message": (
            "Emergency access granted under the demo policy. "
            "The patient does not need to log in or approve the request. "
            "Access expires in five minutes."
        ),
        "request_id": access_log.id,
        "patient_id": patient.patient_id,
        "doctor_id": current_user.id,
        "expires_at_utc": access_log.expires_at.isoformat() + "Z",
    }


@router.get("/emergency-access/{request_id}/patient-record")
def access_emergency_patient_record(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "doctor":
        raise HTTPException(
            status_code=403,
            detail="Only doctors can access emergency patient records.",
        )

    if not emergency_permission_enabled(db, current_user.id):
        raise HTTPException(
            status_code=403,
            detail="Emergency access permission is not enabled.",
        )

    access_log = (
        db.query(EmergencyAccessLog)
        .filter(
            EmergencyAccessLog.id == request_id,
            EmergencyAccessLog.doctor_id == current_user.id,
        )
        .first()
    )

    if access_log is None:
        try:
            db.add(
                EmergencySecurityEvent(
                    doctor_id=current_user.id,
                    requested_id=request_id,
                    event_type="ACCESS_DENIED",
                    details=(
                        "Emergency record retrieval denied: "
                        "request not found for the authenticated doctor."
                    ),
                )
            )
            db.commit()
        except Exception:
            db.rollback()
            raise HTTPException(
                status_code=500,
                detail="Unable to record the security audit event.",
            )

        raise HTTPException(
            status_code=404,
            detail="Emergency access request not found for this doctor.",
        )

    if access_log.status != "APPROVED":
        raise HTTPException(
            status_code=403,
            detail="This emergency request was not approved.",
        )

    if access_log.expires_at is None or access_log.expires_at <= datetime.utcnow():
        try:
            db.add(
                EmergencyAccessEvent(
                    request_id=access_log.id,
                    event_type="ACCESS_EXPIRED",
                    details="Record retrieval attempted after emergency access expired.",
                )
            )
            db.commit()
        except Exception:
            db.rollback()
            raise HTTPException(
                status_code=500,
                detail="Unable to record the expired-access audit event.",
            )

        raise HTTPException(
            status_code=403,
            detail="Emergency access has expired. Submit a new authorized request if needed.",
        )

    patient = (
        db.query(Patient)
        .filter(Patient.patient_id == access_log.patient_id)
        .first()
    )

    if patient is None:
        raise HTTPException(
            status_code=404,
            detail="Patient record not found.",
        )

    # Emergency permission does not bypass patient-record integrity.
    verification = verify_patient_integrity(db, patient)

    if verification["status"] != "VALID":
        try:
            db.add(
                EmergencyAccessEvent(
                    request_id=access_log.id,
                    event_type="INTEGRITY_BLOCKED",
                    details=(
                        "Emergency patient record retrieval blocked. "
                        f"Integrity status: {verification['status']}."
                    ),
                )
            )
            db.commit()
        except Exception:
            db.rollback()
            raise HTTPException(
                status_code=500,
                detail="Unable to record the integrity security event.",
            )

        ledger_bridge.record_event(
            "EMERGENCY_INTEGRITY_BLOCKED",
            patient_id=patient.patient_id,
            doctor_id=current_user.id,
            request_id=access_log.id,
            integrity_status=verification["status"],
        )

        raise HTTPException(
            status_code=409,
            detail={
                "message": (
                    "Emergency record access blocked because "
                    "integrity verification failed."
                ),
                "integrity_status": verification["status"],
            },
        )

    response_data = {
        "status": "emergency_access_active",
        "request_id": access_log.id,
        "expires_at_utc": access_log.expires_at.isoformat() + "Z",
        "integrity_status": verification["status"],
        "integrity_message": verification.get("message"),
        "integrity_version": verification.get("version"),
        "integrity_block_index": verification.get("block_index"),
        "patient": {
            "patient_id": patient.patient_id,
            "name": patient.name,
            "age": patient.age,
            "gender": patient.gender,
        },
        "emergency_health_profile": None,
        "profile_source": "PATIENT_REPORTED",
        "profile_notice": (
            "This information was entered by the patient and has not "
            "been clinically verified. Confirm critical details before "
            "making treatment decisions."
        ),
        "notice": (
            "Emergency access is temporary. The health profile is "
            "self-reported and must not be treated as verified clinical data."
        ),
    }


    profile = (
        db.query(HealthProfile)
        .filter(HealthProfile.patient_id == patient.patient_id)
        .first()
    )

    if profile is not None:
        response_data["emergency_health_profile"] = {
            "blood_group": profile.blood_group,
            "allergies": profile.allergies,
            "conditions": profile.conditions,
            "medications": profile.medications,
            "updated_at": (
                profile.updated_at.isoformat()
                if profile.updated_at else None
            ),
        }

    try:
        db.add(
            EmergencyAccessEvent(
                request_id=access_log.id,
                event_type="PATIENT_RECORD_ACCESSED",
                details="Doctor retrieved the limited emergency patient record.",
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to record the patient-record access audit event.",
        )

    return response_data
