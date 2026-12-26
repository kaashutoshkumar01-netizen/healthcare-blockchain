from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Float
from database import Base
from datetime import datetime


class Patient(Base):
    __tablename__ = "patients"

    patient_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=True)
    name = Column(String)
    age = Column(Integer)
    gender = Column(String)
    phone = Column(String)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True)
    password = Column(String)
    role = Column(String)


class Consent(Base):
    __tablename__ = "consents"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.patient_id"))
    doctor_id = Column(Integer, ForeignKey("users.id"))
    status = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)

class ConsentExpiry(Base):
    """Optional end time for one GRANTED consent row (time-limited consent)."""
    __tablename__ = "consent_expiries"

    consent_id = Column(Integer, ForeignKey("consents.id"), primary_key=True)
    expires_at = Column(DateTime, nullable=False)


class ConsentScope(Base):
    """What a GRANTED consent covers (data categories) and why (a fixed list of purposes). No row = everything, as before."""
    __tablename__ = "consent_scopes"

    consent_id = Column(Integer, ForeignKey("consents.id"), primary_key=True)
    scopes = Column(String(100), nullable=False)      # comma separated, from access.SCOPES
    purpose = Column(String(30), nullable=True)        # from access.PURPOSES


class PatientDocument(Base):
    """An uploaded file. The file itself is encrypted on disk; this row holds only its description and SHA-256 of the original."""
    __tablename__ = "patient_documents"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.patient_id"), index=True, nullable=False)
    uploader_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    filename = Column(String(120), nullable=False)
    content_type = Column(String(40), nullable=False)
    size = Column(Integer, nullable=False)
    sha256 = Column(String(64), nullable=False)
    stored_name = Column(String(40), nullable=False, unique=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class UserHospital(Base):
    """Which hospital a user (staff or patient) belongs to. A name only; used to flag cross-hospital access."""
    __tablename__ = "user_hospitals"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    hospital = Column(String(80), nullable=False)


class ResearchOptIn(Base):
    """A patient's own choice to let a de-identified summary of their record be used for research."""
    __tablename__ = "research_optins"

    patient_id = Column(Integer, ForeignKey("patients.patient_id"), primary_key=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Peer(Base):
    """Another hospital's server whose signed ledger anchors we keep as a witness."""
    __tablename__ = "peers"

    id = Column(Integer, primary_key=True)
    name = Column(String(60), unique=True, nullable=False)
    url = Column(String(200), nullable=False)
    key_id = Column(String(32), nullable=False)
    public_key = Column(String(100), nullable=False)
    added_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class PeerAnchor(Base):
    __tablename__ = "peer_anchors"

    id = Column(Integer, primary_key=True)
    peer_id = Column(Integer, ForeignKey("peers.id"), nullable=False, index=True)
    height = Column(Integer, nullable=False)
    head_hash = Column(String(64), nullable=False)
    merkle_root = Column(String(64), nullable=False)
    created_at = Column(Float, nullable=False)
    signature = Column(String(200), nullable=False)
    received_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ResearchAdmission(Base):
    __tablename__ = "research_admissions"

    id = Column(Integer, primary_key=True, index=True)
    source_row = Column(Integer, unique=True, nullable=False, index=True)

    patient_name = Column(String)
    age = Column(Integer)
    gender = Column(String)
    blood_type = Column(String)
    medical_condition = Column(String)
    admission_date = Column(String)
    doctor = Column(String)
    hospital = Column(String)
    insurance_provider = Column(String)
    billing_amount = Column(String)
    room_number = Column(String)
    admission_type = Column(String)
    discharge_date = Column(String)
    medication = Column(String)
    test_results = Column(String)


class ResearchClaim(Base):
    __tablename__ = "research_claims"

    id = Column(Integer, primary_key=True, index=True)
    claim_id = Column(String, unique=True, nullable=False, index=True)

    provider_id = Column(String)
    source_patient_id = Column(String)
    date_of_service = Column(String)
    billed_amount = Column(String)
    procedure_code = Column(String)
    diagnosis_code = Column(String)
    allowed_amount = Column(String)
    paid_amount = Column(String)
    insurance_type = Column(String)
    claim_status = Column(String)
    reason_code = Column(String)
    follow_up_required = Column(String)
    ar_status = Column(String)
    outcome = Column(String)

class EmergencyAccessLog(Base):
    __tablename__ = "emergency_access_logs"

    id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(
        Integer,
        ForeignKey("patients.patient_id"),
        nullable=False,
    )

    doctor_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
    )

    reason = Column(String, nullable=False)

    status = Column(
        String,
        nullable=False,
        default="REQUESTED",
    )

    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )

    expires_at = Column(DateTime, nullable=True)

    reviewed_at = Column(DateTime, nullable=True)

