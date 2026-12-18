"""Merkle proofs, block signatures and signed anchors (ideas from the Bitcoin book, ch. 1)."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import os, sys, sqlite3, hashlib, json
sys.path.insert(0, sys.argv[1]); os.environ["HEALTHCARE_SECRET_KEY"] = "m" * 40; os.environ["LEDGER_DB"] = "ledger.db"
import ledger_proof as lp
# --- pure Merkle tests: every size, every index
import random
for n in (1, 2, 3, 4, 5, 7, 8, 9, 16, 17, 33):
    hs = [hashlib.sha256(str(i).encode()).hexdigest() for i in range(n)]
    root = lp.merkle_root(hs)
    for i in range(n):
        pr = lp.merkle_proof(hs, i)
        assert lp.verify_proof(hs[i], pr, root), (n, i)
        assert len(pr) <= (n - 1).bit_length(), (n, i, len(pr))                  # about log2(n) steps
        assert not lp.verify_proof(hs[(i + 1) % n] if n > 1 else "0" * 64, pr, root) or n == 1
    assert lp.merkle_root(hs[:-1] + ["f" * 64]) != root                         # change one leaf -> new root
    if n > 1:
        bad = lp.merkle_proof(hs, 0); bad[0] = dict(bad[0], hash="0" * 64); assert not lp.verify_proof(hs[0], bad, root)
        flip = lp.merkle_proof(hs, 0); flip[0] = dict(flip[0], side="left" if flip[0]["side"] == "right" else "right"); assert not lp.verify_proof(hs[0], flip, root)
assert not lp.verify_proof("zz", [], "0" * 64) and not lp.verify_proof("a" * 64, [{"side": "up", "hash": "00"}], "0" * 64)
# leaf cannot pass as an inner node (domain separation)
a, b = hashlib.sha256(b"a").hexdigest(), hashlib.sha256(b"b").hexdigest()
two = lp.merkle_root([a, b]); fake = lp.merkle_root([hashlib.sha256(b"\x01" + lp._leaf(a) + lp._leaf(b)).hexdigest()]); assert two != fake
# --- through the real ledger
from fastapi.testclient import TestClient
import main, ledger_bridge
c = TestClient(main.app)
for i in range(6): ledger_bridge.record_event("TEST_EVENT", patient_id=1, n=i)
st = c.get("/ledger/status").json(); assert st["valid"] and st["signatures"]["bad"] == 0 and st["signatures"]["signed"] == 6 and st["signatures"]["unsigned"] == 1, st   # genesis was created before signing
m = c.get("/ledger/merkle").json(); assert m["blocks"] == 7 and len(m["root"]) == 64
for i in range(7):
    p = c.get(f"/ledger/proof/{i}").json(); assert p["root"] == m["root"]
    assert c.post("/ledger/verify-proof", json={"block_hash": p["block_hash"], "root": p["root"], "path": p["path"]}).json()["valid"]
    assert not c.post("/ledger/verify-proof", json={"block_hash": "0" * 64, "root": p["root"], "path": p["path"]}).json()["valid"]
assert c.get("/ledger/proof/7").status_code == 404 and c.get("/ledger/proof/-1").status_code == 404
assert c.post("/ledger/verify-proof", json={"block_hash": "a", "root": "b", "path": []}).status_code == 422
assert c.post("/ledger/verify-proof", json={"block_hash": "a" * 64, "root": "b" * 64, "path": [{}] * 65}).status_code == 422
# --- public key and signatures
k = c.get("/ledger/public-key").json(); assert k["algorithm"] == "Ed25519" and len(k["key_id"]) == 16
assert oct(os.stat("ledger_signing.key").st_mode & 0o777) == "0o600"
with sqlite3.connect("ledger.db") as db:
    idx, h, sig = db.execute("SELECT block_index, block_hash, signature FROM block_signatures WHERE block_index=3").fetchone()
    assert lp._verify(k["public_key"], sig, lp._block_msg(idx, h)) and not lp._verify(k["public_key"], sig, lp._block_msg(idx, "0" * 64))
    db.execute("UPDATE block_signatures SET signature=? WHERE block_index=3", (sig[:-4] + "AAAA",))
assert c.get("/ledger/status").json()["signatures"]["bad"] == 1                 # a damaged signature is reported
with sqlite3.connect("ledger.db") as db: db.execute("UPDATE block_signatures SET signature=? WHERE block_index=3", (sig,))
# --- anchors
a = c.get("/ledger/anchor").json(); assert a["height"] == 6 and a["key_id"] == k["key_id"]
assert c.post("/ledger/verify-anchor", json=a).json()["valid"]
forged = dict(a, head_hash="1" * 64); assert not c.post("/ledger/verify-anchor", json=forged).json()["valid"]
ledger_bridge.record_event("LATER", patient_id=1)                              # chain grows: old anchor still holds
assert c.post("/ledger/verify-anchor", json=a).json()["valid"]
# an admin stores anchors; others cannot
from database import SessionLocal
from models import User
from auth import hash_password
db = SessionLocal(); db.add(User(username="boss1", password=hash_password("Adminpass12345"), role="admin")); db.commit(); db.close()
tok = c.post("/auth/login", data={"username": "boss1", "password": "Adminpass12345"}).json()["access_token"]; AD = {"Authorization": "Bearer " + tok}
assert c.post("/auth/register", json={"username": "pat1", "password": "Passw0rd-long-1", "role": "patient", "agree": True}).status_code in (200, 201)
PT = {"Authorization": "Bearer " + c.post("/auth/login", data={"username": "pat1", "password": "Passw0rd-long-1"}).json()["access_token"]}
assert c.post("/admin/ledger/anchor").status_code == 401 and c.post("/admin/ledger/anchor", headers=PT).status_code == 403
sa = c.post("/admin/ledger/anchor", headers=AD).json(); assert c.get("/admin/ledger/anchors", headers=AD).json()[0]["signature"] == sa["signature"]
assert c.get("/admin/ledger/anchors", headers=PT).status_code == 403
# --- rewrite attack: rebuild the whole chain with one event changed (hashes all valid) -> old anchor must fail
import blockchain
old = ledger_bridge.get_ledger().chain
newc = blockchain.HealthcareBlockchain(difficulty=2)                          # fresh in-memory chain
for b in old[1:]:
    rec = dict(b.patient_record); 
    if rec.get("n") == 2: rec["n"] = 999
    newc.add_patient_record(rec)
ok, _ = newc.is_chain_valid(); assert ok                                      # the rebuilt chain is internally valid...
ok, why = lp.check_anchor("ledger.db", newc.chain, sa); assert not ok and "rewritten" in why or "Merkle" in why, why   # ...but the anchor catches it
ok, why = lp.check_anchor("ledger.db", newc.chain[:3], sa); assert not ok and "shorter" in why, why
print("OK")
'''
def test_ledger_proofs():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=200)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-3000:]
