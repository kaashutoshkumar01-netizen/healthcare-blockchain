"""Ledger proofs (ideas from Narayanan et al., Bitcoin and Cryptocurrency Technologies, Ch. 1 and 4):

1. Merkle tree over the block hashes (section 1.2): one root summarises the whole ledger; a proof of membership shows
   that one block is in it with only about log2(n) hashes.
2. Ed25519 signature on every new block (sections 1.3, 1.4): the block is provably from this server's key.
3. Signed anchor of the chain head: a small statement (height, head hash, Merkle root) that is copied OUTSIDE the server
   (email, paper, the Fabric mirror). If someone later rebuilds the whole chain, the old anchor no longer matches.

None of this changes block hashes, so existing ledgers keep working. Signatures are stored beside the blocks in their own table.
Blocks created before this feature are reported as 'unsigned' and are never signed after the fact.
Leaf and node hashes use different prefixes (0x00 / 0x01) so a leaf can never be mistaken for an inner node.
"""
import base64
import hashlib
import json
import os
import sqlite3
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


# ---------- Merkle tree ----------
def _leaf(block_hash: str) -> bytes:
    return hashlib.sha256(b"\x00" + bytes.fromhex(block_hash)).digest()


def _node(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


_cache = {}


def _levels(hashes):
    key = tuple(hashes)          # the ledger only grows, so (length, last hash) identifies it
    if _cache.get("key") == key:
        return _cache["levels"]
    levels = _build(hashes)
    _cache["key"], _cache["levels"] = key, levels
    return levels


def _build(hashes):
    level = [_leaf(h) for h in hashes]
    levels = [level]
    while len(level) > 1:
        nxt = []
        for i in range(0, len(level), 2):
            nxt.append(_node(level[i], level[i + 1]) if i + 1 < len(level) else level[i])   # odd node moves up unchanged
        level = nxt
        levels.append(level)
    return levels


def merkle_root(hashes) -> str:
    if not hashes:
        return hashlib.sha256(b"").hexdigest()
    return _levels(hashes)[-1][0].hex()


def merkle_proof(hashes, index: int):
    """List of {hash, side} steps from the leaf to the root. side is where the sibling sits ('left' or 'right')."""
    if not 0 <= index < len(hashes):
        raise IndexError("block index out of range")
    path, idx = [], index
    for level in _levels(hashes)[:-1]:
        sib = idx ^ 1
        if sib < len(level):
            path.append({"hash": level[sib].hex(), "side": "left" if sib < idx else "right"})
        idx //= 2
    return path


def verify_proof(block_hash: str, path, root: str) -> bool:
    try:
        cur = _leaf(block_hash)
        for step in path:
            sib = bytes.fromhex(step["hash"])
            if step["side"] == "left":
                cur = _node(sib, cur)
            elif step["side"] == "right":
                cur = _node(cur, sib)
            else:
                return False
        return cur.hex() == root
    except (ValueError, KeyError, TypeError):
        return False


# ---------- signing key ----------
_key = None


def _key_path(ledger_path):
    return os.path.join(os.path.dirname(os.path.abspath(ledger_path)), "ledger_signing.key")


def reset_key():
    global _key
    _key = None


def get_key(ledger_path) -> Ed25519PrivateKey:
    """From LEDGER_SIGNING_KEY (base64 of 32 bytes) if set, else a key file next to the ledger database (mode 600)."""
    global _key
    if _key is not None:
        return _key
    env = os.environ.get("LEDGER_SIGNING_KEY")
    if env:
        _key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(env))
        return _key
    p = _key_path(ledger_path)
    if os.path.exists(p):
        _key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(open(p).read().strip()))
    else:
        _key = Ed25519PrivateKey.generate()
        raw = _key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(base64.b64encode(raw).decode())
    return _key


def public_info(ledger_path):
    pub = get_key(ledger_path).public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return {"key_id": hashlib.sha256(pub).hexdigest()[:16], "algorithm": "Ed25519", "public_key": base64.b64encode(pub).decode()}


def _sign(ledger_path, message: bytes) -> str:
    return base64.b64encode(get_key(ledger_path).sign(message)).decode()


def _verify(pub_b64: str, sig_b64: str, message: bytes) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(pub_b64)).verify(base64.b64decode(sig_b64), message)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


# ---------- per-block signatures ----------
def ensure_tables(ledger_path):
    with sqlite3.connect(ledger_path) as c:
        c.execute("""CREATE TABLE IF NOT EXISTS block_signatures (
            block_index INTEGER PRIMARY KEY, block_hash TEXT NOT NULL, key_id TEXT NOT NULL, signature TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS ledger_anchors (
            id INTEGER PRIMARY KEY AUTOINCREMENT, height INTEGER NOT NULL, head_hash TEXT NOT NULL, merkle_root TEXT NOT NULL,
            created_at REAL NOT NULL, key_id TEXT NOT NULL, signature TEXT NOT NULL)""")


