"""On-chain anchors of the ledger Merkle root (a public test network such as Sepolia, or a local Hardhat node).

  POST /ledger/onchain/anchors          admin only: save the result printed by hardhat-ledger/scripts/anchor_ledger.js
  GET  /ledger/onchain/anchors          public: list of saved anchors (tx hash, block, root, explorer link)
  GET  /ledger/onchain/verify/{index}   public: ask the chain, through ONCHAIN_RPC_URL, whether block `index` is inside an
                                        anchored root (calls the contract's verifyLedgerProof). Read-only, no key needed.
Only hashes are stored or sent; no patient data.
"""
import json
import os
import re
import time
import urllib.request

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Column, Integer, String
from sqlalchemy.orm import Session

from database import Base, engine, get_db
from models import User
from routers.authentication import get_current_user

router = APIRouter()
HEX32 = re.compile(r"^(0x)?[0-9a-fA-F]{64}$")
ADDR = re.compile(r"^0x[0-9a-fA-F]{40}$")

# First 4 bytes of keccak256 of the function signature (ethers.id(...).slice(0, 10)); test_onchain.py recomputes them.
VERIFY_SELECTOR = "0xa5b49172"      # verifyLedgerProof(bytes32,bytes32[],bool[],bytes32)
FIND_SELECTOR = "0xbde2457c"        # findBatch(bytes32)


class OnchainAnchor(Base):
    __tablename__ = "onchain_anchors"
    id = Column(Integer, primary_key=True)
    chain_id = Column(Integer, nullable=False)
    network = Column(String(40), nullable=False)
    contract = Column(String(42), nullable=False)
    tx_hash = Column(String(66), nullable=False, unique=True)
    block_number = Column(Integer, nullable=False)
    block_timestamp = Column(Integer, nullable=False)
    root = Column(String(64), nullable=False, index=True)
    blocks = Column(Integer, nullable=False)
    gas_used = Column(String(40), nullable=False, default="0")
    fee_wei = Column(String(40), nullable=False, default="0")
    explorer_url = Column(String(200))


Base.metadata.create_all(bind=engine, tables=[OnchainAnchor.__table__])


class AnchorIn(BaseModel):
    chain_id: int = Field(ge=1)
    network: str = Field(min_length=1, max_length=40)
    contract: str = Field(pattern=r"^0x[0-9a-fA-F]{40}$")
    tx_hash: str = Field(pattern=r"^0x[0-9a-fA-F]{64}$")
    block_number: int = Field(ge=0)
    block_timestamp: int = Field(ge=0)
    root: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    blocks: int = Field(ge=1)
    gas_used: str = Field(default="0", pattern=r"^\d{1,30}$")
    fee_wei: str = Field(default="0", pattern=r"^\d{1,30}$")
    explorer_url: str | None = Field(default=None, max_length=200, pattern=r"^https://[A-Za-z0-9./_-]+$")


def _row(a):
    return {c.name: getattr(a, c.name) for c in OnchainAnchor.__table__.columns}


@router.post("/ledger/onchain/anchors")
def save_anchor(body: AnchorIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role != "admin":
        raise HTTPException(403, "Only an administrator can record an on-chain anchor")
    if db.query(OnchainAnchor).filter(OnchainAnchor.tx_hash == body.tx_hash.lower()).first():
        raise HTTPException(409, "This transaction is already recorded")
    data = body.model_dump()
    data["tx_hash"], data["root"], data["contract"] = body.tx_hash.lower(), body.root.lower(), body.contract.lower()
    a = OnchainAnchor(**data)
    db.add(a); db.commit(); db.refresh(a)
    return _row(a)


@router.get("/ledger/onchain/anchors")
def list_anchors(db: Session = Depends(get_db)):
    return [_row(a) for a in db.query(OnchainAnchor).order_by(OnchainAnchor.id.desc()).limit(50)]


# ---- minimal JSON-RPC + ABI helpers (standard library only) ----

def rpc(url, method, params):
    req = urllib.request.Request(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 {"Content-Type": "application/json"})
    r = json.load(urllib.request.urlopen(req, timeout=10))
    if "error" in r:
        raise RuntimeError(r["error"].get("message", "RPC error"))
    return r["result"]


def _w(n):                                  # one 32-byte word from an int
    return format(n, "064x")


def encode_verify_call(block_hash, path, root):
    """ABI-encode verifyLedgerProof(bytes32 blockHash, bytes32[] siblings, bool[] siblingIsLeft, bytes32 root)."""
    n = len(path)
    head = [block_hash, _w(4 * 32), _w((4 + 1 + n) * 32), root]         # offsets are relative to the start of the arguments
    tail = [_w(n)] + [p["hash"] for p in path] + [_w(n)] + [_w(1 if p["side"] == "left" else 0) for p in path]
    return "".join(head + tail)


@router.get("/ledger/onchain/verify/{index}")
def verify_on_chain(index: int, db: Session = Depends(get_db)):
    """Is block `index` part of a root that is anchored on the chain? The chain itself answers (eth_call)."""
    import ledger_bridge
    url = os.environ.get("ONCHAIN_RPC_URL")
    if not url:
        raise HTTPException(503, "On-chain verification is off. Set ONCHAIN_RPC_URL (for example a Sepolia RPC URL).")
    if index < 0 or index >= ledger_bridge.merkle()["blocks"]:
        raise HTTPException(404, "No such block")
    proof = ledger_bridge.proof(index)
    anchors = db.query(OnchainAnchor).filter(OnchainAnchor.root == proof["root"]).order_by(OnchainAnchor.id.desc()).all()
    if not anchors:
        return {"index": index, "root": proof["root"], "anchored": False,
                "detail": "The current ledger root has not been anchored on-chain yet. Run anchor_ledger.js."}
    a = anchors[0]
    data = VERIFY_SELECTOR + encode_verify_call(proof["block_hash"], proof["path"], proof["root"])
    try:
        res = rpc(url, "eth_call", [{"to": a.contract, "data": data}, "latest"])
        verified = int(res, 16) == 1
        found = rpc(url, "eth_call", [{"to": a.contract, "data": FIND_SELECTOR + proof["root"]}, "latest"])
        batch_found = int(found[2:66], 16) == 1
    except Exception as e:
        raise HTTPException(502, f"Could not ask the chain: {e}")
    return {"index": index, "block_hash": proof["block_hash"], "root": proof["root"], "anchored": batch_found,
            "verified_on_chain": bool(verified and batch_found), "contract": a.contract, "chain_id": a.chain_id,
            "tx_hash": a.tx_hash, "anchor_block": a.block_number, "explorer_url": a.explorer_url, "checked_at": int(time.time())}
