"""Admin API for the replicated Hardhat nodes: /hardhat/status, /hardhat/blocks, /hardhat/event, /hardhat/resync."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import hardhat_mirror as hm
from models import User
from routers.admin import admin_only

router = APIRouter(prefix="/hardhat", tags=["Hardhat nodes"])


def _g(path, body=None):
    try:
        return hm.call(path, body)
    except Exception as exc:
        raise HTTPException(502, f"Hardhat gateway: {str(exc)[:160]}")


@router.get("/status")
def status(admin: User = Depends(admin_only)):
    try:
        s = hm.call("/status", timeout=5)
    except Exception as exc:
        return {"configured": False, "online": False, "hint": f"Hardhat gateway not reachable at {hm.gateway()} ({str(exc)[:80]}). "
                "Start it: cd hardhat-ledger && node multinode/cluster.js start 3 && node multinode/gateway.js", "mirror": hm.stats()}
    s["mirror"] = hm.stats()
    s["online"] = s.get("online", 0) > 0
    s["gateway"] = hm.gateway()
    return s


@router.get("/blocks")
def blocks(limit: int = 20, admin: User = Depends(admin_only)):
    return _g(f"/blocks?limit={max(1, min(limit, 100))}")


class EventIn(BaseModel):
    event_type: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    patient_id: int = 0


@router.post("/event")
def event(body: EventIn, admin: User = Depends(admin_only)):
    return _g("/event", {"event_type": body.event_type, "patient_id": body.patient_id or None, "data": {"source": "admin_dashboard", "actor": admin.username}})


@router.post("/resync")
def resync(admin: User = Depends(admin_only)):
    return _g("/resync", {})

@router.post("/diverge")
def diverge(admin: User = Depends(admin_only)):
    return _g("/diverge", {})
