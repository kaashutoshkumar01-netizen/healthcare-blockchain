"""
security.py
------------
Encryption, hashing, and consent-check helpers.

These simulate two of the architecture's layers:
  - Patient Identity & Consent: the patient holds the encryption key,
    not the hospital.
  - Cross-Border Bridge: a request is only honoured if the requesting
    hospital/country is on the patient's approved list.
"""

import hashlib
from cryptography.fernet import Fernet


def sha256_hash(data: str) -> str:
    return hashlib.sha256(data.encode()).hexdigest()


def generate_patient_key():
    """The patient's personal encryption key. In a real system this
    would be generated and held by the patient's own device/wallet,
    never by the hospital."""
    return Fernet.generate_key()


def encrypt_record(key, data: str) -> bytes:
    return Fernet(key).encrypt(data.encode())


def decrypt_record(key, token) -> str:
    if isinstance(token, str):
        token = token.encode()
    return Fernet(key).decrypt(token).decode()


def simulate_consent_check(requesting_hospital, approved_list):
    """Cross-Border Bridge simulation: access is only granted if the
    patient has approved this specific hospital in advance."""
    return requesting_hospital in approved_list
