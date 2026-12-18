"""Tests for patient-reported health information in emergency access."""

import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

CODE = r'''
import os
import sys

sys.path.insert(0, sys.argv[1])

os.environ.update(
    HEALTHCARE_SECRET_KEY="e" * 40,
    DATABASE_URL="sqlite:///./emergency_test.db",
    LEDGER_DB="emergency_test_ledger.db",
    DOCUMENTS_DIR="emergency_test_docs",
)

from fastapi.testclient import TestClient
import main
import auth
import models
from database import SessionLocal

client = TestClient(main.app)
password = "Passw0rd-long-1"

# Create a doctor account.
db = SessionLocal()
doctor = models.User(
    username="emergencydoctor",
    password=auth.hash_password(password),
    role="doctor",
)
db.add(doctor)
db.commit()
db.refresh(doctor)

# Enable emergency access for this doctor.
db.add(models.EmergencyClinician(user_id=doctor.id, enabled=1))
db.commit()
doctor_id = doctor.id
db.close()

def login(username):
    response = client.post(
        "/auth/login",
        data={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    return {
        "Authorization": "Bearer " + response.json()["access_token"]
    }

doctor_headers = login("emergencydoctor")

# Create a patient account and patient record.
response = client.post(
    "/auth/register",
    json={
        "username": "emergencypatient",
        "password": password,
        "role": "patient",
    },
)
assert response.status_code == 200, response.text
patient_headers = login("emergencypatient")

response = client.post(
    "/patients",
    headers=patient_headers,
    json={
        "name": "Emergency Test Patient",
        "age": 45,
        "gender": "F",
        "phone": "9999999999",
    },
)
assert response.status_code == 200, response.text
patient_id = response.json()["patient_id"]

# Save the patient's self-reported health profile.
response = client.put(
    "/my/health-profile",
    headers=patient_headers,
    json={
        "blood_group": "B+",
        "allergies": "Penicillin",
        "conditions": "Asthma",
        "medications": "Salbutamol",
        "emergency_name": "Emergency Contact",
        "emergency_phone": "8888888888",
    },
)
assert response.status_code == 200, response.text

# Doctor requests emergency access.
response = client.post(
    "/emergency-access",
    headers=doctor_headers,
    json={
        "patient_id": patient_id,
        "reason": "Patient unconscious and needs urgent assessment",
    },
)
assert response.status_code == 200, response.text
request_id = response.json()["request_id"]

# Retrieve the emergency record.
response = client.get(
    f"/emergency-access/{request_id}/patient-record",
    headers=doctor_headers,
)
assert response.status_code == 200, response.text

data = response.json()
profile = data["emergency_health_profile"]

assert profile is not None
assert profile["blood_group"] == "B+"
assert profile["allergies"] == "Penicillin"
assert profile["conditions"] == "Asthma"
assert profile["medications"] == "Salbutamol"

assert data["profile_source"] == "PATIENT_REPORTED"
assert "not been clinically verified" in data["profile_notice"]
assert "emergency_phone" not in profile
assert "8888888888" not in str(data)

print("PASS: approved emergency access returns the saved health profile")

# Create another patient who has no health profile.
response = client.post(
    "/auth/register",
    json={
        "username": "patientwithoutprofile",
        "password": password,
        "role": "patient",
    },
)
assert response.status_code == 200, response.text
second_patient_headers = login("patientwithoutprofile")

response = client.post(
    "/patients",
    headers=second_patient_headers,
    json={
        "name": "No Profile Patient",
        "age": 30,
        "gender": "M",
        "phone": "7777777777",
    },
)
assert response.status_code == 200, response.text
second_patient_id = response.json()["patient_id"]

response = client.post(
    "/emergency-access",
    headers=doctor_headers,
    json={
        "patient_id": second_patient_id,
        "reason": "Patient unconscious and requires urgent assessment",
    },
)
assert response.status_code == 200, response.text
second_request_id = response.json()["request_id"]

response = client.get(
    f"/emergency-access/{second_request_id}/patient-record",
    headers=doctor_headers,
)
assert response.status_code == 200, response.text

data = response.json()
assert data["emergency_health_profile"] is None
assert data["profile_source"] == "PATIENT_REPORTED"

print("PASS: missing health profile does not break emergency access")
print("EMERGENCY HEALTH PROFILE TESTS PASSED")
'''

def test_emergency_health_profile():
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run(
            [sys.executable, "-c", CODE, HERE],
            cwd=tmp,
            capture_output=True,
            text=True,
            timeout=180,
        )
        assert result.returncode == 0, (
            result.stdout[-3000:] + "\n" + result.stderr[-5000:]
        )
        assert "EMERGENCY HEALTH PROFILE TESTS PASSED" in result.stdout
