"""Anchor the ledger root on a (local Hardhat) chain, then let the chain verify every block's Merkle proof.

Real transactions on a real EVM, nothing mocked. Skipped when node / the Hardhat packages are not installed.
The same flow works on Sepolia: only the RPC URL and the wallet change.
"""
import os, shutil, socket, subprocess, sys, tempfile, time
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
HH = os.path.join(os.path.dirname(HERE), "hardhat-ledger")
need = shutil.which("node") and shutil.which("npx") and os.path.isdir(os.path.join(HH, "node_modules", "hardhat"))


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def py(code):
    """Run code that imports backend modules in a scratch folder (importing them creates database files)."""
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {HERE!r})\n" + code], cwd=tmp, capture_output=True,
                           text=True, env=dict(os.environ, HEALTHCARE_SECRET_KEY="k" * 40))
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout


def selector_check():
    out = subprocess.run(["node", "-e", 'const {ethers}=require("ethers");console.log(ethers.id("verifyLedgerProof(bytes32,bytes32[],bool[],bytes32)").slice(0,10),ethers.id("findBatch(bytes32)").slice(0,10))'],
                         cwd=HH, capture_output=True, text=True).stdout.split()
    assert py("import onchain; print(onchain.VERIFY_SELECTOR, onchain.FIND_SELECTOR)").split() == out, out


def test_abi_encoding_shape():
    enc = py('import onchain; print(onchain.encode_verify_call("ab"*32, [{"hash": "11"*32, "side": "left"}, {"hash": "22"*32, "side": "right"}], "cd"*32))').strip()
    h = "ab" * 32
    words = [enc[i:i + 64] for i in range(0, len(enc), 64)]
    assert words[0] == h and words[3] == "cd" * 32
    assert int(words[1], 16) == 128 and int(words[2], 16) == 7 * 32        # offsets of the two dynamic arrays
    assert int(words[4], 16) == 2 and words[5] == "11" * 32 and words[6] == "22" * 32      # siblings
    assert int(words[7], 16) == 2 and int(words[8], 16) == 1 and int(words[9], 16) == 0     # flags: left, right


@pytest.mark.skipif(not need, reason="node and hardhat-ledger/node_modules are needed")
def test_anchor_and_verify_on_chain():
    selector_check()
    hp, bp = free_port(), free_port()
    env = dict(os.environ, HEALTHCARE_SECRET_KEY="k" * 40, ONCHAIN_RPC_URL=f"http://127.0.0.1:{hp}", OFFLINE_SOLC="1")
    procs = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            setup = (f"import sys; sys.path.insert(0, {HERE!r})\nfrom database import SessionLocal, Base, engine\nimport models\n"
                     "from models import User\nfrom auth import hash_password\nBase.metadata.create_all(bind=engine)\n"
                     "db = SessionLocal(); db.add(User(username='adm1', password=hash_password('a'*12), role='admin')); db.add(User(username='doc1', password=hash_password('d'*12), role='doctor')); db.commit()\n")
            subprocess.run([sys.executable, "-c", setup], cwd=tmp, env=env, check=True)
            procs.append(subprocess.Popen(["npx", "hardhat", "node", "--port", str(hp)], cwd=HH, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            procs.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--port", str(bp), "--app-dir", HERE],
                                          cwd=tmp, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            import json, urllib.request, urllib.parse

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
                    call("/healthz"); urllib.request.urlopen(f"http://127.0.0.1:{hp}", timeout=2) if False else None
                    if json.load(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{hp}", json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []}).encode(), {"Content-Type": "application/json"}), timeout=2)):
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

            run = subprocess.run(["npx", "hardhat", "run", "scripts/anchor_ledger.js", "--network", "localhost"], cwd=HH,
                                 env=dict(env, HARDHAT_URL=f"http://127.0.0.1:{hp}", BACKEND_URL=f"http://127.0.0.1:{bp}", BACKEND_TOKEN=adm),
                                 capture_output=True, text=True, timeout=150)
            assert "ANCHORED ON-CHAIN" in run.stdout and "Saved in the backend" in run.stdout, run.stdout + run.stderr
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
