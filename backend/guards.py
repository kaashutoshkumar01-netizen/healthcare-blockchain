"""Guards for write requests: replay protection, idempotency and per-user rate limit.

One small module, wired in main.py as a single middleware. Each rule can be read on its own:

  rate limit   every POST/PUT/PATCH/DELETE by one signed-in user: at most WRITE_LIMIT per minute (HTTP 429 + Retry-After).
  replay       a request to a SENSITIVE path carries X-Request-Nonce and X-Timestamp. A timestamp more than 5 minutes
               away from the server clock, or a nonce already seen for that user, is refused (HTTP 400 / 409).
               Headers are optional unless REPLAY_STRICT=1 (then missing headers are refused as well).
  idempotency  a request with an Idempotency-Key repeats safely: the first response is stored and returned again
               (header Idempotent-Replay: true) instead of running the action twice. The same key on another
               path or with another body is refused (HTTP 422). A second identical request that arrives while the first
               is still running gets HTTP 409 ("in progress").

Several backend servers: nonces and idempotency keys live in the shared database, and a UNIQUE constraint makes "first
one wins" atomic even when two servers receive the same request at the same moment. The write rate limit is per process
by default; with SHARED_RATE_LIMIT=1 (switched on automatically for PostgreSQL) it is counted in the shared database, so
three servers together still allow WRITE_LIMIT_PER_MINUTE per user, not three times as many.

Everything is keyed by a hash of the bearer token, so users never see each other's keys. Rows live in the normal database
and old rows are purged on the way (nonces after 10 minutes, idempotency records after 24 hours).
"""
import hashlib
import os
import threading
import time
from collections import defaultdict, deque

from fastapi.responses import JSONResponse
from sqlalchemy import Column, Float, Integer, LargeBinary, String, UniqueConstraint, update
from sqlalchemy.exc import IntegrityError
from starlette.requests import Request

from database import Base, SessionLocal, engine

WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")
SENSITIVE_PATHS = ("/grant-consent", "/revoke-consent", "/emergency-access")
# Paths with their own stricter limits or no signed-in user: left to their own code.
SKIP_PREFIXES = ("/auth/", "/contact", "/fabric/", "/hardhat/")
CLOCK_SKEW_SECONDS = 300
NONCE_TTL_SECONDS = 600
IDEMPOTENCY_TTL_SECONDS = 24 * 3600
MAX_KEY_LENGTH = 128