def _block_msg(index, block_hash):
    return f"healthcare-ledger-block|{index}|{block_hash}".encode()


def sign_block(ledger_path, block):
    ensure_tables(ledger_path)
    info = public_info(ledger_path)
    with sqlite3.connect(ledger_path) as c:
        c.execute("INSERT OR IGNORE INTO block_signatures VALUES (?,?,?,?)",
                  (block.index, block.hash, info["key_id"], _sign(ledger_path, _block_msg(block.index, block.hash))))


def signature_report(ledger_path, chain):
    ensure_tables(ledger_path)
    pub = public_info(ledger_path)["public_key"]
    with sqlite3.connect(ledger_path) as c:
        rows = {r[0]: r for r in c.execute("SELECT block_index, block_hash, key_id, signature FROM block_signatures")}
    signed = bad = 0
    for b in chain:
        r = rows.get(b.index)
        if r is None:
            continue
        if r[1] == b.hash and _verify(pub, r[3], _block_msg(b.index, b.hash)):
            signed += 1
        else:
            bad += 1
    return {"signed": signed, "unsigned": len(chain) - signed - bad, "bad": bad}


# ---------- anchors ----------
def _anchor_msg(a):
    return f"healthcare-ledger-anchor|{a['height']}|{a['head_hash']}|{a['merkle_root']}|{a['created_at']}".encode()


def make_anchor(ledger_path, chain, store=False):
    hashes = [b.hash for b in chain]
    a = {"height": len(chain) - 1, "head_hash": hashes[-1], "merkle_root": merkle_root(hashes), "created_at": round(time.time(), 3)}
    info = public_info(ledger_path)
    a["key_id"] = info["key_id"]
    a["signature"] = _sign(ledger_path, _anchor_msg(a))
    if store:
        ensure_tables(ledger_path)
        with sqlite3.connect(ledger_path) as c:
            c.execute("INSERT INTO ledger_anchors (height, head_hash, merkle_root, created_at, key_id, signature) VALUES (?,?,?,?,?,?)",
                      (a["height"], a["head_hash"], a["merkle_root"], a["created_at"], a["key_id"], a["signature"]))
    return a



def make_anchor_at_height(ledger_path, chain, height):
    """Create a signed checkpoint for a specific historical chain prefix."""
    if not isinstance(height, int) or isinstance(height, bool):
        raise ValueError("Anchor height must be an integer.")
    if not 0 <= height < len(chain):
        raise ValueError("Anchor height is outside the current chain.")

    hashes = [block.hash for block in chain[:height + 1]]
    anchor = {
        "height": height,
        "head_hash": hashes[-1],
        "merkle_root": merkle_root(hashes),
        "created_at": round(time.time(), 3),
    }
    info = public_info(ledger_path)
    anchor["key_id"] = info["key_id"]
    anchor["signature"] = _sign(ledger_path, _anchor_msg(anchor))
    return anchor


def list_anchors(ledger_path, limit=50):
    ensure_tables(ledger_path)
    with sqlite3.connect(ledger_path) as c:
        return [{"height": r[0], "head_hash": r[1], "merkle_root": r[2], "created_at": r[3], "key_id": r[4], "signature": r[5]}
                for r in c.execute("SELECT height, head_hash, merkle_root, created_at, key_id, signature FROM ledger_anchors ORDER BY id DESC LIMIT ?", (limit,))]


def check_anchor(ledger_path, chain, a):
    """Is this anchor genuine AND still part of the current chain? Returns (ok, reason)."""
    try:
        h = int(a["height"])
        msg_ok = _verify(public_info(ledger_path)["public_key"], a["signature"], _anchor_msg(a))
    except (KeyError, TypeError, ValueError):
        return False, "Anchor is malformed."
    if not msg_ok:
        return False, "Signature does not match this server's key (anchor forged or altered)."
    if not 0 <= h < len(chain):
        return False, "Chain is shorter than the anchored height (blocks were removed)."
    if chain[h].hash != a["head_hash"]:
        return False, f"Block {h} is not the anchored block: the chain was rewritten after the anchor."
    if merkle_root([b.hash for b in chain[:h + 1]]) != a["merkle_root"]:
        return False, "Merkle root of the first blocks differs from the anchor."
    return True, f"Anchor holds: the chain up to block {h} is exactly what was anchored."
