"""Persistent at-least-once delivery queue for Fabric and Hardhat mirrors."""
import importlib, json, logging, os, sqlite3, threading, time, uuid
from pathlib import Path
from contextlib import contextmanager
log = logging.getLogger("durable_outbox")
_lock = threading.RLock(); _active = set(); _worker = None; _stop = False

def _dbpath():
    p = os.environ.get("DURABLE_OUTBOX_DB")
    if p: return p
    ledger = os.environ.get("LEDGER_DB", "ledger.db")
    return ledger + ".outbox.sqlite3"

@contextmanager
def _connect():
    p = _dbpath(); Path(p).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(p, timeout=20)
    try:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("""CREATE TABLE IF NOT EXISTS mirror_outbox(
          event_id TEXT PRIMARY KEY, event_json TEXT NOT NULL,
          fabric_status TEXT NOT NULL, hardhat_status TEXT NOT NULL,
          fabric_attempts INTEGER NOT NULL DEFAULT 0, hardhat_attempts INTEGER NOT NULL DEFAULT 0,
          fabric_next REAL NOT NULL DEFAULT 0, hardhat_next REAL NOT NULL DEFAULT 0,
          fabric_error TEXT, hardhat_error TEXT, created REAL NOT NULL, updated REAL NOT NULL)""")
        c.commit()
        try: os.chmod(p, 0o600)
        except OSError: pass
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()

def _enabled(target):
    try: return bool(getattr(importlib.import_module(target + "_mirror"), "enabled")())
    except Exception: return False

def enqueue(event, targets=None):
    """Durably store before a mirror worker can receive the event. Returns stable event id."""
    if not isinstance(event, dict): raise TypeError("event must be a dictionary")
    targets = tuple(targets) if targets is not None else ("fabric", "hardhat")
    targets = set(targets)
    if not targets.intersection({"fabric", "hardhat"}): return None
    states = {t: ("pending" if t in targets and _enabled(t) else "disabled") for t in ("fabric", "hardhat")}
    if states["fabric"] == states["hardhat"] == "disabled": return None
    eid = uuid.uuid4().hex; now = time.time()
    payload = json.dumps(event, sort_keys=True, separators=(",", ":"), default=str)
    with _connect() as c:
        c.execute("INSERT INTO mirror_outbox(event_id,event_json,fabric_status,hardhat_status,created,updated) VALUES(?,?,?,?,?,?)",
                  (eid,payload,states["fabric"],states["hardhat"],now,now))
    start(); return eid

def _rows():
    with _connect() as c:
        return c.execute("SELECT event_id,event_json,fabric_status,hardhat_status,fabric_attempts,hardhat_attempts,fabric_next,hardhat_next FROM mirror_outbox WHERE (fabric_status='pending' AND fabric_next<=?) OR (hardhat_status='pending' AND hardhat_next<=?) ORDER BY created LIMIT 25",(time.time(),time.time())).fetchall()

def _set(eid,target,status,attempts=None,next_at=None,error=None):
    with _connect() as c:
        if attempts is None:
            c.execute(f"UPDATE mirror_outbox SET {target}_status=?,{target}_error=?,updated=? WHERE event_id=?",(status,(error or "")[:500],time.time(),eid))
        else:
            c.execute(f"UPDATE mirror_outbox SET {target}_status=?,{target}_attempts=?,{target}_next=?,{target}_error=?,updated=? WHERE event_id=?",
                      (status,attempts,next_at,(error or "")[:500],time.time(),eid))

def _deliver(row,target):
    eid,payload,_,_,attempts,_,_,_=row
    if target == "hardhat": attempts=row[5]
    module=importlib.import_module(target+"_mirror"); event=json.loads(payload)
    before=module.stats(); accepted=module.submit(event)
    if accepted is False:
        _set(eid,target,"pending",attempts+1,time.time()+min(3600,15*(2**min(attempts,8))),"mirror rejected or disabled")
        return
    waiter=getattr(module,"_wait_queue_idle",None) or module.wait_idle
    if not waiter(90):
        _set(eid,target,"pending",attempts+1,time.time()+min(3600,15*(2**min(attempts,8))),"mirror queue timeout")
        return
    after=module.stats(); ok=after.get("sent",0)>before.get("sent",0)
    failed=after.get("failed",0)>before.get("failed",0)
    if ok:
        _set(eid,target,"sent")
    else:
        err="mirror delivery failed" if failed else "mirror did not confirm delivery"
        _set(eid,target,"pending",attempts+1,time.time()+min(3600,15*(2**min(attempts,8))),err)

def _run():
    while not _stop:
        try:
            rows=_rows()
            for row in rows:
                eid=row[0]
                for target,idx in (("fabric",2),("hardhat",3)):
                    if row[idx] != "pending" or row[6 if target=="fabric" else 7] > time.time(): continue
                    with _lock: _active.add((eid,target))
                    try: _deliver(row,target)
                    except Exception as exc:
                        attempts=row[4] if target=="fabric" else row[5]
                        _set(eid,target,"pending",attempts+1,time.time()+min(3600,15*(2**min(attempts,8))),repr(exc))
                        log.exception("outbox delivery failed for %s",target)
                    finally:
                        with _lock: _active.discard((eid,target))
        except Exception: log.exception("outbox worker loop failed")
        time.sleep(0.25)

def start():
    global _worker
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker=threading.Thread(target=_run,daemon=True,name="durable-mirror-outbox"); _worker.start()

def wait_target_idle(target,timeout=120):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        with _lock: active=any(t==target for _,t in _active)
        with _connect() as c:
            due=c.execute(f"SELECT COUNT(*) FROM mirror_outbox WHERE {target}_status='pending' AND {target}_next<=?",(time.time(),)).fetchone()[0]
        if not active and not due: return True
        time.sleep(0.05)
    return False

def status():
    with _connect() as c:
        out={}
        for target in ("fabric","hardhat"):
            rows=c.execute(f"SELECT {target}_status,COUNT(*) FROM mirror_outbox GROUP BY {target}_status").fetchall()
            out[target]={k:v for k,v in rows}
    return out

start()
