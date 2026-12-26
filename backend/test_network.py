"""Isolated integration tests for signed hospital peer networking."""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

CODE = r'''
import os, sys, base64, hashlib
sys.path.insert(0, sys.argv[1])

os.environ.update(
    HEALTHCARE_SECRET_KEY="f" * 40,
    DATABASE_URL="sqlite:///./network-test.db",
    LEDGER_DB="network-test-ledger.db",
    DOCUMENTS_DIR="network-docs",
    APP_ENV="development",
)

from fastapi.testclient import TestClient
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding, PublicFormat
)

import main
import auth
import models
import routers.network as network
import ledger_bridge

client = TestClient(main.app)
PW = "NetworkTestPassword123"

# Create isolated users.
db = main.SessionLocal() if hasattr(main, "SessionLocal") else None
from database import SessionLocal
db = SessionLocal()

for username, role in (("network-admin", "admin"),
                       ("network-patient", "patient")):
    db.add(models.User(
        username=username,
        password=auth.hash_password(PW),
        role=role
    ))
db.commit()
db.close()

def login(username):
    response = client.post(
        "/auth/login",
        data={"username": username, "password": PW}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}

ADMIN = login("network-admin")
PATIENT = login("network-patient")

# Authentication and role restrictions.
assert client.get("/admin/peers").status_code == 401
assert client.get("/admin/peers", headers=PATIENT).status_code == 403

# Generate a remote hospital signing key.
private_key = Ed25519PrivateKey.generate()
public_raw = private_key.public_key().public_bytes(
    Encoding.Raw, PublicFormat.Raw
)
public_b64 = base64.b64encode(public_raw).decode()
key_id = hashlib.sha256(public_raw).hexdigest()[:16]

public_info = {
    "algorithm": "Ed25519",
    "public_key": public_b64,
    "key_id": key_id,
}

def make_anchor(height, marker="a"):
    head = hashlib.sha256(
        f"head-{height}-{marker}".encode()
    ).hexdigest()
    merkle = hashlib.sha256(
        f"merkle-{height}-{marker}".encode()
    ).hexdigest()
    created = 1700000000.0 + height

    message = (
        f"healthcare-ledger-anchor|{height}|{head}|"
        f"{merkle}|{created}"
    ).encode()

    signature = base64.b64encode(
        private_key.sign(message)
    ).decode()

    return {
        "height": height,
        "head_hash": head,
        "merkle_root": merkle,
        "created_at": created,
        "key_id": key_id,
        "signature": signature,
    }

anchor1 = make_anchor(1)
anchor2 = make_anchor(2)

# Mock only the remote hospital responses.
remote_state = {
    "/ledger/public-key": public_info,
    "/ledger/anchor": anchor1,
    "/ledger/anchor-at/1": anchor1,
    "/ledger/anchor-at/2": anchor2,
}

def fake_remote_get(url, path):
    if path not in remote_state:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=502,
            detail=f"Unexpected test path: {path!r}; "
                   f"available paths: {sorted(remote_state)}"
        )
    return remote_state[path]

network.remote_get = fake_remote_get

# Resolve example.com offline (the peer-URL guard does real DNS otherwise); every other host still resolves for real.
import socket
_real_gai = socket.getaddrinfo
def _gai(host, *a, **k):
    if host == "example.com":
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
    return _real_gai(host, *a, **k)
socket.getaddrinfo = _gai

# Register a peer and pin its public key.
r = client.post(
    "/admin/peers",
    headers=ADMIN,
    json={"name": "Hospital Test", "url": "https://example.com"},
)
assert r.status_code == 200, r.text
peer_id = r.json()["id"]
assert r.json()["key_id"] == key_id

# Duplicate peer rejected.
r = client.post(
    "/admin/peers",
    headers=ADMIN,
    json={"name": "Hospital Test", "url": "https://example.com"},
)
assert r.status_code == 409, r.text

# Peer listing.
r = client.get("/admin/peers", headers=ADMIN)
assert r.status_code == 200
assert len(r.json()) == 1

# Pull a valid signed anchor.
r = client.post(
    f"/admin/peers/{peer_id}/pull",
    headers=ADMIN,
)
assert r.status_code == 200, r.text
assert r.json()["status"] == "STORED"
assert r.json()["height"] == 1

# Tampered signature must be rejected.
bad = dict(anchor2)
bad["signature"] = base64.b64encode(b"x" * 64).decode()
remote_state["/ledger/anchor"] = bad

r = client.post(
    f"/admin/peers/{peer_id}/pull",
    headers=ADMIN,
)
assert r.status_code == 422, r.text

# A valid later anchor with matching historical checkpoint.
remote_state["/ledger/anchor"] = anchor2
remote_state["/ledger/anchor-at/1"] = anchor1

r = client.post(
    f"/admin/peers/{peer_id}/check",
    headers=ADMIN,
)
assert r.status_code == 200, r.text
assert r.json()["status"] == "OK"

# Validly signed but altered historical checkpoint must be detected.
remote_state["/ledger/anchor"] = make_anchor(3)
remote_state["/ledger/anchor-at/2"] = make_anchor(2, "tampered")

r = client.post(
    f"/admin/peers/{peer_id}/check",
    headers=ADMIN,
)
assert r.status_code == 200, r.text
assert r.json()["status"] == "MISMATCH"

# Key rotation must not be silently accepted.
rotated = Ed25519PrivateKey.generate()
rotated_raw = rotated.public_key().public_bytes(
    Encoding.Raw, PublicFormat.Raw
)
rotated_id = hashlib.sha256(rotated_raw).hexdigest()[:16]
rotated_created = 1700000010.0
rotated_head = hashlib.sha256(b"rotated-head").hexdigest()
rotated_merkle = hashlib.sha256(b"rotated-merkle").hexdigest()
rotated_message = (
    f"healthcare-ledger-anchor|4|{rotated_head}|"
    f"{rotated_merkle}|{rotated_created}"
).encode()

remote_state["/ledger/anchor"] = {
    "height": 4,
    "head_hash": rotated_head,
    "merkle_root": rotated_merkle,
    "created_at": rotated_created,
    "key_id": rotated_id,
    "signature": base64.b64encode(
        rotated.sign(rotated_message)
    ).decode(),
}

r = client.post(
    f"/admin/peers/{peer_id}/pull",
    headers=ADMIN,
)
assert r.status_code == 422, r.text

# Verify that the remote URL validator rejects internal targets.
from fastapi import HTTPException

for url in (
    "http://192.168.1.10",
    "https://127.0.0.1",
    "https://169.254.169.254",
    "ftp://example.com",
    "http://example.com",
):
    try:
        network.validate_peer_url(url)
    except HTTPException as exc:
        assert exc.status_code == 422, (url, exc.status_code)
    else:
        raise AssertionError("Unsafe peer URL accepted: " + url)

# Remove peer and associated witness anchors.
r = client.delete(
    f"/admin/peers/{peer_id}",
    headers=ADMIN,
)
assert r.status_code == 200, r.text

db = SessionLocal()
assert db.query(models.Peer).filter_by(id=peer_id).first() is None
assert db.query(models.PeerAnchor).filter_by(peer_id=peer_id).count() == 0
db.close()

print("NETWORK INTEGRATION TESTS: PASS")
'''

def test_network_integration():
    with tempfile.TemporaryDirectory() as directory:
        env = {
            key: value
            for key, value in os.environ.items()
            if key not in (
                "DATABASE_URL",
                "LEDGER_DB",
                "HEALTHCARE_SECRET_KEY",
                "APP_BASE_URL",
            )
        }

        result = subprocess.run(
            [sys.executable, "-c", CODE, HERE],
            cwd=directory,
            capture_output=True,
            text=True,
            timeout=300,
            env=env,
        )

        assert result.returncode == 0, (
            result.stdout[-3000:] + result.stderr[-5000:]
        )
        assert "NETWORK INTEGRATION TESTS: PASS" in result.stdout
