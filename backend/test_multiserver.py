"""Three real backend processes share one database and act as one system (what a load balancer sees).

Checks: a token from one server works on the others, a replayed nonce is refused on ANOTHER server, two servers hit at the same
moment with the same nonce / Idempotency-Key run the action once, the write limit is shared, every server shows up in the
cluster list, and when one server is killed the others keep serving.
"""
import concurrent.futures as cf
import os, subprocess, sys, tempfile, time, uuid
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("HEALTHCARE_SECRET_KEY", "k" * 40)
PORTS = [18801, 18802, 18803]
# MULTISERVER_DB=postgresql://user@host:port/db  -> run the same checks on PostgreSQL (servers on different machines need it); default: a shared SQLite file
PG = os.environ.get("MULTISERVER_DB", "").replace("postgresql://", "postgresql+psycopg2://")


def _start(tmp, port, name):
    env = {**os.environ, "HEALTHCARE_SECRET_KEY": "k" * 40, "DATABASE_URL": PG or f"sqlite:///{tmp}/shared.db", "LEDGER_DB": f"{tmp}/ledger.db",
           "RATELIMIT_DB": f"{tmp}/ratelimit.db", "SERVER_ID": name, "SERVER_HEARTBEAT_SECONDS": "1", "SHARED_RATE_LIMIT": "1",
           "WRITE_LIMIT_PER_MINUTE": "30", "HARDHAT_MIRROR": "0", "PATIENT_RECORD_HMAC_KEY_FILE": f"{tmp}/hmac.key"}
    return subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--port", str(port), "--log-level", "warning"], cwd=HERE, env=env,
                            stdout=open(f"{tmp}/{name}.log", "w"), stderr=subprocess.STDOUT)


def _wait(port):
    for _ in range(80):
        try:
            if requests.get(f"http://127.0.0.1:{port}/healthz", timeout=2).status_code == 200:
                return
        except Exception:
            pass
        time.sleep(0.5)
    raise AssertionError(f"server on {port} did not start")


