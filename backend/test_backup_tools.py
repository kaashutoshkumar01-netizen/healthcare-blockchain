"""tools/backup.py (backup, encrypt, verify, damage detection) and tools/split_key.py (Shamir 2-of-3)."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.join(HERE, "..", "tools")
CODE = r'''
import os, sys, subprocess, sqlite3, json, itertools
HERE, TOOLS = sys.argv[1], sys.argv[2]
sys.path.insert(0, HERE); os.environ["HEALTHCARE_SECRET_KEY"] = "b" * 40
os.environ["DATABASE_URL"] = "sqlite:///app.db"; os.environ["LEDGER_DB"] = "ledger.db"
from fastapi.testclient import TestClient
import main, ledger_bridge
c = TestClient(main.app)
assert c.get("/healthz").json() == {"status": "ok"}
for i in range(4): ledger_bridge.record_event("T", patient_id=1, n=i)
def run(*a, env=None):
    return subprocess.run([sys.executable, os.path.join(TOOLS, "backup.py"), *a], capture_output=True, text=True, env={**os.environ, **(env or {})})
r = run("backup", "--out", "bk"); assert r.returncode == 0, r.stdout + r.stderr
d = os.path.join("bk", sorted(os.listdir("bk"))[-1]); assert os.path.exists(d + "/app.db") and os.path.exists(d + "/ledger.db") and "ledger ok: 5 blocks" in r.stdout, r.stdout
assert not os.path.exists(d + "/ledger_signing.key") and not any(f.endswith(".key") for f in os.listdir(d))      # the key is never copied
# encrypted backup
key = run("keygen").stdout.strip(); r = run("backup", "--out", "bk2", "--encrypt", env={"BACKUP_KEY": key}); assert r.returncode == 0, r.stdout + r.stderr
d2 = os.path.join("bk2", os.listdir("bk2")[0]); assert os.path.exists(d2 + "/ledger.db.enc") and not os.path.exists(d2 + "/ledger.db")
assert b"SQLite format" not in open(d2 + "/ledger.db.enc", "rb").read()
r = run("verify", d2); assert "encrypted" in r.stdout                                           # skipped without the key
assert run("verify", d2, "--decrypt", env={"BACKUP_KEY": key}).returncode == 0
assert run("verify", d2, "--decrypt", env={"BACKUP_KEY": run("keygen").stdout.strip()}).returncode != 0   # wrong key fails
# damage: change a block inside the backup copy -> checksum and chain checks both fail
with sqlite3.connect(d + "/ledger.db") as db: db.execute("UPDATE blockchain_blocks SET patient_record='{\"type\":\"EDITED\"}' WHERE block_index=2")
r = run("verify", d); assert r.returncode != 0 and "FAIL" in r.stdout and "chain invalid" in r.stdout, r.stdout
# retention
for i in range(3): run("backup", "--out", "bk3", "--keep", "2")
# --- Shamir
sys.path.insert(0, TOOLS); import split_key as sk
secret = b"kPzR5cUe1m7r8Qk0o9s2yGJ1nq3o5d8a0cVqW6w4xZs="
sh = sk.split(secret, 2, 3); assert len(sh) == 3
for pair in itertools.combinations(sh, 2): assert sk.combine(list(pair)) == secret
assert sk.combine(sh) == secret
try: out = sk.combine([sh[0]]); assert out != secret
except ValueError: pass
sh3 = sk.split(secret, 3, 5)
for trio in itertools.combinations(sh3, 3): assert sk.combine(list(trio)) == secret
try: out = sk.combine(sh3[:2]); assert out != secret
except ValueError: pass
assert sk.split(secret, 2, 3) != sh                                             # fresh randomness each time
assert sk.combine(sk.split(b"\x00\x00ab", 2, 3)[1:]) == b"\x00\x00ab"            # leading zero bytes survive
try: sk.combine([sh[0], sh[0]]); assert False
except ValueError: pass
print("OK")
'''
def test_backup_and_keys():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", CODE, HERE, TOOLS], cwd=tmp, capture_output=True, text=True, timeout=200)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-3000:]
