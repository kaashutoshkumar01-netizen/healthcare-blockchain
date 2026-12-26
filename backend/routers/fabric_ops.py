import os
"""Authenticated operations against the Fabric network (two hospitals by default, N hospitals when configured)."""
import json
import re
import subprocess
import hashlib
import httpx
from pathlib import Path
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Form, Response
from pydantic import BaseModel, Field

import fabric_topology
from models import User
from routers.authentication import get_current_user
from routers.fabric_status import (
    PROJECT, NETWORK, WORK, PEER_BIN, CRYPTO, RECOVERY,
    CHANNEL, CHAINCODE, ORGS, _peer_env, _admin_only,
)

router = APIRouter(prefix="/admin/fabric", tags=["Fabric Operations"])

ORDERER = os.environ.get("FABRIC_ORDERER_ADDR", "127.0.0.1:7050")
ORDERER_CA = (
    CRYPTO /
    "ordererOrganizations/example.com/orderers/"
    "orderer.example.com/tls/ca.crt"
)


def _decode_result(output):
    """Extract JSON returned by Fabric chaincode query."""
    value = (output or "").strip()
    if not value:
        return None
    try:
        return json.loads(value)
    except ValueError:
        pass

    for start in ("{", "[", '"'):
        pos = value.find(start)
        if pos >= 0:
            try:
                return json.loads(value[pos:])
            except ValueError:
                continue
    return {"raw_result": value[:4000]}



def _extract_chaincode_payload(output):
    """Extract the JSON response returned by an invoked chaincode function."""
    match = re.search(
        r'payload:\s*"((?:\\.|[^"\\])*)"',
        output or "",
        re.DOTALL,
    )
    if not match:
        return None

    try:
        decoded = json.loads('"' + match.group(1) + '"')
        if isinstance(decoded, str):
            try:
                return json.loads(decoded)
            except ValueError:
                return decoded
        return decoded
    except (ValueError, TypeError):
        return None


def _query(org_name, function, args):
    """Read from org_name's own peer; if that hospital's peer is down, any other hospital's peer returns the same ledger state."""
    last = None
    for name in [org_name] + [n for n in ORGS if n != org_name]:
        try:
            return _query_one(name, function, args)
        except HTTPException as exc:
            if exc.status_code not in (502, 503, 504):
                raise
            last = exc
    raise last


