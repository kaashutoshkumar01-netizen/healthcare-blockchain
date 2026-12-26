"""Role-based access to the Hyperledger Fabric dashboard for patients and doctors (/fabric/portal/*).

Who sees what (all enforced here on the server, the browser only hides menus):
- patient: only their own Fabric records (Fabric patient id PT<patient_id>), their own on-chain consent and audit trail; can enable
  their Fabric record (choosing which hospitals are approved at that moment), upload, retrieve and send a copy to another hospital.
- lab / pharmacy / insurance: same rules as a doctor (they act as the hospital they are assigned to; insurance cannot upload).
- doctor: acts as the hospital they belong to (account hospital name ending in a letter, e.g. "Hospital B"). Sees records whose
  on-chain consent approves that hospital (or whose home hospital it is), can retrieve them (chaincode check + audit entry + SHA-256),
  upload for such patients, and transfer to another hospital only if the patient's consent covers the receiving hospital.
- admin: unchanged, uses the existing /fabric/* routes.
Consent grant/revoke is still NOT offered: the chaincode needs the patient's own Fabric certificate for that.
Only hashes and pointers go on the ledger; files stay encrypted off-chain.
"""
import base64
import binascii
import json
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import fabric_client as fc
import fabric_storage_flow as flow
import storage_backends as sb
from database import get_db
from models import Patient, User, UserHospital
from routers.authentication import get_current_user

router = APIRouter(prefix="/fabric/portal", tags=["Fabric dashboard - patient and doctor"])
STAFF = ("doctor", "lab", "pharmacy", "insurance")
CAN_UPLOAD = ("doctor", "lab", "pharmacy")      # insurance reads and forwards, it does not create medical records
ALLOWED_EXT = (".pdf", ".jpg", ".jpeg", ".png", ".webp", ".txt")


def _guard(fn, *a, **k):
    if not fc.configured():
        raise HTTPException(503, "Fabric is not configured. Set FABRIC_WORK.")
    try:
        return fn(*a, **k)
    except fc.FabricError as exc:
        raise HTTPException(502, str(exc))
    except sb.StorageError as exc:
        raise HTTPException(502, str(exc))


def _letter(name):
    m = re.search(r"(?:^|[\s_-])([A-Ha-h])$", (name or "").strip()) or re.fullmatch(r"([A-Ha-h])", (name or "").strip())
    return m.group(1).upper() if m else None


def _who(user: User, db: Session):
    if user.role not in ("patient",) + STAFF:
        raise HTTPException(403, "Patient, doctor, lab, pharmacy or insurance account required (administrators use the admin pages)")
    row = db.query(UserHospital).filter_by(user_id=user.id).first()
    letter = _letter(row.hospital) if row else None
    info = {"role": user.role, "username": user.username, "hospital_name": row.hospital if row else None, "hospital": letter}
    if user.role == "patient":
        p = db.query(Patient).filter_by(user_id=user.id).first()
        if not p:
            raise HTTPException(404, "No patient profile for this account")
        info["fabric_patient_id"] = "PT%d" % p.patient_id
        info["hospital"] = letter or "A"      # patient with no hospital assigned is homed at Hospital A
    elif not letter:
        raise HTTPException(400, "Your account has no Fabric hospital yet. An administrator must assign a hospital such as 'Hospital A'.")
    return info


def _consent(pid):
    try:
        return fc.query("A", "GetConsent", pid) or {}
    except fc.FabricError:
        return {}


def _covers(consent, letter):
    """True if the chaincode would treat `letter` as approved for this consent object."""
    name = "Hospital" + letter
    home = str(consent.get("homeHospital") or "")
    return name in (consent.get("approvedHospitals") or []) or home in (name, name + "MSP") or home.startswith(name)


def _can_see(who, pid):
    if who["role"] == "patient":
        return pid == who["fabric_patient_id"]
    return _covers(_consent(pid), who["hospital"])


