"""Read-only proof for a real Hyperledger Fabric transaction.

Given a transaction ID returned by `peer chaincode invoke`, this asks the peer's own system chaincode (qscc) for the block that
contains it, decodes the block with Fabric's `configtxlator`, and returns what a reviewer can check independently:

  * block number, position of the transaction in the block and its validation code (VALID, MVCC_READ_CONFLICT, ...)
  * the block header hash, RECOMPUTED here (SHA-256 of the ASN.1 header exactly as Fabric builds it)
  * whether the next block's previous_hash (or the channel's current head hash) equals that recomputed hash

Nothing here is simulated: if the peer, the identities or configtxlator are missing the endpoint answers 503, never invented data.
"""
import base64
import hashlib
import json
import re
import subprocess

from fastapi import APIRouter, Depends, HTTPException

from models import User
from routers.fabric_status import CHANNEL, ORGS, PEER_BIN, _admin_only, _peer_env

router = APIRouter(prefix="/admin/fabric", tags=["Fabric Proof"])

TXID_RE = re.compile(r"^[A-Fa-f0-9]{64}$")

VALIDATION = {0: "VALID", 1: "NIL_ENVELOPE", 2: "BAD_PAYLOAD", 3: "BAD_COMMON_HEADER", 4: "BAD_CREATOR_SIGNATURE",
              5: "INVALID_ENDORSER_TRANSACTION", 6: "INVALID_CONFIG_TRANSACTION", 7: "UNSUPPORTED_TX_PAYLOAD",
              8: "BAD_PROPOSAL_TXID", 9: "DUPLICATE_TXID", 10: "ENDORSEMENT_POLICY_FAILURE", 11: "MVCC_READ_CONFLICT",
              12: "PHANTOM_READ_CONFLICT", 13: "UNKNOWN_TX_TYPE", 14: "TARGET_CHAIN_NOT_FOUND", 15: "MARBLE_ALREADY_SPENT",
              254: "NOT_VALIDATED", 255: "INVALID_OTHER_REASON"}


# ---------- pure helpers (unit-tested without a Fabric network) ----------

