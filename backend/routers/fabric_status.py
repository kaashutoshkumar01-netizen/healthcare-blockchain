"""Read-only status checks for the separate two-organisation Hyperledger Fabric network."""
import json
import os
import re
import socket
import subprocess
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from models import User
from routers.authentication import get_current_user

router = APIRouter(prefix="/admin/fabric", tags=["Hyperledger Fabric"])

# The recovered network uses the isolated recovery-test data directory.
# Its cryptographic identities and CLI configuration remain in the project.
PROJECT = Path(__file__).resolve().parents[2]
NETWORK = PROJECT / "hyperledger-fabric" / "native-network-2org"
WORK = NETWORK / "work"
PEER_BIN = WORK / "fabric" / "bin" / "peer"
RECOVERY = Path("/home/ashu/fabric-2org-recovery-test")
CRYPTO = WORK / "crypto"

CHANNEL = "healthchannel"
CHAINCODE = "healthcare"

ORGS = {
    "Hospital A": {
        "cfg": RECOVERY / "config-a",
        "msp": "HospitalAMSP",
        "address": "127.0.0.1:17051",
        "tls_ca": CRYPTO / "peerOrganizations/hospitala.example.com/peers/peer0.hospitala.example.com/tls/ca.crt",
        "admin_msp": CRYPTO / "peerOrganizations/hospitala.example.com/users/Admin@hospitala.example.com/msp",
        "chaincode_port": 10299,
    },
    "Hospital B": {
        "cfg": RECOVERY / "config-b",
        "msp": "HospitalBMSP",
        "address": "127.0.0.1:18051",
        "tls_ca": CRYPTO / "peerOrganizations/hospitalb.example.com/peers/peer0.hospitalb.example.com/tls/ca.crt",
        "admin_msp": CRYPTO / "peerOrganizations/hospitalb.example.com/users/Admin@hospitalb.example.com/msp",
        "chaincode_port": 10298,
    },
}

ORDERER_HOST = "127.0.0.1"
ORDERER_PORT = 7050

_cache = {"at": 0.0, "value": None}
_cache_lock = threading.Lock()
CACHE_SECONDS = 8


def _admin_only(user: User = Depends(get_current_user)):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin account required")
    return user


def _tcp_check(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1.5):
            return True
    except OSError:
        return False


def _peer_env(org: dict) -> dict:
    env = os.environ.copy()
    env.update({
        "FABRIC_CFG_PATH": str(org["cfg"]),
        "CORE_PEER_TLS_ENABLED": "true",
        "CORE_PEER_LOCALMSPID": org["msp"],
        "CORE_PEER_MSPCONFIGPATH": str(org["admin_msp"]),
        "CORE_PEER_TLS_ROOTCERT_FILE": str(org["tls_ca"]),
        "CORE_PEER_ADDRESS": org["address"],
    })
    return env


def _peer_command(org: dict, args: list[str]) -> tuple[bool, str]:
    if not PEER_BIN.is_file():
        return False, "Peer CLI is unavailable"
    required = [org["cfg"] / "core.yaml", org["tls_ca"], org["admin_msp"]]
    if not all(p.exists() for p in required):
        return False, "Fabric configuration or identity files are unavailable"

    try:
        result = subprocess.run(
            [str(PEER_BIN), *args],
            env=_peer_env(org),
            capture_output=True,
            text=True,
            timeout=12,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, "Peer query timed out"
    except OSError:
        return False, "Peer query could not be started"

    output = (result.stdout or "") + "\n" + (result.stderr or "")
    if result.returncode != 0:
        # Do not return raw CLI output; it may contain internal paths or details.
        return False, "Peer query failed"
    return True, output


def _peer_status(org: dict) -> dict:
    result = {
        "peer_reachable": _tcp_check(
            org["address"].rsplit(":", 1)[0],
            int(org["address"].rsplit(":", 1)[1]),
        ),
        "chaincode_service_reachable": _tcp_check("127.0.0.1", org["chaincode_port"]),
        "channel_query_ok": False,
        "height": None,
        "block_hash": None,
        "chaincode_committed": False,
        "chaincode_version": None,
        "chaincode_sequence": None,
        "approvals": {},
        "error": None,
    }

    if not result["peer_reachable"]:
        result["error"] = "Peer endpoint is not reachable"
        return result

    ok, output = _peer_command(
        org, ["channel", "getinfo", "-c", CHANNEL]
    )
    if ok:
        match = re.search(r"Blockchain info:\s*(\{.*\})", output, re.S)
        if match:
            try:
                info = json.loads(match.group(1))
                result["channel_query_ok"] = True
                result["height"] = info.get("height")
                result["block_hash"] = info.get("currentBlockHash")
            except (ValueError, TypeError):
                result["error"] = "Could not parse channel information"
        else:
            result["error"] = "Channel information was not returned"
    else:
        result["error"] = output

    ok, output = _peer_command(
        org,
        ["lifecycle", "chaincode", "querycommitted",
         "-C", CHANNEL, "-n", CHAINCODE],
    )
    if ok:
        version = re.search(r"Version:\s*([^,\s]+)", output)
        sequence = re.search(r"Sequence:\s*(\d+)", output)
        approvals = dict(re.findall(
            r"(HospitalAMSP|HospitalBMSP):\s*(true|false)", output
        ))
        result["chaincode_committed"] = bool(version and sequence)
        result["chaincode_version"] = version.group(1) if version else None
        result["chaincode_sequence"] = int(sequence.group(1)) if sequence else None
        result["approvals"] = approvals

    return result


def _collect_status() -> dict:
    orderer_reachable = _tcp_check(ORDERER_HOST, ORDERER_PORT)
    org_results = {
        name: _peer_status(config)
        for name, config in ORGS.items()
    }

    a = org_results["Hospital A"]
    b = org_results["Hospital B"]
    same_ledger = (
        a["channel_query_ok"]
        and b["channel_query_ok"]
        and a["height"] == b["height"]
        and a["block_hash"] == b["block_hash"]
    )

    return {
        "network": "Two-organisation Hyperledger Fabric",
        "channel": CHANNEL,
        "chaincode": CHAINCODE,
        "orderer": {"reachable": orderer_reachable},
        "organisations": org_results,
        "ledger_consistent": same_ledger,
        "read_only": True,
        "checked_at": int(time.time()),
    }


@router.get("/status")
def fabric_status(admin: User = Depends(_admin_only)):
    """Return cached, read-only health checks. Never submits a transaction."""
    now = time.monotonic()
    with _cache_lock:
        if _cache["value"] is not None and now - _cache["at"] < CACHE_SECONDS:
            return _cache["value"]

    value = _collect_status()
    with _cache_lock:
        _cache["at"] = time.monotonic()
        _cache["value"] = value
    return value
