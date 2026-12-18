"""Isolated FHIR export integration tests. Never uses the active database."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

TEST_CODE = r'''
import os
import sys
import base64
import hashlib
from datetime import datetime, timedelta

sys.path.insert(0, sys.argv[1])

os.environ.update(
    HEALTHCARE_SECRET_KEY="f" * 40,
    DATABASE_URL="sqlite:///./fhir-test.db",
    LEDGER_DB="fhir-test-ledger.db",
    DOCUMENTS_DIR="fhir-test-documents",
    APP_ENV="development",
)

from fastapi.testclient import TestClient
from database import SessionLocal
from models import (
    User, Patient, Consent, ConsentScope, ConsentExpiry,
    HealthProfile, LabResult, Prescription, InsuranceClaim,
    PatientDocument,
)
import auth
import main
import routers.fhir as fhir

client = TestClient(main.app)
events = []

# Isolate integrity and ledger dependencies.
fhir.verify_patient_integrity = lambda db, patient: {
    "status": "VALID",
    "message": "Test integrity verification",
}
fhir.ledger_bridge.record_event = lambda event_type, **fields: (
    events.append((event_type, fields)) or "test-block"
)

PASSWORD = "FhirIntegrationTest123!"

db = SessionLocal()

patient_user = User(
    username="fhir-patient",
    password=auth.hash_password(PASSWORD),
    role="patient",
)
other_patient_user = User(
    username="fhir-other-patient",
    password=auth.hash_password(PASSWORD),
    role="patient",
)
doctor = User(
    username="fhir-doctor",
    password=auth.hash_password(PASSWORD),
    role="doctor",
)
lab_user = User(
    username="fhir-lab",
    password=auth.hash_password(PASSWORD),
    role="lab",
)

db.add_all([patient_user, other_patient_user, doctor, lab_user])
db.flush()

patient = Patient(
    user_id=patient_user.id,
    name="Test Patient",
    age=30,
    gender="female",
    phone="9000000001",
)
other_patient = Patient(
    user_id=other_patient_user.id,
    name="Other Patient",
    age=40,
    gender="male",
    phone="9000000002",
)
db.add_all([patient, other_patient])
db.flush()

patient_id = patient.patient_id
other_patient_id = other_patient.patient_id

db.add(HealthProfile(
    patient_id=patient_id,
    blood_group="O+",
    allergies="Pollen",
    conditions="Asthma",
    medications="Inhaler",
    emergency_name="Emergency Contact",
    emergency_phone="9000000003",
))

db.add_all([
    LabResult(
        patient_id=patient_id,
        lab_user_id=lab_user.id,
        test_name="Test Blood",
        result="Normal",
    ),
    Prescription(
        patient_id=patient_id,
        doctor_id=doctor.id,
        medication="Test Medication",
        dosage="Once daily",
        status="PRESCRIBED",
    ),
    InsuranceClaim(
        patient_id=patient_id,
        amount=100.0,
        description="Test claim",
        status="SUBMITTED",
    ),
    PatientDocument(
        patient_id=patient_id,
        uploader_id=patient_user.id,
        filename="test-report.pdf",
        content_type="application/pdf",
        size=123,
        sha256=hashlib.sha256(b"test document").hexdigest(),
        stored_name="test-document-encrypted",
    ),
])

db.commit()
patient_user_id = patient_user.id
doctor_id = doctor.id
lab_id = lab_user.id
db.close()


def login(username):
    response = client.post(
        "/auth/login",
        data={"username": username, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return {
        "Authorization": "Bearer " + response.json()["access_token"]
    }


PATIENT = login("fhir-patient")
OTHER_PATIENT = login("fhir-other-patient")
DOCTOR = login("fhir-doctor")
LAB = login("fhir-lab")


def grant(scopes, purpose="treatment", expires=None, status="GRANTED"):
    db = SessionLocal()
    row = Consent(
        patient_id=patient_id,
        doctor_id=doctor_id,
        status=status,
    )
    db.add(row)
    db.flush()
    db.add(ConsentScope(
        consent_id=row.id,
        scopes=",".join(scopes),
        purpose=purpose,
    ))
    if expires:
        db.add(ConsentExpiry(
            consent_id=row.id,
            expires_at=expires,
        ))
    db.commit()
    db.close()


def resource_types(bundle):
    return [
        entry["resource"]["resourceType"]
        for entry in bundle["entry"]
    ]


# 1. Patient can export only their own record.
r = client.get("/fhir/me/Bundle", headers=PATIENT)
assert r.status_code == 200, r.text
bundle = r.json()
assert bundle["resourceType"] == "Bundle"
assert bundle["type"] == "collection"
assert bundle["total"] == len(bundle["entry"])
assert "Patient" in resource_types(bundle)
assert "Observation" in resource_types(bundle)
assert "RelatedPerson" in resource_types(bundle)

patient_resource = next(
    e["resource"] for e in bundle["entry"]
    if e["resource"]["resourceType"] == "Patient"
)
assert patient_resource["id"] == str(patient_id)

# 2. A non-patient cannot use the patient self-export endpoint.
assert client.get("/fhir/me/Bundle", headers=DOCTOR).status_code == 403
assert client.get("/fhir/me/Bundle", headers=LAB).status_code == 403

# 3. Unauthenticated access is rejected.
assert client.get("/fhir/me/Bundle").status_code == 401

# 4. A doctor without consent cannot export.
r = client.get(
    f"/fhir/Patient/{patient_id}/Bundle",
    headers=DOCTOR,
)
assert r.status_code == 403, r.text

# 5. Non-doctor cannot use staff export, even if consent exists.
grant(["demographics", "labs", "prescriptions", "claims", "documents"])
r = client.get(
    f"/fhir/Patient/{patient_id}/Bundle",
    headers=LAB,
)
assert r.status_code == 403

# 6. Doctor receives all individually consented categories.
r = client.get(
    f"/fhir/Patient/{patient_id}/Bundle",
    headers=DOCTOR,
)
assert r.status_code == 200, r.text
bundle = r.json()
types = resource_types(bundle)

assert "Patient" in types
assert "Observation" in types
assert "MedicationRequest" in types
assert "Claim" in types
assert "DocumentReference" in types
assert "RelatedPerson" not in types

# 7. Document hash is FHIR base64Binary, not hexadecimal.
document = next(
    e["resource"] for e in bundle["entry"]
    if e["resource"]["resourceType"] == "DocumentReference"
)
attachment = document["content"][0]["attachment"]
expected_hash = base64.b64encode(
    hashlib.sha256(b"test document").digest()
).decode("ascii")
assert attachment["hash"] == expected_hash
assert "data" not in attachment
assert "stored_name" not in str(bundle)

# 8. Only demographics consent: no optional category resources.
grant(["demographics"])
r = client.get(
    f"/fhir/Patient/{patient_id}/Bundle",
    headers=DOCTOR,
)
assert r.status_code == 200, r.text
types = resource_types(r.json())
assert types == ["Patient"]

# 9. Each optional category is independent.
for scope, expected_type in [
    ("labs", "Observation"),
    ("prescriptions", "MedicationRequest"),
    ("claims", "Claim"),
    ("documents", "DocumentReference"),
]:
    grant(["demographics", scope])
    r = client.get(
        f"/fhir/Patient/{patient_id}/Bundle",
        headers=DOCTOR,
    )
    assert r.status_code == 200, r.text
    types = resource_types(r.json())
    assert expected_type in types, (scope, types)

    for forbidden in {
        "Observation", "MedicationRequest", "Claim", "DocumentReference"
    } - {expected_type}:
        assert forbidden not in types, (scope, forbidden, types)

# 10. Expired consent is rejected.
grant(
    ["demographics", "labs"],
    expires=datetime.utcnow() - timedelta(minutes=1),
)
r = client.get(
    f"/fhir/Patient/{patient_id}/Bundle",
    headers=DOCTOR,
)
assert r.status_code == 403, r.text

# 11. Revoked consent is rejected.
grant(
    ["demographics", "labs"],
    status="REVOKED",
)
r = client.get(
    f"/fhir/Patient/{patient_id}/Bundle",
    headers=DOCTOR,
)
assert r.status_code == 403, r.text

# 12. Missing patient returns 404.
r = client.get(
    "/fhir/Patient/999999/Bundle",
    headers=DOCTOR,
)
assert r.status_code == 404, r.text

# 13. Invalid patient integrity blocks doctor export.
grant(["demographics"])
fhir.verify_patient_integrity = lambda db, patient: {
    "status": "TAMPERED",
    "message": "Test mismatch",
}
r = client.get(
    f"/fhir/Patient/{patient_id}/Bundle",
    headers=DOCTOR,
)
assert r.status_code == 409, r.text

# 14. Audit event records successful exports.
successful_exports = [
    event for event in events
    if event[0] == "FHIR_EXPORT"
]
assert successful_exports
assert all(
    "patient_id" in fields and "resource_count" in fields
    for _, fields in successful_exports
)

# 15. Audit events do not contain medical record contents.
for event_type, fields in events:
    assert "Pollen" not in str(fields)
    assert "Asthma" not in str(fields)
    assert "Test Medication" not in str(fields)
    assert "Normal" not in str(fields)

# 16. A patient cannot export another patient's record by changing URL.
# The patient endpoint has no caller-controlled patient ID and always
# resolves the authenticated account's own linked record.
r = client.get("/fhir/me/Bundle", headers=OTHER_PATIENT)
assert r.status_code == 200, r.text
other_bundle = r.json()
other_resource = next(
    e["resource"] for e in other_bundle["entry"]
    if e["resource"]["resourceType"] == "Patient"
)
assert other_resource["id"] == str(other_patient_id)
assert other_resource["id"] != str(patient_id)

print("FHIR INTEGRATION: ALL 16 CHECK GROUPS PASSED")
db = SessionLocal()
db.close()
'''

def test_fhir_integration():
    with tempfile.TemporaryDirectory(prefix="healthcare-fhir-test-") as tmp:
        result = subprocess.run(
            [sys.executable, "-c", TEST_CODE, str(HERE)],
            cwd=tmp,
            text=True,
            capture_output=True,
            timeout=120,
        )
        assert result.returncode == 0, (
            f"FHIR integration failed.\n"
            f"STDOUT:\n{result.stdout}\n"
            f"STDERR:\n{result.stderr}"
        )
        assert "ALL 16 CHECK GROUPS PASSED" in result.stdout