def _query_one(org_name, function, args):
    org = ORGS[org_name]
    if not PEER_BIN.is_file():
        raise HTTPException(503, "Fabric peer CLI is unavailable")

    command = [
        str(PEER_BIN), "chaincode", "query",
        "-C", CHANNEL, "-n", CHAINCODE,
        "-c", json.dumps({"function": function, "Args": args}),
    ]

    try:
        result = subprocess.run(
            command,
            env=_peer_env(org),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Fabric query timed out")
    except OSError:
        raise HTTPException(503, "Could not start Fabric peer CLI")

    if result.returncode != 0:
        raise HTTPException(
            502,
            "Fabric query failed. Check peer connectivity and chaincode logs.",
        )

    return _decode_result(result.stdout)


def _invoke(org_name, function, args):
    """Submit a real transaction with the required peer endorsements and event wait."""
    org = ORGS[org_name]
    signers = [ORGS[n] for n in fabric_topology.endorsers(ORGS, prefer=org_name)]
    orderer = fabric_topology.pick_orderer()
    orderer_ca = orderer.get("ca") or ORDERER_CA

    required = [PEER_BIN, orderer_ca]
    for o in signers:
        required += [o["tls_ca"], o["admin_msp"] / "signcerts"]
    if not all(Path(p).exists() for p in required):
        raise HTTPException(503, "Required Fabric CLI, TLS or identity files are missing")

    command = [str(PEER_BIN), "chaincode", "invoke", "-o", orderer["address"]]
    if orderer.get("host_override"):
        command += ["--ordererTLSHostnameOverride", orderer["host_override"]]
    command += ["--tls", "--cafile", str(orderer_ca), "-C", CHANNEL, "-n", CHAINCODE]
    for o in signers:
        command += ["--peerAddresses", o["address"], "--tlsRootCertFiles", str(o["tls_ca"])]
    command += ["--waitForEvent", "--waitForEventTimeout", "40s", "-c", json.dumps({"function": function, "Args": args})]

    try:
        result = subprocess.run(
            command,
            env=_peer_env(org),
            capture_output=True,
            text=True,
            timeout=55,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(
            504,
            "Fabric invoke timed out. Check the ledger before retrying.",
        )
    except OSError:
        raise HTTPException(503, "Could not start Fabric peer CLI")

    output = (result.stdout or "") + "\n" + (result.stderr or "")
    if result.returncode != 0:
        # Keep detailed CLI diagnostics in a local file, not in the API response.
        debug_file = Path("/tmp/fabric-invoke-debug.log")
        with debug_file.open("a") as log:
            log.write("\n========== FABRIC INVOKE FAILURE ==========\n")
            log.write(f"Time: {datetime.now().isoformat()}\n")
            log.write(f"Return code: {result.returncode}\n")
            log.write("STDOUT:\n" + (result.stdout or "") + "\n")
            log.write("STDERR:\n" + (result.stderr or "") + "\n")
        raise HTTPException(
            502,
            "Fabric transaction was not confirmed. Check local diagnostic log.",
        )

    tx_match = re.search(
        r"(?:txid|transaction id)\s*[:=]\s*([a-fA-F0-9]{20,})",
        output,
        re.IGNORECASE,
    )
    if not tx_match:
        tx_match = re.search(r"\b([a-fA-F0-9]{64})\b", output)

    if "status:200" not in output and "Chaincode invoke successful" not in output:
        raise HTTPException(502, "Fabric did not confirm successful chaincode execution")

    return {
        "success": True,
        "transaction_id": tx_match.group(1) if tx_match else None,
        "function": function,
        "channel": CHANNEL,
        "chaincode": CHAINCODE,
        "endorsing_peers": [o["address"] for o in signers],
        "message": "Fabric accepted the invoke and the CLI completed its event wait.",
        "_chaincode_payload": _extract_chaincode_payload(output),
    }


class CrossAccessRequest(BaseModel):
    patient_id: str = Field(min_length=1, max_length=100)
    record_id: str = Field(min_length=1, max_length=150)
    from_hospital: str = Field(default="Hospital B", pattern=r"^Hospital [A-H]$")   # which hospital asks (A-H; only those that exist are accepted)


class DashboardAuditEvent(BaseModel):
    description: str = Field(min_length=3, max_length=300)


@router.get("/transactions/events")
def transaction_events(
    event_type: str = Query(default="", max_length=100),
    admin: User = Depends(_admin_only),
):
    result = _query("Hospital A", "GetEvents", [event_type])
    return {"source": "Hyperledger Fabric", "event_type": event_type, "events": result}


@router.get("/transactions/audit/{patient_id}")
def patient_audit(patient_id: str, admin: User = Depends(_admin_only)):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", patient_id):
        raise HTTPException(400, "Invalid patient identifier")
    result = _query("Hospital A", "GetAuditLog", [patient_id])
    return {"source": "Hyperledger Fabric", "patient_id": patient_id, "audit": result}


@router.get("/consent/{patient_id}")
def fabric_consent(patient_id: str, admin: User = Depends(_admin_only)):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", patient_id):
        raise HTTPException(400, "Invalid patient identifier")
    result = _query("Hospital A", "GetConsent", [patient_id])
    return {
        "source": "Hyperledger Fabric",
        "patient_id": patient_id,
        "consent": result,
        "patient_identity_required_for_changes": True,
    }


@router.post("/cross-hospital/access")
def cross_hospital_access(
    request: CrossAccessRequest,
    admin: User = Depends(_admin_only),
):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", request.patient_id):
        raise HTTPException(400, "Invalid patient identifier")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,150}", request.record_id):
        raise HTTPException(400, "Invalid record identifier")

    # The chosen hospital (default Hospital B) submits the request. The patient access decision is
    # verified against the audit entry created by this exact transaction.
    if request.from_hospital not in ORGS:
        raise HTTPException(400, "Unknown hospital: " + request.from_hospital)
    msp = ORGS[request.from_hospital]["msp"]
    result = _invoke(
        request.from_hospital,
        "RequestCrossBorderAccess",
        [request.patient_id, msp, request.record_id],
    )

    tx_id = result.get("transaction_id")
    decision_entry = None
    verification_error = None

    if tx_id:
        try:
            audit = _query("Hospital A", "GetAuditLog", [request.patient_id])
            if isinstance(audit, list):
                decision_entry = next(
                    (
                        entry for entry in audit
                        if isinstance(entry, dict)
                        and entry.get("txId") == tx_id
                        and entry.get("action") in (
                            "ACCESS_GRANTED",
                            "ACCESS_DENIED",
                        )
                    ),
                    None,
                )
        except HTTPException:
            verification_error = "The transaction committed, but its audit decision could not be queried."
    else:
        verification_error = "The transaction committed, but its ID was unavailable for audit correlation."

    result.pop("_chaincode_payload", None)

    # The transaction ID is not secret (it is public on the channel) and is the handle for the block proof:
    # GET /admin/fabric/tx/{transaction_id}. This endpoint is admin-only.
    result["transaction_id"] = tx_id

    result.update({
        "transaction_committed": True,
        "decision_verified": decision_entry is not None,
        "access_allowed": (
            decision_entry["action"] == "ACCESS_GRANTED"
            if decision_entry else None
        ),
        "access_status": (
            decision_entry["action"]
            if decision_entry else "UNKNOWN"
        ),
        "requesting_hospital": msp,
        "patient_id": request.patient_id,
        "record_id": request.record_id,
    })

    if decision_entry:
        result["message"] = (
            "Access granted by the current on-chain patient consent."
            if result["access_allowed"]
            else "Access denied by the current on-chain patient consent."
        )
    else:
        result["message"] = verification_error or (
            "Transaction committed, but the matching access decision "
            "was not found in the audit log."
        )

    return result


@router.post("/events")
def dashboard_audit_event(
    request: DashboardAuditEvent,
    admin: User = Depends(_admin_only),
):
    # Fixed event type; no arbitrary chaincode function or PHI payload accepted.
    payload = {
        "source": "admin_dashboard",
        "actor": str(admin.username)[:100],
        "description": request.description,
    }
    return _invoke(
        "Hospital A",
        "RecordEvent",
        ["DASHBOARD_AUDIT", json.dumps(payload, separators=(",", ":"))],
    )


# ==============================================================
# IPFS + FABRIC MEDICAL DOCUMENT INTEGRATION
# ==============================================================

IPFS_API = "http://127.0.0.1:5001"
IPFS_MAX_SIZE = 5 * 1024 * 1024

ALLOWED_DOCUMENT_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/webp",
    "text/plain",
}


