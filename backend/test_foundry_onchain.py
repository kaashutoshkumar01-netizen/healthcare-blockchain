"""Same on-chain proof as test_onchain.py, but with FOUNDRY (anvil + forge + cast) instead of Hardhat.

Real transactions on a real EVM (anvil). Skipped when forge/anvil/cast are not installed.
Set SOLC_PATH to a local solc 0.8.24 binary if the compiler cannot be downloaded.
"""
import json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.parse, urllib.request
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
FD = os.path.join(os.path.dirname(HERE), "foundry-ledger")
need = all(shutil.which(x) for x in ("forge", "anvil", "cast"))
ANVIL_KEY = "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"   # anvil's public default test key, local only


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


@pytest.mark.skipif(not need, reason="forge, anvil and cast are needed")
def test_foundry_anchor_and_verify_on_chain():
    ap, bp = free_port(), free_port()
    env = dict(os.environ, HEALTHCARE_SECRET_KEY="k" * 40, ONCHAIN_RPC_URL=f"http://127.0.0.1:{ap}")
    procs = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            setup = (f"import sys; sys.path.insert(0, {HERE!r})\nfrom database import SessionLocal, Base, engine\nimport models\n"
                     "from models import User\nfrom auth import hash_password\nBase.metadata.create_all(bind=engine)\n"
                     "db = SessionLocal(); db.add(User(username='adm1', password=hash_password('a'*12), role='admin')); db.add(User(username='doc1', password=hash_password('d'*12), role='doctor')); db.commit()\n")
            subprocess.run([sys.executable, "-c", setup], cwd=tmp, env=env, check=True)
            procs.append(subprocess.Popen(["anvil", "--port", str(ap)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            procs.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--port", str(bp), "--app-dir", HERE],
                                          cwd=tmp, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            def call(path, data=None, token=None, form=False, method=None):
                body = None; hdr = {}
                if data is not None:
                    body = urllib.parse.urlencode(data).encode() if form else json.dumps(data).encode()
                    hdr["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
                if token: hdr["Authorization"] = "Bearer " + token
                try:
                    return json.load(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{bp}{path}", body, hdr, method=method), timeout=30))
                except urllib.error.HTTPError as e:
                    return {"_status": e.code, **json.loads(e.read() or b"{}")}
            for _ in range(60):
                try:
                    call("/healthz")
                    if json.load(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{ap}", json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []}).encode(), {"Content-Type": "application/json"}), timeout=2)):
                        break
                except Exception:
                    time.sleep(1)
            call("/auth/register", {"username": "pat1", "password": "p" * 12, "role": "patient"})
            pt = call("/auth/login", {"username": "pat1", "password": "p" * 12}, form=True)["access_token"]
            adm = call("/auth/login", {"username": "adm1", "password": "a" * 12}, form=True)["access_token"]
            pid = call("/patients", {"name": "A", "age": 3, "gender": "F", "phone": "1"}, pt)["patient_id"]
            call("/grant-consent", {"patient_id": pid, "doctor_id": 2}, pt)
            call("/revoke-consent", {"patient_id": pid, "doctor_id": 2}, pt)
            n = call("/ledger/merkle")["blocks"]; assert n >= 3
            assert call("/ledger/onchain/verify/0").get("anchored") is False        # nothing anchored yet

            run = subprocess.run(["bash", "scripts/anchor.sh"], cwd=FD, capture_output=True, text=True, timeout=180,
                                 env=dict(os.environ, RPC_URL=f"http://127.0.0.1:{ap}", PRIVATE_KEY=ANVIL_KEY, BACKEND_URL=f"http://127.0.0.1:{bp}",
                                          BACKEND_TOKEN=adm, SOLC_PATH=os.environ.get("SOLC_PATH", "")))
            assert "ANCHORED ON-CHAIN" in run.stdout and "Saved in the backend" in run.stdout, run.stdout + run.stderr
            assert ANVIL_KEY not in run.stdout + run.stderr                      # the key is never printed
            anchors = call("/ledger/onchain/anchors"); assert len(anchors) == 1 and anchors[0]["blocks"] == n
            assert call("/ledger/onchain/anchors", {k: v for k, v in anchors[0].items() if k != "id"}, adm).get("_status") == 409   # duplicate refused
            assert call("/ledger/onchain/anchors", {k: v for k, v in anchors[0].items() if k != "id"}, pt).get("_status") == 403    # not admin

            for i in range(n):                                                     # the chain accepts every block's proof
                v = call(f"/ledger/onchain/verify/{i}")
                assert v["verified_on_chain"] is True and v["anchored"] is True, v
            call("/revoke-consent", {"patient_id": pid, "doctor_id": 2}, pt)       # ledger grows: the new root is not anchored
            v = call("/ledger/onchain/verify/0"); assert v["anchored"] is False and "verified_on_chain" not in v, v
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            try: p.wait(10)
            except Exception: p.kill()
