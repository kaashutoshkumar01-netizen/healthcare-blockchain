"""Fabric block/transaction proof: header hash matches Go's asn1 reference, block parsing, endpoint wiring (peer faked)."""
import base64, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))

CODE = r'''
import os, sys, base64, hashlib
sys.path.insert(0, sys.argv[1]); os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40
from fastapi.testclient import TestClient
import main
from routers import fabric_proof as fp
from database import SessionLocal
from models import User
from auth import hash_password

# 1. header hash == reference computed with Go's encoding/asn1 (what Fabric uses)
VEC = [(0, "", "aa", "b143c5f2fc848cd6ea5d6ec1c1475c44889d5ba06e43c8274df8ce877c3ed84c"),
       (7, "0102030405", "ff00ff", "b80f1e6573ceb2b7c891c209e16055444d8fecd6ac696f06da097fa7361c06ab"),
       (300, "", "0a", "84b358cb7050305e19c64893a086d767a022eb0807e8e2df46cc9e3b9871c32a"),
       (128, "ab", "cd", "f2b95b190145c29eeb746e131cf9b6b05632a2f981f9bf9aba51a4dc69abada9")]
for n, p, d, want in VEC:
    assert fp.block_header_hash(n, bytes.fromhex(p), bytes.fromhex(d)) == want, n

# 2. a block shaped like configtxlator's output
b64 = lambda b: base64.b64encode(b).decode()
TX1, TX2 = "a" * 64, "b" * 64
def block(n, prev, data, txs, flags):
    return {"header": {"number": str(n), "previous_hash": b64(prev), "data_hash": b64(data)},
            "data": {"data": [{"payload": {"header": {"channel_header": {"tx_id": t, "type": 3, "timestamp": "2026-12-11T01:00:00Z"}}}} for t in txs]},
            "metadata": {"metadata": ["", "", b64(bytes(flags)), ""]}}
B5 = block(5, b"\x01" * 32, b"\x02" * 32, [TX1, TX2], [0, 11])
info = fp.parse_block(B5, TX2)
assert info["transaction"]["validation"] == "MVCC_READ_CONFLICT" and info["transaction"]["index"] == 1 and info["tx_count"] == 2
assert fp.parse_block(B5, TX1)["transaction"]["validation"] == "VALID"
try: fp.parse_block(B5, "c" * 64); raise SystemExit("should be KeyError")
except KeyError: pass

# 3. endpoint with a fake peer: linked to next block / to head / broken link
h5 = fp.block_header_hash(5, b"\x01" * 32, b"\x02" * 32)
B6 = block(6, bytes.fromhex(h5), b"\x03" * 32, ["c" * 64], [0])
state = {"height": 7, "head": fp.block_header_hash(6, bytes.fromhex(h5), b"\x03" * 32)}
def fake_qscc(org, fn, arg):
    if fn == "GetBlockByTxID": return B5
    if fn == "GetBlockByNumber" and arg == "6": return B6
    raise AssertionError((fn, arg))
fp._qscc_block = fake_qscc
fp._chain_info = lambda org="Hospital A": {"channel": "healthchannel", "height": state["height"], "current_block_hash": state["head"], "previous_block_hash": h5}
c = TestClient(main.app)
c.post("/auth/register", json={"username": "pat1", "password": "p" * 12, "role": "patient"})
db = SessionLocal(); db.add(User(username="boss", password=hash_password("b" * 12), role="admin")); db.commit(); db.close()
tok = lambda u, p: {"Authorization": "Bearer " + c.post("/auth/login", data={"username": u, "password": p}).json()["access_token"]}
A, P = tok("boss", "b" * 12), tok("pat1", "p" * 12)
r = c.get("/admin/fabric/tx/" + TX1, headers=A); assert r.status_code == 200, r.text
j = r.json()
assert j["simulated"] is False and j["block_number"] == 5 and j["block_header_hash"] == h5 and j["hash_chain_verified"] is True, j
assert j["transaction"]["validation"] == "VALID"
# head case
B_HEAD = block(5, b"\x01" * 32, b"\x02" * 32, [TX1], [0]); fp._qscc_block = lambda o, f, a: B_HEAD
state.update(height=6, head=h5)
assert c.get("/admin/fabric/tx/" + TX1, headers=A).json()["hash_chain_verified"] is True
state["head"] = "00" * 32                                              # tampered / wrong head -> must say False
assert c.get("/admin/fabric/tx/" + TX1, headers=A).json()["hash_chain_verified"] is False
# validation + access control
assert c.get("/admin/fabric/tx/not-a-txid", headers=A).status_code == 400
assert c.get("/admin/fabric/tx/" + TX1, headers=P).status_code == 403
assert c.get("/admin/fabric/tx/" + TX1).status_code == 401
assert c.get("/admin/fabric/chain", headers=P).status_code == 403
# 4. no Fabric here -> honest 503, nothing invented
import importlib; importlib.reload(fp)
import pathlib; fp.PEER_BIN = pathlib.Path('/nonexistent/peer')  # a machine that has Fabric installed must still get the 503 path
assert fp.PEER_BIN.is_file() is False
try: fp._run("Hospital A", ["version"]); raise SystemExit("expected 503")
except Exception as e: assert getattr(e, "status_code", None) == 503
print("OK")
'''

def test_fabric_proof():
    with tempfile.TemporaryDirectory() as d:
        env = dict(os.environ)
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=d, capture_output=True, text=True, env=env, timeout=120)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-3000:]