def _der_len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _der_int(n: int) -> bytes:
    length = max(1, (n.bit_length() + 8) // 8)          # minimal two's-complement length for a non-negative number
    body = n.to_bytes(length, "big", signed=True)
    return b"\x02" + _der_len(len(body)) + body


def _der_octets(b: bytes) -> bytes:
    return b"\x04" + _der_len(len(b)) + b


def block_header_hash(number: int, previous_hash: bytes, data_hash: bytes) -> str:
    """Fabric: SHA-256 over ASN.1 DER SEQUENCE { INTEGER number, OCTET STRING previous_hash, OCTET STRING data_hash }."""
    body = _der_int(number) + _der_octets(previous_hash) + _der_octets(data_hash)
    return hashlib.sha256(b"\x30" + _der_len(len(body)) + body).hexdigest()


def _b64(s) -> bytes:
    return base64.b64decode(s or "")


def parse_block(block: dict, txid: str | None = None) -> dict:
    """Pull the facts we need out of a block decoded by `configtxlator proto_decode --type common.Block`."""
    header = block["header"]
    number = int(header["number"])
    prev, data = _b64(header.get("previous_hash")), _b64(header.get("data_hash"))
    meta = block.get("metadata", {}).get("metadata", [])
    flags = list(_b64(meta[2])) if len(meta) > 2 else []          # index 2 = TRANSACTIONS_FILTER, one byte per transaction
    txs = []
    for i, env in enumerate(block.get("data", {}).get("data", [])):
        ch = env.get("payload", {}).get("header", {}).get("channel_header", {})
        code = flags[i] if i < len(flags) else None
        txs.append({"index": i, "tx_id": ch.get("tx_id"), "type": ch.get("type"), "timestamp": ch.get("timestamp"),
                    "validation_code": code, "validation": VALIDATION.get(code, "UNKNOWN") if code is not None else None})
    out = {"block_number": number, "previous_hash": prev.hex(), "data_hash": data.hex(),
           "header_hash": block_header_hash(number, prev, data), "tx_count": len(txs)}
    if txid is not None:
        mine = next((t for t in txs if (t["tx_id"] or "").lower() == txid.lower()), None)
        if mine is None:
            raise KeyError(txid)
        out["transaction"] = mine
    return out


# ---------- talking to the real peer ----------

def _run(org_name: str, args: list[str], stdin: bytes | None = None, timeout: int = 25) -> bytes:
    if not PEER_BIN.is_file():
        raise HTTPException(503, "Fabric peer CLI is unavailable")
    try:
        r = subprocess.run([str(PEER_BIN), *args], env=_peer_env(ORGS[org_name]), input=stdin, capture_output=True,
                           timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Fabric peer timed out")
    except OSError:
        raise HTTPException(503, "Could not start Fabric peer CLI")
    if r.returncode != 0:
        raise HTTPException(502, "Fabric peer query failed (is the transaction on this channel?)")
    return r.stdout


def _decode_block(raw: bytes) -> dict:
    tool = PEER_BIN.parent / "configtxlator"
    if not tool.is_file():
        raise HTTPException(503, "configtxlator is missing next to the peer binary, so blocks cannot be decoded")
    try:
        r = subprocess.run([str(tool), "proto_decode", "--type", "common.Block"], input=raw, capture_output=True,
                           timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise HTTPException(503, "Could not run configtxlator")
    if r.returncode != 0:
        raise HTTPException(502, "Could not decode the Fabric block")
    return json.loads(r.stdout)


def _qscc_block(org_name: str, function: str, arg: str) -> dict:
    out = _run(org_name, ["chaincode", "query", "-C", CHANNEL, "-n", "qscc", "--hex",
                          "-c", json.dumps({"Args": [function, CHANNEL, arg]})])
    try:
        raw = bytes.fromhex(out.decode().strip())
    except ValueError:
        raise HTTPException(502, "Fabric peer returned an unexpected block format")
    return _decode_block(raw)


def _chain_info(org_name: str = "Hospital A") -> dict:
    out = _run(org_name, ["channel", "getinfo", "-c", CHANNEL]).decode(errors="replace")
    m = re.search(r"Blockchain info:\s*(\{.*\})", out)
    if not m:
        raise HTTPException(502, "Fabric peer returned unexpected channel info")
    info = json.loads(m.group(1))
    return {"channel": CHANNEL, "height": int(info.get("height", 0)),
            "current_block_hash": _b64(info.get("currentBlockHash")).hex(),
            "previous_block_hash": _b64(info.get("previousBlockHash")).hex()}


def build_proof(txid: str, org_name: str = "Hospital A") -> dict:
    block = parse_block(_qscc_block(org_name, "GetBlockByTxID", txid), txid)
    info = _chain_info(org_name)
    n = block["block_number"]
    if n == info["height"] - 1:
        linked, how = block["header_hash"] == info["current_block_hash"], "equals the channel's current head hash"
    else:
        nxt = parse_block(_qscc_block(org_name, "GetBlockByNumber", str(n + 1)))
        linked, how = nxt["previous_hash"] == block["header_hash"], f"equals previous_hash of block {n + 1}"
    return {"source": "hyperledger-fabric", "simulated": False, "channel": CHANNEL, "transaction_id": txid.lower(),
            "block_number": n, "block_header_hash": block["header_hash"], "block_previous_hash": block["previous_hash"],
            "block_data_hash": block["data_hash"], "transactions_in_block": block["tx_count"],
            "transaction": block["transaction"], "chain_height": info["height"],
            "hash_chain_verified": linked,
            "hash_chain_rule": f"recomputed header hash {how}",
            "queried_through": f"{org_name} peer (qscc)"}


@router.get("/chain")
def fabric_chain(admin: User = Depends(_admin_only)):
    return _chain_info()


@router.get("/tx/{txid}")
def fabric_tx_proof(txid: str, admin: User = Depends(_admin_only)):
    if not TXID_RE.match(txid):
        raise HTTPException(400, "A Fabric transaction ID is 64 hexadecimal characters")
    try:
        return build_proof(txid)
    except KeyError:
        raise HTTPException(404, "Transaction not found in the block the peer returned")
