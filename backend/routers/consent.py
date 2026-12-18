from datetime import datetime, timedelta
import hashlib
import json
import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import Consent, ConsentExpiry, ConsentScope, Patient, User
from schemas import ConsentCreate
from access import SCOPES, PURPOSES, ROLE_PURPOSES
from routers.authentication import get_current_user
import ledger_bridge

router = APIRouter()

STAFF_ROLES = ("doctor", "lab", "pharmacy", "insurance")


def update_consent(
    consent: ConsentCreate,
    status: str,
    db: Session,
    current_user: User,
):
    # Only authenticated patients may manage their consent.
    if current_user.role != "patient":
        raise HTTPException(
            status_code=403,
            detail="Only patients can manage consent",
        )

    # Verify that the patient owns this record.
    patient = db.query(Patient).filter(
        Patient.patient_id == consent.patient_id,
        Patient.user_id == current_user.id,
    ).first()

    if not patient:
        raise HTTPException(
            status_code=403,
            detail="You cannot manage consent for this patient record",
        )

    # The target must be an existing staff account (doctor, lab, pharmacy or insurance).
    # The field is still called doctor_id for backward compatibility.
    doctor = db.query(User).filter(
        User.id == consent.doctor_id,
        User.role.in_(STAFF_ROLES),
    ).first()

    if not doctor:
        raise HTTPException(
            status_code=404,
            detail="Staff account not found",
        )

    # Validate and store the patient's explicit choices for new grants.
    selected_scopes = None
    if status == "GRANTED":
        selected_scopes = set(consent.scopes) if consent.scopes is not None else set(SCOPES)

        if not selected_scopes or not selected_scopes.issubset(SCOPES):
            raise HTTPException(
                status_code=422,
                detail="Invalid consent scopes",
            )

        if consent.purpose is not None:
            if consent.purpose not in PURPOSES:
                raise HTTPException(
                    status_code=422,
                    detail="Invalid consent purpose",
                )
            if consent.purpose not in ROLE_PURPOSES.get(doctor.role, set()):
                raise HTTPException(
                    status_code=422,
                    detail="Purpose is not compatible with the staff role",
                )

    # A revocation commitment must include the original grant details.
    referenced_consent_id = None
    committed_scopes = sorted(selected_scopes) if selected_scopes is not None else []
    committed_purpose = consent.purpose if status == "GRANTED" else None
    committed_expiry = None

    if status == "REVOKED":
        previous_grant = (
            db.query(Consent)
            .filter(
                Consent.patient_id == patient.patient_id,
                Consent.doctor_id == doctor.id,
                Consent.status == "GRANTED",
            )
            .order_by(Consent.id.desc())
            .first()
        )

        if previous_grant:
            referenced_consent_id = previous_grant.id

            previous_scope = db.query(ConsentScope).filter(
                ConsentScope.consent_id == previous_grant.id
            ).first()

            if previous_scope:
                committed_scopes = sorted(
                    v.strip() for v in previous_scope.scopes.split(",")
                    if v.strip()
                )
                committed_purpose = previous_scope.purpose
            else:
                committed_scopes = sorted(SCOPES)

            previous_expiry = db.query(ConsentExpiry).filter(
                ConsentExpiry.consent_id == previous_grant.id
            ).first()

            if previous_expiry:
                committed_expiry = previous_expiry.expires_at.isoformat() + "Z"

    # Record each change as a new event rather than overwriting history.
    record = Consent(
        patient_id=patient.patient_id,
        doctor_id=doctor.id,
        status=status,
        created_at=datetime.utcnow(),
    )

    expires_at = None
    if status == "GRANTED" and consent.valid_hours:
        expires_at = record.created_at + timedelta(hours=consent.valid_hours)

    try:
        db.add(record)
        db.flush()
        if expires_at:
            db.add(ConsentExpiry(consent_id=record.id, expires_at=expires_at))

        if status == "GRANTED":
            db.add(ConsentScope(
                consent_id=record.id,
                scopes=",".join(sorted(selected_scopes)),
                purpose=consent.purpose,
            ))

        db.commit()
        db.refresh(record)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not save consent change",
        )

    # Canonical commitment: same input produces the same SHA-256 hash.
    nonce = secrets.token_hex(16)

    commitment_data = {
        "version": 1,
        "event_type": "CONSENT_" + status,
        "patient_id": record.patient_id,
        "doctor_id": record.doctor_id,
        "consent_id": record.id,
        "referenced_consent_id": referenced_consent_id,
        "scopes": committed_scopes,
        "purpose": committed_purpose,
        "expires_at": (
            expires_at.isoformat() + "Z"
            if expires_at else committed_expiry
        ),
        "nonce": nonce,
    }

    canonical_data = json.dumps(
        commitment_data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")

    consent_commitment = hashlib.sha256(canonical_data).hexdigest()

    block_hash = ledger_bridge.record_event(
        "CONSENT_" + status,
        patient_id=record.patient_id,
        doctor_id=record.doctor_id,
        consent_id=record.id,
        referenced_consent_id=referenced_consent_id,
        commitment_version=1,
        consent_commitment=consent_commitment,
        nonce=nonce,
        scopes=committed_scopes,
        purpose=committed_purpose,
        expires_at=(
            expires_at.isoformat() + "Z"
            if expires_at else committed_expiry
        ),
    )

    return {
        "ledger_block": block_hash[:12] if block_hash else None,
        "message": f"Consent {status.lower()} successfully",
        "patient_id": record.patient_id,
        "doctor_id": record.doctor_id,
        "status": record.status,
        "consent_id": record.id,
        "expires_at": expires_at.isoformat() + "Z" if expires_at else None,
        "scopes": sorted(selected_scopes) if selected_scopes is not None else None,
        "purpose": consent.purpose if status == "GRANTED" else None,
    }


@router.post("/grant-consent")
def grant_consent(
    consent: ConsentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return update_consent(
        consent,
        "GRANTED",
        db,
        current_user,
    )


@router.post("/revoke-consent")
def revoke_consent(
    consent: ConsentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return update_consent(
        consent,
        "REVOKED",
        db,
        current_user,
    )


@router.get("/my-consents")
def my_consents(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Latest consent status per doctor for the logged-in patient, plus the full history."""
    if current_user.role != "patient":
        raise HTTPException(status_code=403, detail="Only patients can view their consents")
    patient = db.query(Patient).filter(Patient.user_id == current_user.id).first()
    if not patient:
        return {"current": [], "history": []}
    rows = (
        db.query(Consent)
        .filter(Consent.patient_id == patient.patient_id)
        .order_by(Consent.id.asc())
        .all()
    )
    latest = {}
    for r in rows:
        latest[r.doctor_id] = r
    exp = {e.consent_id: e.expires_at for e in db.query(ConsentExpiry).filter(
        ConsentExpiry.consent_id.in_([r.id for r in latest.values()] or [0])).all()}
    now = datetime.utcnow()

    scope_rows = {
        row.consent_id: row
        for row in db.query(ConsentScope).filter(
            ConsentScope.consent_id.in_([r.id for r in latest.values()] or [0])
        ).all()
    }

    def state(r):
        if r.status == "GRANTED" and r.id in exp and exp[r.id] <= now:
            return "EXPIRED"
        return r.status

    def consent_details(r):
        saved = scope_rows.get(r.id)
        # Legacy consent without a scope row retains its original all-access meaning.
        scopes = (
            sorted(v.strip() for v in saved.scopes.split(",") if v.strip())
            if saved else sorted(SCOPES)
        )
        return {
            "doctor_id": r.doctor_id,
            "status": state(r),
            "expires_at": exp[r.id].isoformat() + "Z"
                if r.id in exp and r.status == "GRANTED" else None,
            "scopes": scopes,
            "purpose": saved.purpose if saved else None,
        }

    return {
        "current": [consent_details(r) for r in latest.values()],
        "history": [
            {"id": r.id, "doctor_id": r.doctor_id, "status": r.status,
             "at": r.created_at.isoformat() + "Z"} for r in rows
        ],
    }


@router.get("/doctors")
def list_doctors(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Doctor ids and usernames so a patient can choose who to grant access to."""
    docs = db.query(User).filter(User.role == "doctor").order_by(User.id).all()
    from models import ClinicLocation, UserHospital
    hs = {h.user_id: h.hospital for h in db.query(UserHospital).all()}
    cl = {c.user_id: c for c in db.query(ClinicLocation).all()}
    return [{"doctor_id": d.id, "username": d.username,
             "hospital": hs.get(d.id, ""), "clinic_name": cl[d.id].clinic_name if d.id in cl else "", "city": cl[d.id].city if d.id in cl else "",
             "latitude": cl[d.id].latitude if d.id in cl else None, "longitude": cl[d.id].longitude if d.id in cl else None}
            for d in docs]


@router.get("/staff")
def list_staff(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Doctors, labs, pharmacies and insurers a patient can give consent to."""
    rows = db.query(User).filter(User.role.in_(STAFF_ROLES)).order_by(User.id).all()
    return [{"doctor_id": u.id, "username": u.username, "role": u.role} for u in rows]
