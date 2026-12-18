import os
import time
import uuid
from datetime import datetime, timedelta, timezone

import jwt   # PyJWT (python-jose was dropped: unfixed CVE-2026-85394, and it pulled in ecdsa)
from passlib.context import CryptContext


SECRET_KEY = os.environ.get("HEALTHCARE_SECRET_KEY")

if not SECRET_KEY:
    raise RuntimeError(
        "HEALTHCARE_SECRET_KEY environment variable is required"
    )

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 15      # short-lived; the refresh token renews it
REFRESH_TOKEN_HOURS = 8               # sliding: each refresh issues a new one

pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto"
)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str
) -> bool:
    return pwd_context.verify(
        plain_password,
        hashed_password
    )


def create_access_token(data: dict) -> str:
    payload = data.copy()
    payload["iat_f"] = time.time()      # issue time (float) so a password change can cancel older tokens
    payload["jti"] = uuid.uuid4().hex   # unique id so a token can be revoked at logout

    payload["exp"] = (
        datetime.now(timezone.utc)
        + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    return jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM
    )


def decode_access_token(token: str) -> dict:
    return jwt.decode(
        token,
        SECRET_KEY,
        algorithms=[ALGORITHM]
    )
