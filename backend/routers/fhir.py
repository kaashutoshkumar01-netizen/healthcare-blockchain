"""FHIR R4 collection Bundle exports with patient ownership and consent checks."""
from datetime import datetime, timezone
import base64

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import (
    User, Patient, HealthProfile, LabResult, Prescription,
    InsuranceClaim, PatientDocument,
)
from routers.authentication import get_current_user
from access import has_consent, require_consent, my_patient, ROLE_PURPOSES
from patient_integrity_verification import verify_patient_integrity
import ledger_bridge

router = APIRouter(tags=["FHIR"])

FHIR_BASE = "https://healthcare-blockchain.local/fhir"


def _instant(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def _bundle(resources):
    return {
        "resourceType": "Bundle",
        "type": "collection",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total": len(resources),
        "entry": [{"resource": item} for item in resources],
    }


def _patient_resource(patient):
    gender = (patient.gender or "").strip().lower()
    if gender not in {"male", "female", "other"}:
        gender = "unknown"

    resource = {
        "resourceType": "Patient",
        "id": str(patient.patient_id),
        "identifier": [{
            "system": f"{FHIR_BASE}/patient-id",
            "value": str(patient.patient_id),
        }],
        "name": [{"text": patient.name or "Unknown"}],
        "gender": gender,
    }

    if patient.phone:
        resource["telecom"] = [{
            "system": "phone",
            "value": patient.phone,
        }]

    return resource


def _profile_resources(profile):
    """Patient-owned self-reported data; not independently clinically verified."""
    if not profile:
        return []

    fields = (
        ("blood_group", profile.blood_group),
        ("allergies", profile.allergies),
        ("conditions", profile.conditions),
        ("medications", profile.medications),
    )

    resources = []
    for field, value in fields:
        if value:
            resources.append({
                "resourceType": "Observation",
                "id": f"self-reported-{field}",
                "status": "preliminary",
                "code": {"text": f"Self-reported {field.replace('_', ' ')}"},
                "subject": {"reference": f"Patient/{profile.patient_id}"},
                "valueString": value,
                "note": [{
                    "text": "Patient-reported information; not clinically verified."
                }],
                "effectiveDateTime": _instant(profile.updated_at),
            })

    if profile.emergency_name or profile.emergency_phone:
        contact = {
            "resourceType": "RelatedPerson",
            "id": f"emergency-contact-{profile.patient_id}",
            "patient": {"reference": f"Patient/{profile.patient_id}"},
            "relationship": [{"text": "Emergency contact"}],
        }
        if profile.emergency_name:
            contact["name"] = [{"text": profile.emergency_name}]
        if profile.emergency_phone:
            contact["telecom"] = [{
                "system": "phone",
                "value": profile.emergency_phone,
            }]
        resources.append(contact)

    return resources


def _lab_resource(row):
    return {
        "resourceType": "Observation",
        "id": f"lab-{row.id}",
        "status": "final",
        "code": {"text": row.test_name},
        "subject": {"reference": f"Patient/{row.patient_id}"},
        "valueString": row.result,
        **({"issued": _instant(row.created_at)} if row.created_at else {}),
    }


def _prescription_resource(row):
    status_map = {
        "PRESCRIBED": "active",
        "DISPENSED": "completed",
    }
    return {
        "resourceType": "MedicationRequest",
        "id": str(row.id),
        "status": status_map.get((row.status or "").upper(), "unknown"),
        "intent": "order",
        "medicationCodeableConcept": {"text": row.medication},
        "subject": {"reference": f"Patient/{row.patient_id}"},
        "dosageInstruction": [{"text": row.dosage}],
        **({"authoredOn": _instant(row.created_at)} if row.created_at else {}),
    }


def _claim_resource(row):
    resource = {
        "resourceType": "Claim",
        "id": str(row.id),
        "status": "active",
        "type": {"text": "Insurance claim"},
        "use": "claim",
        "patient": {"reference": f"Patient/{row.patient_id}"},
        "item": [{
            "sequence": 1,
            "productOrService": {"text": row.description},
        }],
        "supportingInfo": [{
            "sequence": 1,
            "category": {"text": "Recorded amount"},
            "valueString": (
                f"{row.amount}; currency not specified in source record"
            ),
        }],
    }

    if row.created_at:
        resource["created"] = _instant(row.created_at)

    return resource


def _document_resource(row):
    # Deliberately metadata only: never include attachment.data or decrypted bytes.
    return {
        "resourceType": "DocumentReference",
        "id": str(row.id),
        "status": "current",
        "subject": {"reference": f"Patient/{row.patient_id}"},
        "date": _instant(row.created_at),
        "content": [{
            "attachment": {
                "contentType": row.content_type,
                "title": row.filename,
                "size": row.size,
                "hash": base64.b64encode(bytes.fromhex(row.sha256)).decode("ascii"),
            }
        }],
    }


def _load_profile(db, patient_id):
    return db.query(HealthProfile).filter(
        HealthProfile.patient_id == patient_id
    ).first()


@router.get("/fhir/me/Bundle")
def export_my_bundle(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    patient = my_patient(db, current_user)

    resources = [_patient_resource(patient)]
    resources.extend(_profile_resources(_load_profile(db, patient.patient_id)))

    ledger_bridge.record_event(
        "FHIR_EXPORT",
        patient_id=patient.patient_id,
        actor_id=current_user.id,
        role="patient",
        categories=["demographics", "self_reported_profile"],
        resource_count=len(resources),
    )

    return _bundle(resources)


@router.get("/fhir/Patient/{patient_id}/Bundle")
def export_patient_bundle(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "doctor":
        raise HTTPException(
            status_code=403,
            detail="Doctor account required",
        )

    # This is mandatory: no demographics consent means no export.
    require_consent(
        db,
        patient_id,
        current_user,
        action="fhir_export",
        scope="demographics",
    )

    patient = db.query(Patient).filter(
        Patient.patient_id == patient_id
    ).first()

    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    integrity = verify_patient_integrity(db, patient)
    if integrity["status"] != "VALID":
        ledger_bridge.record_event(
            "INTEGRITY_BLOCKED",
            patient_id=patient_id,
            doctor_id=current_user.id,
            action="fhir_export",
            reason=integrity["status"],
        )
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Patient record integrity verification failed.",
                "integrity_status": integrity["status"],
            },
        )

    resources = [_patient_resource(patient)]
    categories = ["demographics"]

    scopes = ROLE_PURPOSES["doctor"]

    if has_consent(
        db, patient_id, current_user.id,
        scope="labs", purposes=scopes,
    ):
        rows = db.query(LabResult).filter(
            LabResult.patient_id == patient_id
        ).order_by(LabResult.id).all()
        resources.extend(_lab_resource(row) for row in rows)
        categories.append("labs")

    if has_consent(
        db, patient_id, current_user.id,
        scope="prescriptions", purposes=scopes,
    ):
        rows = db.query(Prescription).filter(
            Prescription.patient_id == patient_id
        ).order_by(Prescription.id).all()
        resources.extend(_prescription_resource(row) for row in rows)
        categories.append("prescriptions")

    if has_consent(
        db, patient_id, current_user.id,
        scope="claims", purposes=scopes,
    ):
        rows = db.query(InsuranceClaim).filter(
            InsuranceClaim.patient_id == patient_id
        ).order_by(InsuranceClaim.id).all()
        resources.extend(_claim_resource(row) for row in rows)
        categories.append("claims")

    if has_consent(
        db, patient_id, current_user.id,
        scope="documents", purposes=scopes,
    ):
        rows = db.query(PatientDocument).filter(
            PatientDocument.patient_id == patient_id
        ).order_by(PatientDocument.id).all()
        resources.extend(_document_resource(row) for row in rows)
        categories.append("documents")

    ledger_bridge.record_event(
        "FHIR_EXPORT",
        patient_id=patient_id,
        doctor_id=current_user.id,
        role=current_user.role,
        categories=categories,
        resource_count=len(resources),
    )

    return _bundle(resources)
