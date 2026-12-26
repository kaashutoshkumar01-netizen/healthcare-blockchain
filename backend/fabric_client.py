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
More than two hospitals / several orderer nodes (hyperledger-fabric/native-network-multiorg): also set
  FABRIC_NORGS (e.g. 5), FABRIC_NORDERERS (e.g. 3), FABRIC_POLICY_K (hospitals that must sign a write, default a majority). See fabric_topology.py.
"""
import json
import os
import re
import socket
import subprocess
import threading
import time

import fabric_topology

TIMEOUT = 40
_lock = threading.Lock()


class FabricError(Exception):
    pass


def _work():
    return os.environ.get("FABRIC_WORK", "")


def configured() -> bool:
    return bool(_work() or os.environ.get("FABRIC_A_MSP"))


def _org(key):
    """Settings of hospital 'A', 'B' ... (up to 'H')."""
    e, w = os.environ, _work()
    lower = "hospital" + key.lower()
    base = f"{w}/crypto/peerOrganizations/{lower}.example.com"
    i = fabric_topology.LETTERS.index(key.upper())
    default_addr, default_cc = f"127.0.0.1:{7051 + 1000 * i}", f"127.0.0.1:{9999 - i}"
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


def _orgs_all():
    n, _, _ = fabric_topology.counts()
    return [fabric_topology.LETTERS[i] for i in range(n)]


def _signers(prefer):
    """Letters of the hospitals whose peers sign a write: both A and B by default, else K reachable ones out of N."""
    keys = _orgs_all()
    n, _, k = fabric_topology.counts()
    if fabric_topology.multiorg_work() is None:
        return keys[:2]
    keys.sort(key=lambda x: (x != prefer.upper(),))
    up = [x for x in keys if _tcp(_org(x)["addr"])]
    chosen = up[:k]
    return chosen if len(chosen) == k else (chosen + [x for x in keys if x not in chosen])[:k]


def invoke(key, function, *args):
    """Endorsed write: the required number of hospitals' peers sign (both A and B by default), then an orderer commits it."""
    org, c = _org(key), _common()
    signers = [_org(x) for x in _signers(key)]
    orderer, ca = c["orderer"], c["orderer_ca"]
    if fabric_topology.multiorg_work() is not None:
        node = fabric_topology.pick_orderer()       # first orderer node that is up: one failed orderer does not stop writes
        orderer, ca = node["address"], str(node["ca"])
    cmd = ["chaincode", "invoke", "-o", orderer, "--tls", "--cafile", ca, "-C", c["channel"], "-n", c["cc"]]
    for o in signers:
        cmd += ["--peerAddresses", o["addr"], "--tlsRootCertFiles", o["tls_ca"]]
    cmd += ["--waitForEvent", "--waitForEventTimeout", "30s", "-c", _fn(function, *args)]
    rc, out, err = _run(org, cmd, timeout=60)
    text = (out.decode("utf-8", "replace") + err)
    if rc != 0 or "status:200" not in text:   # rc != 0 also covers an orderer or endorsement error that quotes a proposal response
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
    keys = _orgs_all()
    orgs = [org_status(x) for x in keys]
    nodes = [{"name": n["name"], "addr": n["address"], "online": _tcp(n["address"].replace("localhost", "127.0.0.1"))} for n in fabric_topology.orderers()]
    if len(nodes) == 1:
        nodes[0]["addr"] = c["orderer"]; nodes[0]["online"] = _tcp(c["orderer"])
    up = sum(1 for n in nodes if n["online"])
    quorum = len(nodes) // 2 + 1
    orderer_online = up >= quorum
    heights = {(o["height"], o["block_hash"]) for o in orgs if o["height"] is not None}
    known = sum(1 for o in orgs if o["height"] is not None)
    matched = known == len(orgs) and len(heights) == 1
    _, _, k = fabric_topology.counts()
    peers_up = sum(1 for o in orgs if o["peer_online"])
    return {
        "source": "Hyperledger Fabric", "channel": c["channel"], "chaincode": c["cc"],
        "orderer": {"addr": nodes[0]["addr"], "online": orderer_online, "nodes": nodes, "nodes_up": up, "nodes_total": len(nodes), "quorum_needed": quorum},
        "orgs": orgs,
        "endorsement": {"hospitals_total": len(orgs), "hospitals_up": peers_up, "needed_per_write": k},
        "ledger_consistency": "MATCHED" if matched else ("DIFFERENT" if len(heights) > 1 else "UNKNOWN"),
        "connected": bool(peers_up >= k and orderer_online),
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
            "chaincode": _common()["cc"], "endorsing_peers": [_org(x)["addr"] for x in _signers("A")],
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


def create_record(patient_id, record_id, cid, sha256_hex, from_org="A"):
    r = invoke(from_org, "CreateMedicalRecord", patient_id, record_id, cid, "sha256:" + sha256_hex)
    return dict(r.get("payload") or {}, txId=r.get("tx_id"))


def register_patient(patient_id, hospitals_json="[]", home_org="A"):
    return invoke(home_org, "RegisterPatient", patient_id, hospitals_json)


def tx_id_of(payload):
    return (payload or {}).get("txId")
