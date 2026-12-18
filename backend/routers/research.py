from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
from models import ResearchAdmission, ResearchClaim, User
from routers.authentication import get_current_user

router = APIRouter(
    prefix="/research",
    tags=["Research Data"]
)


def require_doctor(
    current_user: User = Depends(get_current_user)
):
    """Allow research data access to authenticated doctors only."""

    if current_user.role != "doctor":
        raise HTTPException(
            status_code=403,
            detail="Access denied: doctor role required"
        )

    return current_user


@router.get("/admissions")
def get_research_admissions(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """Return a paginated list of imported research admissions."""

    query = db.query(ResearchAdmission)

    total = query.count()

    records = (
        query
        .order_by(ResearchAdmission.id)
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )

    return {
        "data_type": "synthetic_research_admissions",
        "page": page,
        "limit": limit,
        "total_records": total,
        "total_pages": (total + limit - 1) // limit,
        "records_returned": len(records),
        "records": [
            {
                "id": record.id,
                "source_row": record.source_row,
                "patient_name": record.patient_name,
                "age": record.age,
                "gender": record.gender,
                "blood_type": record.blood_type,
                "medical_condition": record.medical_condition,
                "admission_date": record.admission_date,
                "doctor": record.doctor,
                "hospital": record.hospital,
                "insurance_provider": record.insurance_provider,
                "billing_amount": record.billing_amount,
                "admission_type": record.admission_type,
                "discharge_date": record.discharge_date,
                "medication": record.medication,
                "test_results": record.test_results
            }
            for record in records
        ]
    }


@router.get("/claims")
def get_research_claims(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """Return a paginated list of imported insurance research claims."""

    query = db.query(ResearchClaim)

    total = query.count()

    records = (
        query
        .order_by(ResearchClaim.id)
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )

    return {
        "data_type": "synthetic_research_claims",
        "page": page,
        "limit": limit,
        "total_records": total,
        "total_pages": (total + limit - 1) // limit,
        "records_returned": len(records),
        "records": [
            {
                "id": record.id,
                "claim_id": record.claim_id,
                "provider_id": record.provider_id,
                "source_patient_id": record.source_patient_id,
                "date_of_service": record.date_of_service,
                "billed_amount": record.billed_amount,
                "procedure_code": record.procedure_code,
                "diagnosis_code": record.diagnosis_code,
                "allowed_amount": record.allowed_amount,
                "paid_amount": record.paid_amount,
                "insurance_type": record.insurance_type,
                "claim_status": record.claim_status,
                "reason_code": record.reason_code,
                "follow_up_required": record.follow_up_required,
                "ar_status": record.ar_status,
                "outcome": record.outcome
            }
            for record in records
        ]
    }


# ---------------- Patient-controlled research participation ----------------

from pydantic import BaseModel
from sqlalchemy import func
from access import my_patient
from models import LabResult, Patient, Prescription, ResearchOptIn
import ledger_bridge

MIN_GROUP = 5


class OptInIn(BaseModel):
    allow: bool


@router.get("/my-optin")
def my_optin(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Allow a patient to check their research participation status."""
    patient = my_patient(db, current_user)

    row = db.query(ResearchOptIn).filter(
        ResearchOptIn.patient_id == patient.patient_id
    ).first()

    return {"allow": row is not None}


@router.put("/my-optin")
def set_my_optin(
    body: OptInIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Allow a patient to opt into or out of research."""
    patient = my_patient(db, current_user)

    row = db.query(ResearchOptIn).filter(
        ResearchOptIn.patient_id == patient.patient_id
    ).first()

    try:
        if body.allow and not row:
            db.add(ResearchOptIn(patient_id=patient.patient_id))
        elif not body.allow and row:
            db.delete(row)

        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not save research participation choice"
        )

    ledger_bridge.record_event(
        "RESEARCH_OPTIN" if body.allow else "RESEARCH_OPTOUT",
        patient_id=patient.patient_id
    )

    return {"allow": body.allow}


@router.get("/optin-patients")
def optin_patients(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_doctor)
):
    """
    Return aggregate statistics for opted-in patients.
    Individual patient records and identifiers are never returned.
    Small demographic groups are suppressed.
    """

    opted_ids = [
        row.patient_id
        for row in db.query(ResearchOptIn.patient_id).all()
    ]

    total = len(opted_ids)

    if total < MIN_GROUP:
        return {
            "total_participants": None,
            "age_distribution": [],
            "gender_distribution": [],
            "total_lab_results": None,
            "total_prescriptions": None,
            "note": "Fewer than five patients have opted in. Statistics are suppressed."
        }

    patients = db.query(Patient).filter(
        Patient.patient_id.in_(opted_ids)
    ).all()

    age_counts = {}
    gender_counts = {}

    for patient in patients:
        if patient.age is not None:
            lower = (patient.age // 10) * 10
            age_band = f"{lower}-{lower + 9}"
            age_counts[age_band] = age_counts.get(age_band, 0) + 1

        gender = (patient.gender or "Unknown").strip().title()
        gender_counts[gender] = gender_counts.get(gender, 0) + 1

    age_distribution = [
        {"age_band": band, "participants": count}
        for band, count in sorted(age_counts.items())
        if count >= MIN_GROUP
    ]

    gender_distribution = [
        {"gender": gender, "participants": count}
        for gender, count in sorted(gender_counts.items())
        if count >= MIN_GROUP
    ]

    lab_total = db.query(func.count(LabResult.id)).filter(
        LabResult.patient_id.in_(opted_ids)
    ).scalar()

    prescription_total = db.query(func.count(Prescription.id)).filter(
        Prescription.patient_id.in_(opted_ids)
    ).scalar()

    return {
        "total_participants": total,
        "age_distribution": age_distribution,
        "gender_distribution": gender_distribution,
        "total_lab_results": lab_total,
        "total_prescriptions": prescription_total,
        "note": "Aggregate statistics only. Demographic groups smaller than five are suppressed."
    }