def _need(who, pid):
    if not _can_see(who, pid):
        raise HTTPException(403, "Not allowed: %s" % ("this is not your record" if who["role"] == "patient" else
                            "the patient's on-chain consent does not approve Hospital " + who["hospital"]))


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    who = _who(user, db)
    who["hospitals"] = sorted(fc._orgs_all()) if fc.configured() else []
    if who["role"] == "patient" and fc.configured():
        c = _consent(who["fabric_patient_id"])
        who["enabled"] = bool(c)
        who["consent"] = c or None
    return who


class EnableIn(BaseModel):
    approved_hospitals: list[str] = Field(default_factory=list, max_length=8)


@router.post("/enable")
def enable(body: EnableIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Patient: put your own record on the Fabric channel, approving the hospitals you choose now (home hospital always included)."""
    who = _who(user, db)
    if who["role"] != "patient":
        raise HTTPException(403, "Patients only")
    letters = set(fc._orgs_all()) if fc.configured() else set()
    ap = {x.replace("Hospital", "").strip().upper() for x in body.approved_hospitals}
    if not ap <= letters:
        raise HTTPException(400, "Unknown hospital. Choose from " + ", ".join(sorted(letters)))
    ap.add(who["hospital"])
    pid = who["fabric_patient_id"]
    if _consent(pid):
        raise HTTPException(409, "Your Fabric record is already enabled. Consent changes need your own Fabric certificate.")
    _guard(fc.register_patient, pid, json.dumps(["Hospital" + x for x in sorted(ap)]), who["hospital"])
    return {"success": True, "patient_id": pid, "home_hospital": "Hospital " + who["hospital"], "approved": sorted(ap), "consent": _consent(pid)}


@router.get("/records")
def records(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    who = _who(user, db)
    store = flow.load()
    out, cache = [], {}
    for key, m in store.items():
        pid, rid = key.split("|", 1)
        if who["role"] == "patient":
            if pid != who["fabric_patient_id"]:
                continue
        else:
            if pid not in cache:
                cache[pid] = _covers(_consent(pid), who["hospital"])
            if not cache[pid]:
                continue
        out.append({"patient_id": pid, "record_id": rid, "filename": m.get("filename"), "size": m.get("size"),
                    "storage": (m.get("backend") or "").upper(), "encrypted": bool(m.get("encrypted")), "pointer": m.get("pointer")})
    return {"role": who["role"], "hospital": who["hospital"], "total": len(out), "records": out}


@router.get("/consent/{patient_id}")
def consent(patient_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    who = _who(user, db)
    _need(who, patient_id)
    return _guard(fc.consent, patient_id)


@router.get("/audit/{patient_id}")
def audit(patient_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    who = _who(user, db)
    _need(who, patient_id)
    return _guard(fc.audit, patient_id)


class UploadIn(BaseModel):
    patient_id: str = Field(min_length=1, max_length=40)
    record_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    filename: str = Field(min_length=1, max_length=120)
    content_b64: str


@router.post("/upload")
def upload(body: UploadIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    who = _who(user, db)
    if who["role"] not in ("patient",) + CAN_UPLOAD:
        raise HTTPException(403, "Insurance accounts cannot upload medical records")
    _need(who, body.patient_id)
    if not body.filename.lower().endswith(ALLOWED_EXT):
        raise HTTPException(400, "Allowed: PDF, JPEG, PNG, WebP, text")
    try:
        data = base64.b64decode(body.content_b64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(400, "content_b64 is not valid base64")
    if not data or len(data) > sb.MAX_BYTES:
        raise HTTPException(400, "file must be 1 byte to 5 MB")
    return _guard(flow.upload, body.patient_id, body.record_id, body.filename, data, None, True, who["hospital"])


class RecIn(BaseModel):
    patient_id: str = Field(min_length=1, max_length=40)
    record_id: str = Field(min_length=1, max_length=80)


@router.post("/retrieve")
def retrieve(body: RecIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Open a record as my hospital: chaincode consent check + audit entry, fetch, decrypt, SHA-256 against the ledger."""
    who = _who(user, db)
    _need(who, body.patient_id)
    if "%s|%s" % (body.patient_id, body.record_id) not in flow.load():
        raise HTTPException(404, "Unknown record")
    out = _guard(flow.retrieve, body.patient_id, body.record_id, who["hospital"])
    data = out.pop("data", None)
    out["content_b64"] = base64.b64encode(data).decode() if data else None
    out["requested_by"] = {"role": who["role"], "username": who["username"], "hospital": "Hospital " + who["hospital"]}
    return out


class TransferIn(RecIn):
    to_hospital: str = Field(pattern=r"^[A-H]$")


@router.post("/transfer")
def transfer(body: TransferIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Send a record to another hospital. The receiving hospital's access request is decided by the chaincode, so a hospital the
    patient has not approved is DENIED (and the denial is written to the ledger)."""
    who = _who(user, db)
    _need(who, body.patient_id)
    if body.to_hospital == who["hospital"]:
        raise HTTPException(400, "Choose a different hospital")
    if body.to_hospital not in fc._orgs_all():
        raise HTTPException(400, "Unknown hospital")
    if "%s|%s" % (body.patient_id, body.record_id) not in flow.load():
        raise HTTPException(404, "Unknown record")
    out = _guard(flow.retrieve, body.patient_id, body.record_id, body.to_hospital)
    data = out.pop("data", None)
    return {"from_hospital": "Hospital " + who["hospital"], "to_hospital": "Hospital " + body.to_hospital, "sent_by": {"role": who["role"], "username": who["username"]},
            "patient_id": body.patient_id, "record_id": body.record_id, "fabric_authorization": out["fabric_authorization"],
            "integrity": out.get("integrity"), "audit_verified": out.get("fabric_audit_verified"), "delivered_bytes": len(data) if data else 0,
            "verified_sha256": out.get("verified_sha256"), "success": bool(out.get("success")), "message": out.get("message"),
            "fabric_transaction": out.get("fabric_transaction"), "consent_version": out.get("consent_version"), "reason": out.get("reason"),
            "decision": "ACCEPTED by chaincode" if out["fabric_authorization"] == "GRANTED" else "REJECTED by chaincode",
            "at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(timespec="seconds")}



# ---- sample dataset records: rows of backend/datasets/real_data/healthcare_patients_dataset.csv ----
from fastapi import Query
from routers import fabric_dataset as ds

COLS = ("Name", "Age", "Gender", "Blood Type", "Medical Condition", "Doctor", "Hospital", "Admission Type", "Medication", "Test Results")


@router.get("/dataset")
def dataset(q: str = Query("", max_length=60), limit: int = Query(15, ge=1, le=50), offset: int = Query(0, ge=0),
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Staff: browse sample patient records that can be put on the Fabric channel. (A patient gets their own sample record, see /sample.)"""
    who = _who(user, db)
    if who["role"] == "patient":
        raise HTTPException(403, "Patients use 'Load my sample record'")
    rs = ds.rows()
    idx = list(range(len(rs)))
    if q.strip():
        ql = q.strip().lower()
        idx = [i for i in idx if ql in rs[i]["Name"].lower() or ql in rs[i]["Medical Condition"].lower()]
    store = flow.load()
    page = [{"row": i, "patient_id": "DSP%d" % i, "home_hospital": ds.source_hospital(i), **{k: rs[i][k] for k in COLS},
             "on_fabric": any(k.startswith("DSP%d|" % i) for k in store)} for i in idx[offset:offset + limit]]
    return {"total": len(idx), "offset": offset, "rows": page}


class ImportIn(BaseModel):
    row: int = Field(ge=0)


def _put_row(pid, rid, row, home, approved, from_letter):
    ds._ensure_patient(pid, home, approved)
    if "%s|%s" % (pid, rid) in flow.load():
        return "already on Fabric"
    flow.upload(pid, rid, "sample-record-%d.txt" % row, ds.row_json(row), None, True, from_letter)
    return "uploaded"


@router.post("/dataset/import")
def dataset_import(body: ImportIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Staff: put sample record `row` on Fabric (encrypted off-chain, hash on the ledger) so it can be accessed and transferred.
    The sample patient approves every hospital of the network, like the admin transfer panel does."""
    who = _who(user, db)
    if who["role"] == "patient":
        raise HTTPException(403, "Staff accounts only")
    if who["role"] not in CAN_UPLOAD:
        raise HTTPException(403, "Insurance accounts cannot create medical records")
    if body.row >= len(ds.rows()):
        raise HTTPException(404, "row out of range")
    home = ds.source_hospital(body.row)
    rid = "DS%d-%s-%s" % (body.row, home, sb.sha256_hex(ds.row_json(body.row))[:8])
    pid = "DSP%d" % body.row
    st = _guard(_put_row, pid, rid, body.row, home, ["Hospital" + x for x in sorted(fc._orgs_all())], home)
    return {"success": True, "patient_id": pid, "record_id": rid, "home_hospital": "Hospital " + home, "status": st}


@router.post("/sample")
def sample(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Patient: load a sample health record into MY OWN Fabric record (needs 'Enable my Fabric record' first)."""
    who = _who(user, db)
    if who["role"] != "patient":
        raise HTTPException(403, "Patients only")
    pid = who["fabric_patient_id"]
    if not _consent(pid):
        raise HTTPException(409, "Enable your Fabric record first")
    n = len(ds.rows())
    row = int(pid[2:]) % n
    rid = "SAMPLE-%d" % row
    if "%s|%s" % (pid, rid) in flow.load():
        return {"success": True, "patient_id": pid, "record_id": rid, "status": "already on Fabric"}
    _guard(flow.upload, pid, rid, "sample-record-%d.txt" % row, ds.row_json(row), None, True, who["hospital"])
    return {"success": True, "patient_id": pid, "record_id": rid, "status": "uploaded"}


# ---- read-only network / ledger views for every role (no patient data, no controls) ----
import re as _re
from routers import fabric_proof as fpf

_TX = _re.compile(r"^[0-9a-fA-F]{64}$")


@router.get("/status")
def net_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Peer / orderer / ledger-agreement health. Same numbers the admin overview shows; contains no patient data."""
    _who(user, db)
    if not fc.configured():
        return {"configured": False, "connected": False}
    return {"configured": True, **_guard(fc.network_status)}


def _visible_pids(who):
    if who["role"] == "patient":
        return [who["fabric_patient_id"]]
    pids = sorted({k.split("|", 1)[0] for k in flow.load()})
    return [p for p in pids if _covers(_consent(p), who["hospital"])]


@router.get("/ledger")
def ledger(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Ledger activity (Fabric audit entries with their transaction ids) for the patients this account may see, newest first."""
    who = _who(user, db)
    rows = []
    for pid in _visible_pids(who)[:40]:
        for r in _guard(fc.audit, pid)["audit"]:
            rows.append({"patient_id": pid, "action": r.get("action"), "by": r.get("performedBy"), "tx_id": r.get("txId"), "at": r.get("timestamp"),
                         "record_id": (r.get("details") or {}).get("recordId")})
    rows.sort(key=lambda r: r["at"] or "", reverse=True)
    return {"total": len(rows), "rows": rows[:60]}


@router.get("/proof/{txid}")
def proof(txid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Block proof of a transaction: block number, previous/data/header hash, validation code, hash-chain check. Allowed only for
    transactions that belong to a patient this account may see."""
    who = _who(user, db)
    if not _TX.match(txid):
        raise HTTPException(400, "A Fabric transaction ID is 64 hexadecimal characters")
    ok = False
    for pid in _visible_pids(who):
        if any((r.get("txId") or "").lower() == txid.lower() for r in _guard(fc.audit, pid)["audit"]):
            ok = True
            break
    if not ok:
        raise HTTPException(403, "This transaction does not belong to a record you may see")
    try:
        return _guard(fpf.build_proof, txid)
    except KeyError:
        raise HTTPException(404, "Transaction not found in the block the peer returned")
