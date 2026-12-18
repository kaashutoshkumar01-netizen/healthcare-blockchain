"""Read/write client for a real Hyperledger Fabric network, used by the admin Fabric dashboard (/fabric-dashboard),
the /fabric/* API and the command line tool tools/fabric_cli.py.

It drives the official `peer` binary (same approach as fabric_mirror.py), so nothing is simulated: every answer
comes from a peer or from the chaincode. Nothing here can read a patient's medical data; it handles ids, hashes,
CIDs and event names only.

Configuration (environment). Easiest: point FABRIC_WORK at the folder used by hyperledger-fabric/native-network-2org
(it holds fabric/bin, crypto, cfg, ...). Everything can be overridden one by one:
  FABRIC_WORK, FABRIC_PEER_BIN, FABRIC_CFG_PATH, FABRIC_CHANNEL (healthchannel), FABRIC_CC (healthcare)
  FABRIC_ORDERER_ADDR (127.0.0.1:7050), FABRIC_ORDERER_CA
  FABRIC_A_ADDR / FABRIC_B_ADDR (peer addresses, default 127.0.0.1:7051 / 127.0.0.1:8051; use 17051/18051 for yours)
  FABRIC_A_TLS_CA / FABRIC_B_TLS_CA, FABRIC_A_MSP / FABRIC_B_MSP (admin MSP folders), FABRIC_A_MSPID / FABRIC_B_MSPID
  FABRIC_A_CC / FABRIC_B_CC (chaincode service addresses, only shown on the dashboard, default 127.0.0.1:9999 / :9998)
"""
import json
import os
import socket
import subprocess
import threading
import time

TIMEOUT = 40
_lock = threading.Lock()


class FabricError(Exception):
    pass


def _work():
    return os.environ.get("FABRIC_WORK", "")


def configured() -> bool:
    return bool(_work() or os.environ.get("FABRIC_A_MSP"))


def _org(key):
    """Settings of hospital 'A' or 'B'."""
    e, w = os.environ, _work()
    lower = "hospital" + key.lower()
    base = f"{w}/crypto/peerOrganizations/{lower}.example.com"
    default_addr = {"A": "127.0.0.1:7051", "B": "127.0.0.1:8051"}[key]
    default_cc = {"A": "127.0.0.1:9999", "B": "127.0.0.1:9998"}[key]
    return {
        "name": "Hospital" + key,
        "msp_id": e.get(f"FABRIC_{key}_MSPID", f"Hospital{key}MSP"),
        "addr": e.get(f"FABRIC_{key}_ADDR", default_addr),
        "tls_ca": e.get(f"FABRIC_{key}_TLS_CA", f"{base}/peers/peer0.{lower}.example.com/tls/ca.crt"),
        "msp": e.get(f"FABRIC_{key}_MSP", f"{base}/users/Admin@{lower}.example.com/msp"),
        "cc_addr": e.get(f"FABRIC_{key}_CC", default_cc),
    }


def _common():
    e, w = os.environ, _work()
    return {
        "peer_bin": e.get("FABRIC_PEER_BIN", f"{w}/fabric/bin/peer" if w else "peer"),
        "cfg": e.get("FABRIC_CFG_PATH", f"{w}/cfg"),
        "channel": e.get("FABRIC_CHANNEL", "healthchannel"),
        "cc": e.get("FABRIC_CC", "healthcare"),
        "orderer": e.get("FABRIC_ORDERER_ADDR", "127.0.0.1:7050"),
        "orderer_ca": e.get("FABRIC_ORDERER_CA", f"{w}/crypto/ordererOrganizations/example.com/orderers/orderer.example.com/tls/ca.crt"),
    }


def _env(org):
    c = _common()
    env = dict(os.environ)
    env.update({"CORE_PEER_TLS_ENABLED": "true", "CORE_PEER_LOCALMSPID": org["msp_id"], "CORE_PEER_MSPCONFIGPATH": org["msp"],
                "CORE_PEER_ADDRESS": org["addr"], "CORE_PEER_TLS_ROOTCERT_FILE": org["tls_ca"], "FABRIC_CFG_PATH": c["cfg"]})
    return env