class EmergencyAccessEvent(Base):
    __tablename__ = "emergency_access_events"

    id = Column(Integer, primary_key=True, index=True)

    request_id = Column(
        Integer,
        ForeignKey("emergency_access_logs.id"),
        nullable=False,
        index=True,
    )

    event_type = Column(String, nullable=False)

    details = Column(String, nullable=True)

    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )

class EmergencySecurityEvent(Base):
    __tablename__ = "emergency_security_events"

    id = Column(Integer, primary_key=True, index=True)

    doctor_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    requested_id = Column(Integer, nullable=False, index=True)

    event_type = Column(String, nullable=False)

    details = Column(String, nullable=False)

    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )


class EmergencyClinician(Base):
    """Doctors allowed to use break-glass access (was created by hand before; now part of the schema)."""
    __tablename__ = "emergency_clinicians"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    enabled = Column(Integer, nullable=False, default=0)



class RevokedToken(Base):
    """Logged-out tokens (by jti). Rows can be purged after expires_at."""
    __tablename__ = "revoked_tokens"
    jti = Column(String, primary_key=True)
    expires_at = Column(DateTime, nullable=False)


class DisabledUser(Base):
    """Accounts an admin has switched off. They cannot log in and existing tokens stop working."""
    __tablename__ = "disabled_users"
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    disabled_at = Column(DateTime, default=datetime.utcnow)


class LabResult(Base):
    __tablename__ = "lab_results"
    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.patient_id"), index=True, nullable=False)
    lab_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    test_name = Column(String, nullable=False)
    result = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Prescription(Base):
    __tablename__ = "prescriptions"
    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.patient_id"), index=True, nullable=False)
    doctor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    medication = Column(String, nullable=False)
    dosage = Column(String, nullable=False)
    status = Column(String, nullable=False, default="PRESCRIBED")   # PRESCRIBED | DISPENSED
    pharmacy_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    dispensed_at = Column(DateTime, nullable=True)


class InsuranceClaim(Base):
    __tablename__ = "insurance_claims"
    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.patient_id"), index=True, nullable=False)
    amount = Column(Float, nullable=False)
    description = Column(String, nullable=False)
    status = Column(String, nullable=False, default="SUBMITTED")    # SUBMITTED | APPROVED | REJECTED
    decided_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    decided_at = Column(DateTime, nullable=True)


class TokenCutoff(Base):
    """Tokens issued before valid_after are rejected (set on password change/reset, disable, refresh-token theft)."""
    __tablename__ = "token_cutoffs"
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    valid_after = Column(Float, nullable=False)


class RefreshToken(Base):
    """Opaque refresh tokens; only the SHA-256 hash is stored. Each use rotates it."""
    __tablename__ = "refresh_tokens"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    token_hash = Column(String, unique=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    revoked = Column(Integer, nullable=False, default=0)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    token_hash = Column(String, unique=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Integer, nullable=False, default=0)


class UserEmail(Base):
    __tablename__ = "user_emails"
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    email = Column(String, unique=True, nullable=False)


class ContactMessage(Base):
    """Messages from the public contact form (website)."""
    __tablename__ = "contact_messages"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False)
    message = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class DeletionRequest(Base):
    """A patient's request to have their personal data erased (see PRIVACY: ledger entries hold ids only)."""
    __tablename__ = "deletion_requests"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    patient_id = Column(Integer, nullable=True)
    status = Column(String, default="PENDING")     # PENDING -> COMPLETED
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)


class Appointment(Base):
    """A visit a patient asks a doctor for. The doctor confirms or declines; either side can cancel."""
    __tablename__ = "appointments"
    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.patient_id"), index=True, nullable=False)
    doctor_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    slot = Column(DateTime, nullable=False, index=True)
    reason = Column(String, nullable=False)
    status = Column(String, nullable=False, default="REQUESTED")   # REQUESTED | CONFIRMED | DECLINED | CANCELLED | COMPLETED
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)