def test_three_servers_one_system():
    with tempfile.TemporaryDirectory() as tmp:
        with open(f"{tmp}/hmac.key", "wb") as f:
            f.write(os.urandom(32))               # the patient-record key: exactly 32 raw bytes, mode 600
        os.chmod(f"{tmp}/hmac.key", 0o600)
        if PG:
            from sqlalchemy import create_engine as _ce, text as _t
            with _ce(PG).begin() as c:
                c.execute(_t("DROP SCHEMA public CASCADE")); c.execute(_t("CREATE SCHEMA public"))
        procs = [_start(tmp, PORTS[0], "srv1")]
        _wait(PORTS[0])                                   # the first one creates the tables, the others join
        procs += [_start(tmp, p, f"srv{i + 2}") for i, p in enumerate(PORTS[1:])]
        try:
            for p in PORTS[1:]:
                _wait(p)
            U = [f"http://127.0.0.1:{p}" for p in PORTS]
            # 1. register on server 1, the token works on servers 2 and 3 (stateless JWT)
            assert requests.post(U[0] + "/auth/register", json={"username": "ms_pat", "password": "p" * 12, "role": "patient"}).status_code in (200, 201)
            tok = requests.post(U[0] + "/auth/login", data={"username": "ms_pat", "password": "p" * 12}).json()["access_token"]
            H = {"Authorization": "Bearer " + tok}
            for u in U:
                assert requests.get(u + "/my-consents", headers=H).status_code == 200
            pr = requests.post(U[1] + "/patients", json={"name": "A", "age": 3, "gender": "F", "phone": "1"}, headers=H); assert pr.status_code == 200, pr.text; pid = pr.json()["patient_id"]
            # a doctor row is needed as consent target: create through the database that all servers share
            sys.path.insert(0, HERE)
            from sqlalchemy import create_engine, text
            from auth import hash_password
            eng = create_engine(PG or f"sqlite:///{tmp}/shared.db")
            with eng.begin() as c:
                c.execute(text("INSERT INTO users (username, password, role) VALUES ('ms_doc', :p, 'doctor')"), {"p": hash_password("d" * 12)})
                did = c.execute(text("SELECT id FROM users WHERE username='ms_doc'")).scalar()
            body = {"patient_id": pid, "doctor_id": did}
            def blocks(u): return len(requests.get(u + "/ledger/blocks", timeout=10).json())
            b0 = blocks(U[0])
            # 2. replay: nonce used on server 1 is refused on server 2 and 3; the ledger got ONE block, visible on every server
            n = {"X-Request-Nonce": uuid.uuid4().hex, "X-Timestamp": str(int(time.time()))}
            assert requests.post(U[0] + "/grant-consent", json=body, headers={**H, **n}).status_code == 200
            assert requests.post(U[1] + "/grant-consent", json=body, headers={**H, **n}).status_code == 409
            assert requests.post(U[2] + "/grant-consent", json=body, headers={**H, **n}).status_code == 409
            assert {blocks(u) for u in U} == {b0 + 1}
            # 3. idempotency across servers: same key to server 2 then 3 -> the stored answer, no second block
            k = uuid.uuid4().hex
            r1 = requests.post(U[1] + "/revoke-consent", json=body, headers={**H, "Idempotency-Key": k})
            r2 = requests.post(U[2] + "/revoke-consent", json=body, headers={**H, "Idempotency-Key": k})
            assert r1.status_code == r2.status_code == 200 and r2.headers.get("Idempotent-Replay") == "true" and r1.json() == r2.json()
            assert {blocks(u) for u in U} == {b0 + 2}
            # 4. the SAME nonce sent to all three servers at the same moment: exactly one wins
            n = {"X-Request-Nonce": uuid.uuid4().hex, "X-Timestamp": str(int(time.time()))}
            with cf.ThreadPoolExecutor(6) as ex:
                codes = sorted(f.result().status_code for f in [ex.submit(requests.post, U[i % 3] + "/grant-consent", json=body, headers={**H, **n}) for i in range(6)])
            assert codes.count(200) == 1 and codes.count(409) == 5, codes
            # 5. the SAME Idempotency-Key at the same moment: the action runs once
            k = uuid.uuid4().hex; before = blocks(U[0])
            with cf.ThreadPoolExecutor(6) as ex:
                rs = [f.result() for f in [ex.submit(requests.post, U[i % 3] + "/revoke-consent", json=body, headers={**H, "Idempotency-Key": k}) for i in range(6)]]
            assert blocks(U[0]) == before + 1, "the action ran more than once"
            assert all(r.status_code in (200, 409) for r in rs) and any(r.status_code == 200 for r in rs), [r.status_code for r in rs]
            # 6. write limit is shared: 30/min in total, not 30 per server
            tok2 = None
            requests.post(U[0] + "/auth/register", json={"username": "ms_pat2", "password": "q" * 12, "role": "patient"})
            tok2 = requests.post(U[0] + "/auth/login", data={"username": "ms_pat2", "password": "q" * 12}).json()["access_token"]
            H2 = {"Authorization": "Bearer " + tok2}
            codes = [requests.post(U[i % 3] + "/patients", json={"name": "B", "age": 4, "gender": "M", "phone": "2"}, headers=H2).status_code for i in range(45)]
            assert codes.count(429) >= 12 and codes.count(429) <= 16, f"limit not shared between servers: {codes.count(429)} refused of 45"
            # 7. every server is in the cluster list (admin only)
            with eng.begin() as c:
                c.execute(text("INSERT INTO users (username, password, role) VALUES ('ms_admin', :p, 'admin')"), {"p": hash_password("a" * 12)})
            at = requests.post(U[0] + "/auth/login", data={"username": "ms_admin", "password": "a" * 12}).json()["access_token"]
            AH = {"Authorization": "Bearer " + at}
            assert requests.get(U[0] + "/admin/cluster", headers=H).status_code == 403
            cl = requests.get(U[1] + "/admin/cluster", headers=AH).json()
            assert cl["database"].startswith("PostgreSQL" if PG else "SQLite"), cl
            assert cl["servers_alive"] == 3 and {s["server_id"] for s in cl["servers"]} == {"srv1", "srv2", "srv3"}, cl
            assert requests.get(U[2] + "/healthz").headers.get("X-Served-By") == "srv3"
            # 8. kill server 2: the others keep serving, and the list shows it gone
            procs[1].terminate(); procs[1].wait(10); time.sleep(6)
            assert requests.get(U[0] + "/my-consents", headers=H).status_code == 200 and requests.get(U[2] + "/my-consents", headers=H).status_code == 200
            cl = requests.get(U[0] + "/admin/cluster", headers=AH).json()
            assert cl["servers_alive"] == 2, cl
        finally:
            for p in procs:
                p.terminate()
            for p in procs:
                try:
                    p.wait(10)
                except Exception:
                    p.kill()


def test_two_chain_objects_share_one_ledger_file():
    """Two processes' chain objects on the same file: blocks never collide and both see all of them."""
    import threading
    sys.path.insert(0, HERE)
    from blockchain import HealthcareBlockchain
    with tempfile.TemporaryDirectory() as tmp:
        path = f"{tmp}/l.db"
        import sqlite3
        sqlite3.connect(path).execute("CREATE TABLE blockchain_blocks (id INTEGER PRIMARY KEY AUTOINCREMENT, block_index INTEGER NOT NULL UNIQUE, timestamp REAL NOT NULL, patient_record TEXT NOT NULL, previous_hash TEXT NOT NULL, nonce INTEGER NOT NULL, block_hash TEXT NOT NULL)").connection.commit()
        a, b = HealthcareBlockchain(difficulty=2, db_path=path), HealthcareBlockchain(difficulty=2, db_path=path)
        def work(chain, tag):
            for i in range(15):
                chain.add_patient_record({"who": tag, "n": i})
        ts = [threading.Thread(target=work, args=(a, "a")), threading.Thread(target=work, args=(b, "b"))]
        [t.start() for t in ts]; [t.join() for t in ts]
        assert len(a.chain) == len(b.chain) == 31
        assert [x.hash for x in a.chain] == [x.hash for x in b.chain]
        assert a.is_chain_valid()[0] and b.is_chain_valid()[0]