def _run(org, args, timeout=TIMEOUT):
    c = _common()
    try:
        p = subprocess.run([c["peer_bin"]] + args, env=_env(org), capture_output=True, timeout=timeout)
    except FileNotFoundError:
        raise FabricError("Fabric `peer` binary not found (set FABRIC_WORK or FABRIC_PEER_BIN)")
    except subprocess.TimeoutExpired:
        raise FabricError("Fabric peer did not answer in time")
    return p.returncode, p.stdout, p.stderr.decode("utf-8", "replace")


def _fn(function, *args):
    return json.dumps({"function": function, "Args": [str(a) for a in args]})


def query(key, function, *args):
    """Chaincode query on one hospital's own peer, returns the parsed JSON."""
    org, c = _org(key), _common()
    rc, out, err = _run(org, ["chaincode", "query", "-C", c["channel"], "-n", c["cc"], "-c", _fn(function, *args)])
    if rc != 0:
        raise FabricError(_clean_err(err))
    text = out.decode("utf-8", "replace").strip()
    try:
        return json.loads(text) if text else None
    except ValueError:
        return text


def invoke(key, function, *args):
    """Endorsed write: both hospitals' peers sign (the policy needs both), then the orderer commits it."""
    org, c = _org(key), _common()
    a, b = _org("A"), _org("B")
    cmd = ["chaincode", "invoke", "-o", c["orderer"], "--tls", "--cafile", c["orderer_ca"], "-C", c["channel"], "-n", c["cc"],
           "--peerAddresses", a["addr"], "--tlsRootCertFiles", a["tls_ca"], "--peerAddresses", b["addr"], "--tlsRootCertFiles", b["tls_ca"],
           "--waitForEvent", "--waitForEventTimeout", "30s", "-c", _fn(function, *args)]
    rc, out, err = _run(org, cmd, timeout=60)
    text = (out.decode("utf-8", "replace") + err)
    if rc != 0 or "status:200" not in text:
        raise FabricError(_clean_err(err or text))
    payload = None
    if "payload:" in text:
        raw = text.split("payload:", 1)[1].strip()
        raw = raw[1:] if raw.startswith('"') else raw
        raw = raw.rsplit('"', 1)[0] if raw.endswith('"') or '"' in raw else raw
        try:
            payload = json.loads(raw.replace('\\"', '"'))
        except ValueError:
            payload = None
    import re
    m = re.search(r"txid \[([0-9a-f]{64})\]", text)
    return {"payload": payload, "tx_id": m.group(1) if m else (payload or {}).get("txId"), "raw_status": "status:200"}


def _clean_err(err):
    err = (err or "").strip().replace("\n", " ")
    if "message:" in err:
        err = err.split("message:", 1)[1].strip().strip('"').strip()
    return err[-400:] or "Fabric error"


def _varint(buf, i):
    n = shift = 0
    while True:
        b = buf[i]
        n |= (b & 0x7F) << shift
        i += 1
        if not b & 0x80:
            return n, i
        shift += 7


def chain_info(key):
    """qscc GetChainInfo (works across organisations): height and current block hash from that hospital's own peer."""
    import base64
    org, c = _org(key), _common()
    rc, out, err = _run(org, ["chaincode", "query", "-C", c["channel"], "-n", "qscc", "-c", json.dumps({"Args": ["GetChainInfo", c["channel"]]})])
    if rc != 0:
        raise FabricError(_clean_err(err))
    buf = out.rstrip(b"\n")
    height, cur, prev, i = 0, b"", b"", 0
    while i < len(buf):
        tag, i = _varint(buf, i)
        field, wire = tag >> 3, tag & 7
        if wire == 0:
            v, i = _varint(buf, i)
            if field == 1:
                height = v
        elif wire == 2:
            ln, i = _varint(buf, i)
            data = buf[i:i + ln]
            i += ln
            if field == 2:
                cur = data
            elif field == 3:
                prev = data
        else:
            break
    return {"height": height, "current_hash": base64.b64encode(cur).decode(), "previous_hash": base64.b64encode(prev).decode()}


def committed(key):
    """Committed chaincode definition seen by that hospital's peer: version, sequence."""
    org, c = _org(key), _common()
    rc, out, err = _run(org, ["lifecycle", "chaincode", "querycommitted", "-C", c["channel"], "-n", c["cc"]])
    text = out.decode("utf-8", "replace")
    if rc != 0:
        return {"committed": False, "version": None, "sequence": None}
    ver = seq = None
    for part in text.replace("\n", ",").split(","):
        part = part.strip()
        if part.startswith("Version:"):
            ver = part.split(":", 1)[1].strip()
        if part.startswith("Sequence:"):
            seq = part.split(":", 1)[1].strip()
    return {"committed": True, "version": ver, "sequence": seq}


