"""Which backend servers are running (for several servers behind a load balancer).

Every server writes a heartbeat row into the shared database every few seconds. GET /admin/cluster (admin only) lists them, and each
response carries X-Served-By so you can see which server answered. Nothing here handles patient data.
"""
import os
import socket
import threading
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Column, Float, Integer, String

from database import Base, SessionLocal, engine
from models import User
from routers.authentication import get_current_user

HEARTBEAT_SECONDS = int(os.environ.get("SERVER_HEARTBEAT_SECONDS", "5"))
ALIVE_WITHIN = 3 * HEARTBEAT_SECONDS + 2
FORGET_SECONDS = int(os.environ.get("SERVER_FORGET_SECONDS", "3600"))
SERVER_ID = os.environ.get("SERVER_ID") or f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:4]}"
STARTED = time.time()


class ServerInstance(Base):
    __tablename__ = "server_instances"
    server_id = Column(String, primary_key=True)
    host = Column(String)
    pid = Column(Integer)
    started_at = Column(Float)
    last_seen = Column(Float, index=True)


Base.metadata.create_all(bind=engine, tables=[ServerInstance.__table__])
router = APIRouter(prefix="/admin", tags=["cluster"])


def beat():
    db = SessionLocal()
    try:
        row = db.get(ServerInstance, SERVER_ID)
        now = time.time()
        if row is None:
            db.add(ServerInstance(server_id=SERVER_ID, host=socket.gethostname(), pid=os.getpid(), started_at=STARTED, last_seen=now))
        else:
            row.host = socket.gethostname()
            row.pid = os.getpid()
            row.started_at = STARTED
            row.last_seen = now
        db.query(ServerInstance).filter(ServerInstance.last_seen < now - FORGET_SECONDS).delete()   # forget servers gone for a while (heartbeat rows only)
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


def start():
    beat()
    def loop():
        while True:
            time.sleep(HEARTBEAT_SECONDS)
            beat()
    threading.Thread(target=loop, daemon=True, name="server-heartbeat").start()


@router.get("/cluster")
def cluster(user: User = Depends(get_current_user)):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin account required")
    now = time.time()
    db = SessionLocal()
    try:
        rows = db.query(ServerInstance).order_by(ServerInstance.started_at).all()
        servers = [{"server_id": r.server_id, "host": r.host, "pid": r.pid, "alive": now - (r.last_seen or 0) <= ALIVE_WITHIN,
                    "seconds_since_heartbeat": round(now - (r.last_seen or 0), 1), "uptime_seconds": int((r.last_seen or 0) - (r.started_at or 0))} for r in rows]
    finally:
        db.close()
    alive = sum(1 for s in servers if s["alive"])
    return {"served_by": SERVER_ID, "servers_alive": alive, "servers_total": len(servers), "servers": servers,
            "database": "PostgreSQL" if not str(engine.url).startswith("sqlite") else "SQLite (shared file, one machine)"}
