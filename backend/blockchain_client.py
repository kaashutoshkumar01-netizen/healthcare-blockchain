"""
blockchain_client.py
----------------------
Bridges your FastAPI backend to a REAL Hyperledger Fabric network.

This uses the same `peer chaincode invoke/query` CLI that Fabric's own
tutorials use -- the most reliable, version-independent way to talk to a
Fabric network without pinning your backend to a specific SDK's API surface.
It shells out to the Fabric CLI container (or a peer binary configured with
the right environment variables), exactly as a human operator would type it
during testing, except done programmatically from your API layer.

Prerequisites (on the machine actually running the Fabric network):
  - fabric-samples/test-network is running (see README.md)
  - The `healthcare` chaincode has been installed, approved, and committed
    on `healthcare-channel`
  - Environment variables below point at your actual peer/orderer TLS certs
    and MSP directories, exactly as test-network's `setOrgEnv.sh` sets them

This file is meant to run ON THAT MACHINE (or in a container with access to
the same Docker network), not inside this chat sandbox -- Fabric itself
cannot run here.
"""

import json
import os
import subprocess
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Healthcare Blockchain API (Real Fabric Backend)")

# ---------------------------------------------------------------------------
# Fabric network configuration -- adjust these paths to match your actual
# test-network deployment (these match fabric-samples' default layout).
# ---------------------------------------------------------------------------
FABRIC_CFG_PATH = os.environ.get("FABRIC_CFG_PATH", "../blockchain-network/config")
CHANNEL_NAME = "healthcare-channel"
CHAINCODE_NAME = "healthcare"
ORDERER_CA = os.environ.get(
    "ORDERER_CA",
    "../blockchain-network/organizations/ordererOrganizations/healthcare.com/"
    "orderers/orderer.healthcare.com/msp/tlscacerts/tlsca.healthcare.com-cert.pem",
)
ORDERER_ADDRESS = os.environ.get("FABRIC_ORDERER_ADDR", "localhost:7050")


def _peer_env(org):
    """Environment variables matching test-network's setOrgEnv.sh for a given org."""
    org_paths = {
        "HospitalA": {
            "MSP": "HospitalAMSP",
            "PEER_ADDR": "localhost:7051",
            "TLS_ROOTCERT": "../blockchain-network/organizations/peerOrganizations/hospitala.healthcare.com/peers/peer0.hospitala.healthcare.com/tls/ca.crt",
            "MSPCONFIGPATH": "../blockchain-network/organizations/peerOrganizations/hospitala.healthcare.com/users/Admin@hospitala.healthcare.com/msp",
        },
        "HospitalB": {
            "MSP": "HospitalBMSP",
            "PEER_ADDR": "localhost:9051",
            "TLS_ROOTCERT": "../blockchain-network/organizations/peerOrganizations/hospitalb.healthcare.com/peers/peer0.hospitalb.healthcare.com/tls/ca.crt",
            "MSPCONFIGPATH": "../blockchain-network/organizations/peerOrganizations/hospitalb.healthcare.com/users/Admin@hospitalb.healthcare.com/msp",
        },
    }
    cfg = org_paths[org]
    env = os.environ.copy()
    env.update({
        "CORE_PEER_TLS_ENABLED": "true",
        "CORE_PEER_LOCALMSPID": cfg["MSP"],
        "CORE_PEER_TLS_ROOTCERT_FILE": cfg["TLS_ROOTCERT"],
        "CORE_PEER_MSPCONFIGPATH": cfg["MSPCONFIGPATH"],
        "CORE_PEER_ADDRESS": cfg["PEER_ADDR"],
        "FABRIC_CFG_PATH": FABRIC_CFG_PATH,
    })
    return env


def _invoke(org, function_name, args):
    """A ledger-writing transaction: goes through endorsement + ordering."""
    args_json = json.dumps([function_name] + args)
    cmd = [
        "peer", "chaincode", "invoke",
        "-o", ORDERER_ADDRESS,
        "--tls", "--cafile", ORDERER_CA,
        "-C", CHANNEL_NAME, "-n", CHAINCODE_NAME,
        "-c", f'{{"Args":{args_json}}}',
        "--waitForEvent",
    ]
    result = subprocess.run(cmd, env=_peer_env(org), capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise HTTPException(status_code=400, detail=result.stderr.strip())
    return {"status": "committed", "raw_output": result.stderr.strip()}


def _query(org, function_name, args):
    """A read-only query: does not touch the ordering service."""
    args_json = json.dumps([function_name] + args)
    cmd = [
        "peer", "chaincode", "query",
        "-C", CHANNEL_NAME, "-n", CHAINCODE_NAME,
        "-c", f'{{"Args":{args_json}}}',
    ]
    result = subprocess.run(cmd, env=_peer_env(org), capture_output=True, text=True, timeout=15)
    if result.returncode != 0:
        raise HTTPException(status_code=400, detail=result.stderr.strip())
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return {"raw": result.stdout.strip()}


# ---------------------------------------------------------------------------
# API models
# ---------------------------------------------------------------------------
class RegisterPatientRequest(BaseModel):
    org: str
    patient_id: str
    approved_hospitals: list[str] = []


class ConsentRequest(BaseModel):
    org: str
    patient_id: str
    hospital_id: str


class CreateRecordRequest(BaseModel):
    org: str
    patient_id: str
    record_id: str
    cid: str
    content_hash: str


class AccessRequest(BaseModel):
    org: str
    patient_id: str
    requesting_hospital: str
    record_id: str


# ---------------------------------------------------------------------------
# Routes -- each one is a real Fabric transaction, not a database write
# ---------------------------------------------------------------------------
@app.post("/patients/register")
def register_patient(req: RegisterPatientRequest):
    return _invoke(req.org, "RegisterPatient", [req.patient_id, json.dumps(req.approved_hospitals)])


@app.post("/consent/grant")
def grant_consent(req: ConsentRequest):
    return _invoke(req.org, "GrantConsent", [req.patient_id, req.hospital_id])


@app.post("/consent/revoke")
def revoke_consent(req: ConsentRequest):
    return _invoke(req.org, "RevokeConsent", [req.patient_id, req.hospital_id])


@app.get("/consent/{patient_id}")
def get_consent(patient_id: str, org: str = "HospitalA"):
    return _query(org, "GetConsent", [patient_id])


@app.post("/records/create")
def create_record(req: CreateRecordRequest):
    return _invoke(req.org, "CreateMedicalRecord", [req.patient_id, req.record_id, req.cid, req.content_hash])


@app.post("/records/access-request")
def request_access(req: AccessRequest):
    """This is the Cross-Border Consent Protocol check, enforced by
    chaincode running on real peers -- not a Python if-statement."""
    return _invoke(req.org, "RequestCrossBorderAccess", [req.patient_id, req.requesting_hospital, req.record_id])


@app.get("/audit/{patient_id}")
def get_audit_log(patient_id: str, org: str = "HospitalA"):
    return _query(org, "GetAuditLog", [patient_id])


@app.get("/health")
def health():
    return {"status": "ok", "note": "This API only works when a real Fabric network is running and reachable."}
