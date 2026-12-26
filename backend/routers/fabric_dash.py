"""Admin Fabric command centre API (/fabric/*) and the page /fabric-dashboard.

Every route needs an administrator login. Admins cannot read medical files here: the storage routes handle files that an
admin uploads for the demo, and retrieval is checked by the Fabric chaincode (patient consent) and by SHA-256.
Grant/revoke of consent is NOT offered: the chaincode needs the patient's own Fabric certificate for that.
"""
import base64
import binascii
import json
import os
import threading

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import fabric_client as fc
import fabric_storage_flow as flow
import keywrap
import storage_backends as sb
from models import User
from routers.admin import admin_only

router = APIRouter(prefix="/fabric", tags=["Fabric dashboard"])
page_router = APIRouter()
_FRONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "frontend")


@page_router.get("/fabric-dashboard", include_in_schema=False)
def fabric_page():
    return FileResponse(os.path.join(_FRONT, "fabric-dashboard.html"), media_type="text/html")


def _guard(fn, *a, **k):
    if not fc.configured():
        raise HTTPException(503, "Fabric is not configured. Set FABRIC_WORK (see hyperledger-fabric/native-network-2org/README.md).")
    try:
        return fn(*a, **k)
    except fc.FabricError as exc:
        raise HTTPException(502, str(exc))


@router.get("/status")
def status(admin: User = Depends(admin_only)):
    if not fc.configured():
        return {"configured": False, "connected": False, "hint": "FABRIC_WORK not set"}
    return {"configured": True, **fc.network_status()}


@router.get("/events")
def events(event_type: str = "", admin: User = Depends(admin_only)):
    rows = _guard(fc.events, event_type)
    return {"source": "Hyperledger Fabric", "count": len(rows), "events": rows}


class AuditIn(BaseModel):
    description: str = Field(min_length=1, max_length=200)


@router.post("/audit-event")
def audit_event(body: AuditIn, admin: User = Depends(admin_only)):
    return _guard(fc.submit_audit, admin.username, body.description)


@router.get("/consent/{patient_id}")
def consent(patient_id: str, admin: User = Depends(admin_only)):
    return _guard(fc.consent, patient_id)


class PatientIn(BaseModel):
    patient_id: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    approved_hospitals: list[str] = Field(default_factory=lambda: ["HospitalA"], max_length=8)
    home_hospital: str = Field(default="A", pattern=r"^[A-H]$")


@router.post("/patient")
def register_patient(body: PatientIn, admin: User = Depends(admin_only)):
    """Onboard a patient on the channel (home hospital A) with an initial approved list. Later grant/revoke needs the patient's own certificate."""
    allowed = {"Hospital" + x for x in fc._orgs_all()}
    if any(h not in allowed for h in body.approved_hospitals):
        raise HTTPException(400, "approved_hospitals may contain " + ", ".join(sorted(allowed)) + " only")
    if body.home_hospital not in fc._orgs_all():
        raise HTTPException(400, "Unknown home hospital")
    _guard(fc.register_patient, body.patient_id, json.dumps(body.approved_hospitals), body.home_hospital)
    return {"success": True, **_guard(fc.consent, body.patient_id)}


@router.get("/audit/{patient_id}")
def audit(patient_id: str, admin: User = Depends(admin_only)):
    return _guard(fc.audit, patient_id)


class AccessIn(BaseModel):
    patient_id: str = Field(min_length=1, max_length=40)
    record_id: str = Field(min_length=1, max_length=80)
    from_hospital: str = Field(default="B", pattern=r"^[A-H]$")


@router.post("/access-request")
def access_request(body: AccessIn, admin: User = Depends(admin_only)):
    r = _guard(fc.cross_hospital_request, body.patient_id, body.record_id, body.from_hospital)
    return r


@router.get("/storage/status")
def storage_status(admin: User = Depends(admin_only)):
    st = sb.status()
    st["key_exchange"] = {"scheme": "X25519 ECDH + HKDF-SHA256 + AES-256-GCM",
                          **{"Hospital%s_public" % x: keywrap.public_key("Hospital" + x) for x in fc._orgs_all()}}
    st["stored_records"] = len(flow.load())
    return st


class UploadIn(BaseModel):
    patient_id: str = Field(min_length=1, max_length=40)
    record_id: str = Field(min_length=1, max_length=80)
    filename: str = Field(min_length=1, max_length=120)
    content_b64: str
    backend: str | None = Field(default=None, pattern="^(ipfs|minio)$")
    encrypt: bool = True
    from_hospital: str = Field(default="A", pattern=r"^[A-H]$")


ALLOWED_EXT = (".pdf", ".jpg", ".jpeg", ".png", ".webp", ".txt")


@router.post("/storage/upload")
def storage_upload(body: UploadIn, admin: User = Depends(admin_only)):
    if not body.filename.lower().endswith(ALLOWED_EXT):
        raise HTTPException(400, "Allowed: PDF, JPEG, PNG, WebP, text")
    try:
        data = base64.b64decode(body.content_b64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(400, "content_b64 is not valid base64")
    if not data or len(data) > sb.MAX_BYTES:
        raise HTTPException(400, "file must be 1 byte to 5 MB")
    try:
        return _guard(flow.upload, body.patient_id, body.record_id, body.filename, data, body.backend, body.encrypt, body.from_hospital)
    except sb.StorageError as exc:
        raise HTTPException(502, str(exc))


@router.post("/storage/retrieve")
def storage_retrieve(body: AccessIn, admin: User = Depends(admin_only)):
    """Hospital B: chaincode consent check + audit entry, then fetch the file, decrypt with B's wrapped key, compare the SHA-256."""
    try:
        out = _guard(flow.retrieve, body.patient_id, body.record_id, body.from_hospital)
    except sb.StorageError as exc:
        raise HTTPException(502, str(exc))
    data = out.pop("data", None)
    out["content_b64"] = base64.b64encode(data).decode() if data else None
    return out