@router.post("/documents/upload")
async def upload_medical_record_to_ipfs(
    patient_id: str = Form(...),
    record_id: str = Form(...),
    file: UploadFile = File(...),
    from_hospital: str = Form("Hospital A"),
    admin: User = Depends(_admin_only),
):
    """
    Any hospital (default Hospital A):
    Upload document to IPFS and store its CID and SHA-256 on Fabric.
    """
    if not re.fullmatch(r"Hospital [A-H]", from_hospital) or from_hospital not in ORGS:
        raise HTTPException(400, "Unknown hospital: " + from_hospital[:20])

    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", patient_id):
        raise HTTPException(400, "Invalid patient identifier")

    if not re.fullmatch(r"[A-Za-z0-9_-]{1,150}", record_id):
        raise HTTPException(400, "Invalid record identifier")

    content_type = (file.content_type or "").split(";")[0].strip().lower()

    if content_type not in ALLOWED_DOCUMENT_TYPES:
        raise HTTPException(415, "Unsupported document type")

    data = await file.read(IPFS_MAX_SIZE + 1)

    if not data:
        raise HTTPException(400, "Uploaded file is empty")

    if len(data) > IPFS_MAX_SIZE:
        raise HTTPException(413, "Maximum document size is 5 MB")

    # Basic file-signature validation.
    signatures = {
        "application/pdf": data.startswith(b"%PDF-"),
        "image/jpeg": data.startswith(b"\xff\xd8\xff"),
        "image/png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/webp": (
            len(data) >= 12
            and data.startswith(b"RIFF")
            and data[8:12] == b"WEBP"
        ),
        "text/plain": b"\x00" not in data,
    }

    if not signatures.get(content_type, False):
        raise HTTPException(
            400,
            "File content does not match its declared document type"
        )

    sha256 = hashlib.sha256(data).hexdigest()
    stored_hash = "sha256:" + sha256

    filename = (file.filename or "medical-record").replace("\\", "_")
    filename = re.sub(r"[^A-Za-z0-9_.-]", "_", filename)[:120]

    # Upload to the local IPFS node.
    try:
        ipfs_response = httpx.post(
            IPFS_API + "/api/v0/add",
            params={"pin": "true"},
            files={
                "file": (
                    filename,
                    data,
                    content_type,
                )
            },
            timeout=90,
        )
        ipfs_response.raise_for_status()
        ipfs_result = ipfs_response.json()

    except (httpx.HTTPError, ValueError):
        raise HTTPException(
            502,
            "IPFS upload failed. Check the local IPFS node."
        )

    cid = ipfs_result.get("Hash")

    if not cid or not re.fullmatch(r"[A-Za-z0-9]{20,100}", cid):
        raise HTTPException(502, "IPFS returned an invalid content identifier")

    # The uploading hospital writes the metadata to the existing Fabric ledger.
    try:
        fabric_result = _invoke(
            from_hospital,
            "CreateMedicalRecord",
            [patient_id, record_id, cid, stored_hash],
        )
    except HTTPException:
        raise

    payload = fabric_result.pop("_chaincode_payload", None)
    tx_id = fabric_result.pop("transaction_id", None)

    return {
        "success": True,
        "message": "Document uploaded to IPFS and metadata submitted to Hyperledger Fabric.",
        "source": "IPFS + Hyperledger Fabric",
        "hospital": ORGS[from_hospital]["msp"],
        "patient_id": patient_id,
        "record_id": record_id,
        "cid": cid,
        "sha256": stored_hash,
        "file_size": len(data),
        "content_type": content_type,
        "fabric_transaction_committed": True,
        "fabric_transaction_id": tx_id,
        "fabric_record": payload,
    }