class PasswordResetCode(Base):
    """A 6-digit code emailed with the reset link. Only a keyed hash is stored; 5 wrong tries kill it; one use."""
    __tablename__ = "password_reset_codes"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    code_hash = Column(String, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    used = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)


class ClinicLocation(Base):
    """Optional public clinic info a doctor chooses to publish (name, city, map point). Never patient data."""
    __tablename__ = "clinic_locations"
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    clinic_name = Column(String, nullable=False, default="")
    city = Column(String, nullable=False, default="")
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)


class HealthProfile(Base):
    """What a doctor in a new place needs first. Typed in by the patient (self-reported, not checked by any clinician)."""
    __tablename__ = "health_profiles"

    patient_id = Column(Integer, ForeignKey("patients.patient_id"), primary_key=True)
    blood_group = Column(String(5), nullable=True)
    allergies = Column(String(300), nullable=True)
    conditions = Column(String(300), nullable=True)
    medications = Column(String(300), nullable=True)
    emergency_name = Column(String(80), nullable=True)
    emergency_phone = Column(String(30), nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class TravelShare(Base):
    """A time-limited code the patient hands to a doctor in another city, state or country. Only a hash of the code is stored."""
    __tablename__ = "travel_shares"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.patient_id"), index=True, nullable=False)
    code_hash = Column(String(64), nullable=False, unique=True, index=True)
    label = Column(String(60), nullable=True)
    scopes = Column(String(60), nullable=False, default="")        # extra categories beyond the health summary: labs, prescriptions, documents
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    max_uses = Column(Integer, nullable=False, default=3)
    uses = Column(Integer, nullable=False, default=0)
    revoked_at = Column(DateTime, nullable=True)


class TravelVisit(Base):
    """One time a clinician opened a share: who they said they were, where, why, and what they wrote back. Clinician details are self-declared."""
    __tablename__ = "travel_visits"

    id = Column(Integer, primary_key=True, index=True)
    share_id = Column(Integer, ForeignKey("travel_shares.id"), index=True, nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.patient_id"), index=True, nullable=False)
    clinician_name = Column(String(80), nullable=False)
    licence_no = Column(String(40), nullable=False)
    hospital = Column(String(80), nullable=False)
    city = Column(String(60), nullable=False)
    state = Column(String(60), nullable=True)
    country = Column(String(60), nullable=False)
    reason = Column(String(200), nullable=False)
    note = Column(String(1500), nullable=True)               # diagnosis and advice written by the visiting clinician
    medicines = Column(String(500), nullable=True)           # what they advised; NOT an official prescription row
    opened_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    note_at = Column(DateTime, nullable=True)


class DemoAccount(Base):
    """Listed on the login page of a DEMO server only (DEMO_LOGIN=1), and only for accounts made with a shared demo password."""
    __tablename__ = "demo_accounts"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    label = Column(String(120), nullable=False)       # for example "Patient: Bobby Jackson (Cancer, Blue Cross)"
    source = Column(String(80), nullable=False)       # "dataset row 123" or "not from the dataset"


class PatientIntegrityOutbox(Base):
    """Durable queue for patient fingerprint blockchain events."""

    __tablename__ = "patient_integrity_outbox"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String(64), unique=True, nullable=False, index=True)
    patient_id = Column(
        Integer,
        ForeignKey("patients.patient_id"),
        nullable=False,
        index=True
    )
    version = Column(Integer, nullable=False)
    fingerprint = Column(String(64), nullable=False)
    status = Column(String(20), nullable=False, default="PENDING", index=True)
    attempts = Column(Integer, nullable=False, default=0)
    block_hash = Column(String(64), nullable=True)
    last_error = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    anchored_at = Column(DateTime, nullable=True)


class HospitalTransfer(Base):
    """A patient document sent from one hospital to another inside the app. Only ids, hospital names and the SHA-256 are kept here."""
    __tablename__ = "hospital_transfers"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.patient_id"), index=True, nullable=False)
    document_id = Column(Integer, ForeignKey("patient_documents.id"), nullable=False)
    sender_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    from_hospital = Column(String(80), nullable=False)
    to_hospital = Column(String(80), index=True, nullable=False)
    status = Column(String(12), nullable=False)          # DELIVERED or DENIED
    reason = Column(String(160), nullable=True)
    sha256 = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    received_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    received_at = Column(DateTime, nullable=True)
    received_verified = Column(Integer, nullable=True)   # 1 = SHA-256 matched on receipt
