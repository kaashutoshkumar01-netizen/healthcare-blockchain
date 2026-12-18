
"""Admin-managed signed-anchor witnessing between independent hospitals."""
import base64
import hashlib
import ipaddress
import math
import socket
from datetime import datetime
from urllib.parse import urlsplit

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from models import Peer, PeerAnchor, User
from routers.authentication import get_current_user
import ledger_bridge

router = APIRouter(prefix="/admin", tags=["Network"])


def admin_only(user: User = Depends(get_current_user)):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin account required")
    return user


class PeerCreate(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    url: str = Field(min_length=8, max_length=200)



def _validate_peer_destination(hostname, scheme):
    """Reject internal destinations; permit loopback HTTP only in development."""
    import os

    if hostname.lower() == "localhost":
        addresses = {"127.0.0.1", "::1"}
    else:
        try:
            addresses = {
                item[4][0]
                for item in socket.getaddrinfo(
                    hostname, None, type=socket.SOCK_STREAM
                )
            }
        except OSError:
            raise ValueError("Peer hostname cannot be resolved")

    if not addresses:
        raise ValueError("Peer hostname has no addresses")

    for address in addresses:
        ip = ipaddress.ip_address(address.split("%")[0])

        if scheme == "http":
            if os.environ.get("APP_ENV", "").lower() == "production":
                raise ValueError("HTTP is disabled in production")
            if not ip.is_loopback:
                raise ValueError("HTTP is allowed only for loopback")
        elif not ip.is_global:
            raise ValueError("HTTPS peer must resolve only to public addresses")


def validate_peer_url(value):
    try:
        parsed = urlsplit(value.strip())

        if parsed.scheme not in ("https", "http"):
            raise ValueError()
        if not parsed.hostname or parsed.username or parsed.password:
            raise ValueError()
        if parsed.query or parsed.fragment:
            raise ValueError()
        if parsed.path not in ("", "/"):
            raise ValueError()

        port = parsed.port
        if port is not None and not 1 <= port <= 65535:
            raise ValueError()

        _validate_peer_destination(parsed.hostname, parsed.scheme)

        return f"{parsed.scheme}://{parsed.netloc}"

    except Exception:
        raise HTTPException(
            status_code=422,
            detail="Peer URL must resolve to a permitted destination."
        )


def remote_get(url, path):
    try:
        parsed = urlsplit(url)
        _validate_peer_destination(parsed.hostname, parsed.scheme)

        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("Invalid peer endpoint path")

        with httpx.Client(
            timeout=httpx.Timeout(5.0, connect=3.0),
            follow_redirects=False,
            trust_env=False,
        ) as client:
            response = client.get(url.rstrip("/") + path)
            if response.is_redirect:
                raise ValueError("Redirects are not accepted")
            response.raise_for_status()
            return response.json()

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Could not securely retrieve information from the peer."
        )


def verify_public_key(info):
    try:
        if info.get("algorithm") != "Ed25519":
            return None
        raw = base64.b64decode(info["public_key"], validate=True)
        if len(raw) != 32:
            return None
        expected_id = hashlib.sha256(raw).hexdigest()[:16]
        if info.get("key_id") != expected_id:
            return None
        return raw
    except Exception:
        return None


def verify_remote_anchor(anchor, peer):
    try:
        height = anchor["height"]
        created_at = anchor["created_at"]

        if isinstance(height, bool) or not isinstance(height, int) or height < 0:
            return False
        if not isinstance(created_at, (int, float)) or not math.isfinite(created_at):
            return False

        for field in ("head_hash", "merkle_root"):
            value = anchor[field]
            if not isinstance(value, str) or len(value) != 64:
                return False
            int(value, 16)

        if anchor["key_id"] != peer.key_id:
            return False

        raw = base64.b64decode(peer.public_key, validate=True)
        signature = base64.b64decode(anchor["signature"], validate=True)

        message = (
            f"healthcare-ledger-anchor|{height}|{anchor['head_hash']}|"
            f"{anchor['merkle_root']}|{created_at}"
        ).encode()

        Ed25519PublicKey.from_public_bytes(raw).verify(signature, message)
        return True
    except (KeyError, ValueError, TypeError, InvalidSignature):
        return False