@router.post("/documents/access")
def retrieve_medical_record_from_ipfs(
    request: CrossAccessRequest,
    admin: User = Depends(_admin_only),
):
    """
    Any requesting hospital (default Hospital B):
    Obtain Fabric authorization, verify the matching audit transaction,
    download the IPFS document and verify its SHA-256 before returning it.
    """

    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", request.patient_id):
        raise HTTPException(400, "Invalid patient identifier")

    if not re.fullmatch(r"[A-Za-z0-9_-]{1,150}", request.record_id):
        raise HTTPException(400, "Invalid record identifier")

    # Step 1: the chosen hospital requests access using its own Fabric identity.
    if request.from_hospital not in ORGS:
        raise HTTPException(400, "Unknown hospital: " + request.from_hospital)
    fabric_result = _invoke(
        request.from_hospital,
        "RequestCrossBorderAccess",
        [
            request.patient_id,
            ORGS[request.from_hospital]["msp"],
            request.record_id,
        ],
    )

    tx_id = fabric_result.get("transaction_id")
    payload = fabric_result.get("_chaincode_payload")

    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except ValueError:
            payload = None

    if not tx_id:
        raise HTTPException(
            502,
            "Fabric transaction ID unavailable; refusing document retrieval."
        )

    # Step 2: Verify the exact transaction in the on-chain audit log.
    try:
        audit = _query(
            "Hospital A",
            "GetAuditLog",
            [request.patient_id],
        )
    except HTTPException:
        raise HTTPException(
            502,
            "Could not verify the Fabric access audit."
        )

    matching_event = None

    if isinstance(audit, list):
        matching_event = next(
            (
                entry for entry in audit
                if isinstance(entry, dict)
                and entry.get("txId") == tx_id
                and entry.get("action") in (
                    "ACCESS_GRANTED",
                    "ACCESS_DENIED",
                )
            ),
            None,
        )

    if not matching_event:
        raise HTTPException(
            403,
            "No matching on-chain access decision. Document retrieval blocked."
        )

    if matching_event.get("action") != "ACCESS_GRANTED":
        raise HTTPException(
            403,
            "Access denied by the current patient consent recorded on Fabric."
        )

    if not isinstance(payload, dict) or payload.get("allowed") is not True:
        raise HTTPException(
            403,
            "Fabric did not return an affirmative authorization."
        )

    cid = payload.get("cid")
    expected_hash = payload.get("hash")

    if (
        not isinstance(cid, str)
        or not re.fullmatch(r"[A-Za-z0-9]{20,100}", cid)
        or not isinstance(expected_hash, str)
        or not re.fullmatch(r"(?:sha256:)?[a-fA-F0-9]{64}", expected_hash)
    ):
        raise HTTPException(
            502,
            "Invalid CID or integrity hash returned by Fabric."
        )

    # Step 3: Fetch the actual file from the local IPFS node.
    try:
        ipfs_response = httpx.post(
            IPFS_API + "/api/v0/cat",
            params={"arg": cid},
            timeout=90,
        )
        ipfs_response.raise_for_status()
        document_bytes = ipfs_response.content

    except httpx.HTTPError:
        raise HTTPException(
            502,
            "IPFS document retrieval failed."
        )

    if not document_bytes or len(document_bytes) > IPFS_MAX_SIZE:
        raise HTTPException(
            502,
            "Retrieved document is empty or exceeds the allowed size."
        )

    # Step 4: Verify actual file bytes against the hash stored on Fabric.
    actual_hash = hashlib.sha256(document_bytes).hexdigest()
    expected_hash = expected_hash.removeprefix("sha256:").lower()

    if actual_hash != expected_hash:
        raise HTTPException(
            409,
            "INTEGRITY FAILURE: downloaded document does not match the Fabric hash."
        )

    # Return a generic binary attachment; the chaincode stores no filename.
    return Response(
        content=document_bytes,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": (
                'attachment; filename="verified-medical-record.bin"'
            ),
            "X-Fabric-Authorization": "GRANTED",
            "X-Fabric-Audit-Verified": "true",
            "X-IPFS-Integrity": "SHA256-VERIFIED",
            "X-Document-SHA256": actual_hash,
            "X-Fabric-Channel": CHANNEL,
        },
    )