def _tcp(addr, timeout=1.5):
    host, _, port = addr.rpartition(":")
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def org_status(key):
    org = _org(key)
    st = {"org": org["name"], "msp_id": org["msp_id"], "peer": org["addr"], "chaincode_service": org["cc_addr"],
          "peer_online": _tcp(org["addr"]), "chaincode_online": _tcp(org["cc_addr"]),
          "channel_query": "FAILED", "height": None, "block_hash": None, "version": None, "sequence": None, "committed": False, "error": None}
    if not st["peer_online"]:
        st["error"] = "peer not reachable"
        return st
    try:
        ci = chain_info(key)
        st.update(channel_query="SUCCESS", height=ci["height"], block_hash=ci["current_hash"])
        st.update({k: v for k, v in committed(key).items()})
    except FabricError as exc:
        st["error"] = str(exc)
    return st


def network_status():
    c = _common()
    a, b = org_status("A"), org_status("B")
    orderer_online = _tcp(c["orderer"])
    matched = a["height"] is not None and a["height"] == b["height"] and a["block_hash"] == b["block_hash"]
    return {
        "source": "Hyperledger Fabric", "channel": c["channel"], "chaincode": c["cc"],
        "orderer": {"addr": c["orderer"], "online": orderer_online},
        "orgs": [a, b],
        "ledger_consistency": "MATCHED" if matched else ("DIFFERENT" if a["height"] is not None and b["height"] is not None else "UNKNOWN"),
        "connected": bool(a["peer_online"] and b["peer_online"] and orderer_online),
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }


def events(event_type=""):
    data = query("A", "GetEvents", event_type) or []
    data.sort(key=lambda e: e.get("timestamp", ""), reverse=False)
    return data


def submit_audit(actor, description):
    payload = {"source": "admin_dashboard", "actor": actor, "description": description[:200]}
    r = invoke("A", "RecordEvent", "DASHBOARD_AUDIT", json.dumps(payload, sort_keys=True))
    p = r.get("payload") or {}
    return {"success": True, "transaction_id": p.get("txId"), "function": "RecordEvent", "channel": _common()["channel"],
            "chaincode": _common()["cc"], "endorsing_peers": [_org("A")["addr"], _org("B")["addr"]],
            "message": "Fabric accepted the invoke and the CLI completed its event wait.", "_chaincode_payload": p}


def consent(patient_id):
    return {"source": "Hyperledger Fabric", "patient_id": str(patient_id), "consent": query("A", "GetConsent", patient_id),
            "patient_identity_required_for_changes": True}


def audit(patient_id):
    rows = query("A", "GetAuditLog", patient_id) or []
    rows.sort(key=lambda r: r.get("timestamp", ""), reverse=True)
    return {"source": "Hyperledger Fabric", "patient_id": str(patient_id), "audit": rows}


def cross_hospital_request(patient_id, record_id, from_org="B"):
    """Hospital B asks to read a record: the chaincode checks the patient's on-chain consent and writes the audit entry."""
    org = _org(from_org)
    r = invoke(from_org, "RequestCrossBorderAccess", patient_id, org["name"], record_id)
    p = r.get("payload") or {}
    return {"transaction": "COMMITTED", "transaction_id": r.get("tx_id"), "hospital": org["msp_id"], "patient_id": str(patient_id), "record_id": record_id,
            "allowed": bool(p.get("allowed")), "cid": p.get("cid"), "hash": p.get("hash"), "consent_version": p.get("consentVersion"),
            "reason": p.get("reason"),
            "message": "Access granted by the current on-chain patient consent." if p.get("allowed") else "Access denied by the chaincode (still recorded on the ledger)."}


def create_record(patient_id, record_id, cid, sha256_hex):
    r = invoke("A", "CreateMedicalRecord", patient_id, record_id, cid, "sha256:" + sha256_hex)
    return dict(r.get("payload") or {}, txId=r.get("tx_id"))


def register_patient(patient_id, hospitals_json="[]"):
    return invoke("A", "RegisterPatient", patient_id, hospitals_json)


def tx_id_of(payload):
    return (payload or {}).get("txId")