def save_anchor(db, peer, anchor):
    row = PeerAnchor(
        peer_id=peer.id,
        height=anchor["height"],
        head_hash=anchor["head_hash"],
        merkle_root=anchor["merkle_root"],
        created_at=anchor["created_at"],
        signature=anchor["signature"],
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.get("/peers")
def list_peers(
    db: Session = Depends(get_db),
    admin: User = Depends(admin_only),
):
    result = []
    for peer in db.query(Peer).order_by(Peer.id).all():
        rows = (
            db.query(PeerAnchor)
            .filter(PeerAnchor.peer_id == peer.id)
            .order_by(PeerAnchor.height.desc(), PeerAnchor.id.desc())
            .all()
        )
        result.append({
            "id": peer.id,
            "name": peer.name,
            "url": peer.url,
            "key_id": peer.key_id,
            "anchors": len(rows),
            "last_height": rows[0].height if rows else None,
        })
    return result


@router.post("/peers")
def add_peer(
    body: PeerCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_only),
):
    name = body.name.strip()
    if db.query(Peer).filter(Peer.name == name).first():
        raise HTTPException(status_code=409, detail="Peer name already exists")

    url = validate_peer_url(body.url)
    info = remote_get(url, "/ledger/public-key")
    raw = verify_public_key(info)
    if raw is None:
        raise HTTPException(status_code=422, detail="Peer supplied an invalid public key.")

    peer = Peer(
        name=name,
        url=url,
        key_id=info["key_id"],
        public_key=info["public_key"],
    )
    db.add(peer)
    db.commit()
    db.refresh(peer)

    ledger_bridge.record_event(
        "NETWORK_PEER_ADDED",
        peer_id=peer.id,
        key_id=peer.key_id,
        by_admin=admin.id,
    )

    return {
        "id": peer.id,
        "name": peer.name,
        "key_id": peer.key_id,
        "message": "Public key pinned. Confirm this key ID with the peer administrator through a separate trusted channel.",
    }


@router.post("/peers/{peer_id}/pull")
def pull_peer_anchor(
    peer_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_only),
):
    peer = db.query(Peer).filter(Peer.id == peer_id).first()
    if not peer:
        raise HTTPException(status_code=404, detail="Peer not found")

    anchor = remote_get(peer.url, "/ledger/anchor")
    if not verify_remote_anchor(anchor, peer):
        raise HTTPException(status_code=422, detail="Peer anchor signature or key is invalid.")

    row = save_anchor(db, peer, anchor)
    ledger_bridge.record_event(
        "NETWORK_ANCHOR_RECEIVED",
        peer_id=peer.id,
        height=row.height,
        by_admin=admin.id,
    )
    return {
        "status": "STORED",
        "peer_id": peer.id,
        "height": row.height,
        "head_hash": row.head_hash,
        "merkle_root": row.merkle_root,
    }


@router.post("/peers/{peer_id}/check")
def check_peer(
    peer_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_only),
):
    peer = db.query(Peer).filter(Peer.id == peer_id).first()
    if not peer:
        raise HTTPException(status_code=404, detail="Peer not found")

    current = remote_get(peer.url, "/ledger/anchor")
    if not verify_remote_anchor(current, peer):
        raise HTTPException(status_code=422, detail="Current peer anchor is invalid.")

    previous = (
        db.query(PeerAnchor)
        .filter(PeerAnchor.peer_id == peer.id)
        .order_by(PeerAnchor.height.desc(), PeerAnchor.id.desc())
        .first()
    )

    if previous is None:
        save_anchor(db, peer, current)
        return {
            "status": "BASELINED",
            "message": "First valid anchor stored. A later check can compare history against it.",
            "height": current["height"],
        }

    if current["height"] < previous.height:
        raise HTTPException(
            status_code=409,
            detail="Peer chain is shorter than its previously witnessed height.",
        )

    historical = remote_get(
        peer.url, f"/ledger/anchor-at/{previous.height}"
    )

    if not verify_remote_anchor(historical, peer):
        raise HTTPException(status_code=422, detail="Historical peer anchor is invalid.")

    matches = (
        historical["height"] == previous.height
        and historical["head_hash"] == previous.head_hash
        and historical["merkle_root"] == previous.merkle_root
    )

    if not matches:
        ledger_bridge.record_event(
            "NETWORK_ANCHOR_MISMATCH",
            peer_id=peer.id,
            height=previous.height,
            by_admin=admin.id,
        )
        return {
            "status": "MISMATCH",
            "height": previous.height,
            "message": "Peer history differs from the previously witnessed checkpoint.",
        }

    save_anchor(db, peer, current)
    ledger_bridge.record_event(
        "NETWORK_ANCHOR_VERIFIED",
        peer_id=peer.id,
        height=current["height"],
        by_admin=admin.id,
    )
    return {
        "status": "OK",
        "height": current["height"],
        "previous_witness_height": previous.height,
        "message": "Previously witnessed history matches the peer's signed checkpoint.",
    }


@router.delete("/peers/{peer_id}")
def remove_peer(
    peer_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(admin_only),
):
    peer = db.query(Peer).filter(Peer.id == peer_id).first()
    if not peer:
        raise HTTPException(status_code=404, detail="Peer not found")

    db.query(PeerAnchor).filter(PeerAnchor.peer_id == peer.id).delete(
        synchronize_session=False
    )
    db.delete(peer)
    db.commit()

    ledger_bridge.record_event(
        "NETWORK_PEER_REMOVED",
        peer_id=peer_id,
        by_admin=admin.id,
    )
    return {"status": "removed", "peer_id": peer_id}
