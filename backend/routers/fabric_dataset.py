"""Kaggle synthetic patient/hospital dataset inside the Hyperledger Fabric dashboard.

Source: backend/datasets/real_data/healthcare_patients_dataset.csv (Kaggle "Healthcare Dataset",
synthetic names and values - NOT real patients). A row is turned into a canonical JSON record and pushed
through the real Fabric flow: register patient -> encrypt -> store off-chain -> hash on the ledger ->
another hospital asks access -> chaincode checks consent + audit -> fetch, decrypt, compare SHA-256 ->
the received bytes are compared with the original dataset row.
"""
import csv
import json
import os
import threading

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

import fabric_client as fc
import fabric_storage_flow as flow
import storage_backends as sb
from models import User
from routers.admin import admin_only

router = APIRouter(prefix="/fabric/dataset", tags=["Fabric dashboard - Kaggle dataset"])

CSV_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "datasets", "real_data", "healthcare_patients_dataset.csv")
_lock = threading.Lock()
_rows = None


def rows():
    global _rows
    with _lock:
        if _rows is None:
            with open(CSV_PATH, newline="", encoding="utf-8") as f:
                _rows = list(csv.DictReader(f))
        return _rows


def row_json(i):
    """Canonical (sorted keys, no spaces) JSON bytes of dataset row i - the exact bytes that travel between hospitals."""
    r = rows()[i]
    doc = {"record_no": i, **r}
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def source_hospital(i):
    """Deterministic home hospital for a row, spread over the hospitals that exist on this network."""
    letters = sorted(fc._orgs_all())
    return letters[i % len(letters)]


def _guard(fn, *a, **k):
    if not fc.configured():
        raise HTTPException(503, "Fabric is not configured. Set FABRIC_WORK.")
    try:
        return fn(*a, **k)
    except fc.FabricError as exc:
        raise HTTPException(502, str(exc))


@router.get("/info")
def info(admin: User = Depends(admin_only)):
    rs = rows()
    return {"source": "Kaggle - Healthcare Dataset (synthetic, prasad22)", "file": "backend/datasets/real_data/healthcare_patients_dataset.csv",
            "rows": len(rs), "columns": list(rs[0].keys()) if rs else [], "synthetic": True,
            "note": "Names and values are synthetic. Only the SHA-256 goes on the Fabric ledger; the record itself is encrypted off-chain."}


@router.get("/records")
def records(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0), q: str = Query("", max_length=60),
            admin: User = Depends(admin_only)):
    rs = rows()
    idx = range(len(rs))
    if q.strip():
        ql = q.strip().lower()
        idx = [i for i in idx if ql in rs[i]["Name"].lower() or ql in rs[i]["Medical Condition"].lower() or ql in rs[i]["Hospital"].lower()]
    idx = list(idx)
    page = idx[offset:offset + limit]
    out = [{"row": i, "home_hospital": source_hospital(i), "patient_id": "DSP%d" % i, **{k: rs[i][k] for k in
            ("Name", "Age", "Gender", "Blood Type", "Medical Condition", "Doctor", "Hospital", "Admission Type", "Medication", "Test Results")}}
           for i in page]
    return {"total": len(idx), "offset": offset, "records": out}


class TransferIn(BaseModel):
    row: int = Field(ge=0)
    from_hospital: str | None = Field(default=None, pattern=r"^[A-H]$")
    to_hospital: str = Field(pattern=r"^[A-H]$")
    grant_all: bool = True


def _ensure_patient(pid, home, approved):
    try:
        fc.register_patient(pid, json.dumps(approved), home)
        return "registered"
    except fc.FabricError as exc:
        if "already registered" in str(exc):
            return "already registered"
        raise


def transfer_row(row, frm, to, grant_all=True):
    """Run one dataset row from hospital `frm` to hospital `to` through the real Fabric flow."""
    letters = fc._orgs_all()
    if row >= len(rows()):
        raise HTTPException(404, "row out of range")
    if frm not in letters or to not in letters:
        raise HTTPException(400, "Unknown hospital for this network: " + ",".join(sorted(letters)))
    frm = frm or source_hospital(row)
    pid = "DSP%d" % row
    approved = ["Hospital" + x for x in sorted(letters)] if grant_all else ["Hospital" + frm]
    original = row_json(row)
    steps = [{"step": "dataset row", "detail": "row %d of Kaggle synthetic dataset, %d bytes JSON" % (row, len(original))}]
    steps.append({"step": "register patient on Fabric", "detail": _ensure_patient(pid, frm, approved), "home_hospital": "Hospital " + frm})
    rid = "DS%d-%s-%s" % (row, frm, sb.sha256_hex(original)[:8])
    if "%s|%s" % (pid, rid) in flow.load():
        steps.append({"step": "upload", "detail": "record already on the ledger from an earlier transfer, reused (hash re-checked on retrieval)"})
    else:
        up = flow.upload(pid, rid, "dataset-row-%d.txt" % row, original, None, True, frm)
        steps.append({"step": "upload", "detail": "encrypted, stored on " + up["storage"] + ", hash committed on Fabric by " + up["hospital"],
                      "pointer": up["pointer"], "sha256": up["sha256"]})
    out = flow.retrieve(pid, rid, to)
    data = out.pop("data", None)
    steps.append({"step": "access request by Hospital " + to, "detail": out["fabric_authorization"], "audit_verified": out.get("fabric_audit_verified")})
    match = data is not None and data == original
    import datetime as _dt
    res = {"at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"), "row": row, "patient_id": pid, "record_id": rid, "from_hospital": "Hospital " + frm, "to_hospital": "Hospital " + to,
           "fabric_authorization": out["fabric_authorization"], "integrity": out.get("integrity"), "audit_verified": out.get("fabric_audit_verified"),
           "decrypted_with": out.get("decrypted_with"), "data_matches_row": match, "success": bool(out.get("success") and match),
           "received_preview": json.loads(data.decode()) if data else None, "steps": steps}
    return res


@router.post("/transfer")
def transfer(body: TransferIn, admin: User = Depends(admin_only)):
    frm = body.from_hospital or source_hospital(body.row)
    try:
        return _guard(transfer_row, body.row, frm, body.to_hospital, body.grant_all)
    except sb.StorageError as exc:
        raise HTTPException(502, str(exc))