def _int_env(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


class SeenNonce(Base):
    __tablename__ = "guard_seen_nonces"
    __table_args__ = (UniqueConstraint("who", "nonce", name="uq_guard_nonce"),)
    id = Column(Integer, primary_key=True)
    who = Column(String, index=True, nullable=False)
    nonce = Column(String, nullable=False)
    seen_at = Column(Float, nullable=False)


class IdempotencyRecord(Base):
    __tablename__ = "guard_idempotency"
    __table_args__ = (UniqueConstraint("who", "key", name="uq_guard_idem"),)
    id = Column(Integer, primary_key=True)
    who = Column(String, index=True, nullable=False)
    key = Column(String, nullable=False)
    fingerprint = Column(String, nullable=False)      # method + path + body hash
    status_code = Column(Integer, nullable=False)
    body = Column(LargeBinary, nullable=False)
    created_at = Column(Float, nullable=False)


class RateWindow(Base):
    """One counter per user per minute, used when several servers share the write limit."""
    __tablename__ = "guard_rate_windows"
    __table_args__ = (UniqueConstraint("who", "minute", name="uq_guard_rate"),)
    id = Column(Integer, primary_key=True)
    who = Column(String, index=True, nullable=False)
    minute = Column(Integer, nullable=False)
    hits = Column(Integer, nullable=False, default=0)


Base.metadata.create_all(bind=engine, tables=[SeenNonce.__table__, IdempotencyRecord.__table__, RateWindow.__table__])


def _ensure_unique_indexes():
    """Databases created before these constraints existed get the same guarantee (skipped quietly if old duplicate rows exist)."""
    from sqlalchemy import text
    for name, table, cols in (("uq_guard_nonce_ix", "guard_seen_nonces", "who, nonce"), ("uq_guard_idem_ix", "guard_idempotency", "who, key")):
        try:
            with engine.begin() as c:
                c.execute(text(f"CREATE UNIQUE INDEX IF NOT EXISTS {name} ON {table} ({cols})"))
        except Exception:
            pass


_ensure_unique_indexes()

_lock = threading.Lock()
_windows = defaultdict(deque)       # who -> timestamps of recent writes


def _who(request: Request):
    """A stable, non-reversible id for the caller (hash of the bearer token); None when not signed in."""
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return None
    return hashlib.sha256(auth[7:].strip().encode()).hexdigest()[:32]


def _err(status, detail, **headers):
    return JSONResponse({"detail": detail}, status_code=status, headers=headers)


def _shared_rate():
    v = os.environ.get("SHARED_RATE_LIMIT")
    return (v == "1") if v is not None else not str(engine.url).startswith("sqlite")


def _check_rate_shared(who, limit, now):
    """Same rule, counted in the shared database (one row per user and minute, incremented atomically)."""
    minute = int(now // 60)
    db = SessionLocal()
    try:
        db.query(RateWindow).filter(RateWindow.minute < minute - 2).delete()
        for _ in range(3):
            n = db.execute(update(RateWindow).where(RateWindow.who == who, RateWindow.minute == minute)
                           .values(hits=RateWindow.hits + 1)).rowcount
            if not n:
                try:
                    db.add(RateWindow(who=who, minute=minute, hits=1))
                    db.commit()
                    return None
                except IntegrityError:          # another server created the row a moment ago: increment it instead
                    db.rollback()
                    continue
            hits = db.query(RateWindow.hits).filter(RateWindow.who == who, RateWindow.minute == minute).scalar() or 0
            db.commit()
            return None if hits <= limit else max(1, int(60 - (now % 60)) + 1)
        return None
    finally:
        db.close()


def check_rate(who, now=None):
    """Return None if allowed, else the seconds to wait."""
    limit = _int_env("WRITE_LIMIT_PER_MINUTE", 60)
    now = now or time.time()
    if _shared_rate():
        return _check_rate_shared(who, limit, now)
    with _lock:
        w = _windows[who]
        while w and now - w[0] > 60:
            w.popleft()
        if len(w) >= limit:
            return max(1, int(60 - (now - w[0])) + 1)
        w.append(now)
    return None


def reset_rate_limits():
    with _lock:
        _windows.clear()
    db = SessionLocal()
    try:
        db.query(RateWindow).delete()
        db.commit()
    finally:
        db.close()


def check_replay(db, who, path, nonce, timestamp, now=None):
    """Return None if fine, else (status, message)."""
    now = now or time.time()
    strict = os.environ.get("REPLAY_STRICT") == "1" and path in SENSITIVE_PATHS
    if nonce is None and timestamp is None:
        return (400, "Missing X-Request-Nonce and X-Timestamp headers") if strict else None
    if not nonce or timestamp is None or not 8 <= len(nonce) <= MAX_KEY_LENGTH:
        return 400, "X-Request-Nonce (8-128 characters) and X-Timestamp must be sent together"
    try:
        ts = float(timestamp)
    except ValueError:
        return 400, "X-Timestamp must be a unix time in seconds"
    if abs(now - ts) > CLOCK_SKEW_SECONDS:
        return 400, "Request is too old or the clock is wrong (X-Timestamp must be within 5 minutes)"
    db.query(SeenNonce).filter(SeenNonce.seen_at < now - NONCE_TTL_SECONDS).delete()
    try:                                  # the UNIQUE constraint decides, even between two servers at the same moment
        db.add(SeenNonce(who=who, nonce=nonce, seen_at=now))
        db.commit()
    except IntegrityError:
        db.rollback()
        return 409, "Replay detected: this request nonce was already used"
    return None


def _fingerprint(request: Request, body: bytes):
    return hashlib.sha256(f"{request.method}|{request.url.path}|".encode() + body).hexdigest()


async def guard_middleware(request: Request, call_next):
    if request.method not in WRITE_METHODS or request.url.path.startswith(SKIP_PREFIXES):
        return await call_next(request)
    who = _who(request)
    if who is None:                    # not signed in: the endpoint's own auth answers 401
        return await call_next(request)

    wait = check_rate(who)
    if wait:
        return _err(429, "Too many requests. Please slow down.", **{"Retry-After": str(wait)})

    path = request.url.path
    db = SessionLocal()
    try:
        bad = check_replay(db, who, path, request.headers.get("x-request-nonce"), request.headers.get("x-timestamp"))
        if bad:
            return _err(*bad)

        key = request.headers.get("idempotency-key")
        if not key:
            return await call_next(request)
        if not 8 <= len(key) <= MAX_KEY_LENGTH:
            return _err(400, "Idempotency-Key must be 8-128 characters")
        body = await request.body()
        fp = _fingerprint(request, body)
        now = time.time()
        db.query(IdempotencyRecord).filter(IdempotencyRecord.created_at < now - IDEMPOTENCY_TTL_SECONDS).delete()
        try:                                   # claim the key BEFORE running the action: status_code 0 = "in progress"
            db.add(IdempotencyRecord(who=who, key=key, fingerprint=fp, status_code=0, body=b"", created_at=now))
            db.commit()
        except IntegrityError:
            db.rollback()
            rec = db.query(IdempotencyRecord).filter(IdempotencyRecord.who == who, IdempotencyRecord.key == key).first()
            if rec is None:
                return _err(409, "Please retry")
            if rec.fingerprint != fp:
                return _err(422, "This Idempotency-Key was already used for a different request")
            if rec.status_code == 0:
                if now - rec.created_at < 120:
                    return _err(409, "The same request is still being processed; retry in a moment", **{"Retry-After": "2"})
                db.query(IdempotencyRecord).filter(IdempotencyRecord.id == rec.id).update({"created_at": now})   # abandoned (server died mid-request): take over
                db.commit()
            else:
                return _raw(rec.body, rec.status_code)
    finally:
        db.close()

    try:
        response = await call_next(request)
    except Exception:
        _release(who, key)
        raise
    if response.status_code < 500:           # a server error may be retried; anything else is final
        chunks = [c async for c in response.body_iterator]
        payload = b"".join(chunks)
        db = SessionLocal()
        try:
            db.query(IdempotencyRecord).filter(IdempotencyRecord.who == who, IdempotencyRecord.key == key).update(
                {"status_code": response.status_code, "body": payload, "created_at": time.time()})
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()
        headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
        from fastapi.responses import Response
        return Response(content=payload, status_code=response.status_code, headers=headers, media_type=response.media_type)
    _release(who, key)                       # server error: free the key so the client can retry
    return response


def _release(who, key):
    db = SessionLocal()
    try:
        db.query(IdempotencyRecord).filter(IdempotencyRecord.who == who, IdempotencyRecord.key == key,
                                           IdempotencyRecord.status_code == 0).delete()
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


def _raw(body: bytes, status_code: int):
    from fastapi.responses import Response
    return Response(content=body, status_code=status_code, media_type="application/json", headers={"Idempotent-Replay": "true"})
