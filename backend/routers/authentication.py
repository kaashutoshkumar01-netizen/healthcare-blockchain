import hashlib
import re
import secrets
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from jwt import PyJWTError as JWTError

from database import get_db
from models import (DisabledUser, PasswordResetCode, PasswordResetToken, RefreshToken, RevokedToken, TokenCutoff, User, UserEmail)
import mailer
import ratelimit
import ledger_bridge
from pydantic import BaseModel, Field
from schemas import UserCreate
from auth import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
    REFRESH_TOKEN_HOURS,
    ACCESS_TOKEN_EXPIRE_MINUTES,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")



EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_tokens(db: Session, user: User) -> dict:
    """New short-lived access token + a new rotating refresh token."""
    access = create_access_token({"sub": str(user.id), "role": user.role})
    refresh = secrets.token_urlsafe(48)
    db.add(RefreshToken(
        user_id=user.id,
        token_hash=_hash(refresh),
        expires_at=datetime.utcnow() + timedelta(hours=REFRESH_TOKEN_HOURS),
    ))
    db.commit()
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "refresh_expires_in": REFRESH_TOKEN_HOURS * 3600,
    }


def invalidate_sessions(db: Session, user_id: int) -> None:
    """Kill every access and refresh token this user holds (all devices)."""
    now = time.time()
    row = db.query(TokenCutoff).filter(TokenCutoff.user_id == user_id).first()
    if row:
        row.valid_after = now
    else:
        db.add(TokenCutoff(user_id=user_id, valid_after=now))
    db.query(RefreshToken).filter(RefreshToken.user_id == user_id).update({"revoked": 1})
    db.commit()


@router.post("/register")
def register_user(
    user: UserCreate,
    request: Request,
    db: Session = Depends(get_db)
):
    ip = request.client.host if request.client else "unknown"
    wait = ratelimit.check("register", ip)
    if wait:
        raise HTTPException(status_code=429, detail=f"Too many requests. Try again in {wait} seconds.")
    ratelimit.fail("register", ip, max_fails=20)       # 20 sign-ups per 5 minutes per address
    if user.website:                                   # honeypot filled in: a bot. Pretend it worked, store nothing.
        return {"message": "User registered successfully"}
    # Public registration must not allow self-assigned privileged roles.
    if user.role != "patient":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public registration is restricted to patient accounts"
        )

    existing_user = db.query(User).filter(
        User.username == user.username
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already exists"
        )

    new_user = User(
        username=user.username,
        password=hash_password(user.password),
        role="patient"
    )

    if user.email:
        email = user.email.strip().lower()
        if db.query(UserEmail).filter(UserEmail.email == email).first():
            raise HTTPException(status_code=409, detail="Email already in use")

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    if user.email:
        db.add(UserEmail(user_id=new_user.id, email=user.email.strip().lower()))
        db.commit()

    return {
        "message": "User registered successfully",
        "user_id": new_user.id,
        "username": new_user.username,
        "role": new_user.role
    }


@router.post("/login")
def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    ip = request.client.host if request.client else "unknown"
    wait = ratelimit.check(form_data.username, ip)
    if wait:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed logins. Try again in {wait} seconds.",
            headers={"Retry-After": str(wait)},
        )

    user = db.query(User).filter(
        User.username == form_data.username
    ).first()

    if not user or not verify_password(
        form_data.password,
        user.password
    ):
        ratelimit.fail(form_data.username, ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"}
        )

    if db.query(DisabledUser).filter(DisabledUser.user_id == user.id).first():
        raise HTTPException(status_code=403, detail="This account has been disabled by an administrator")

    ratelimit.success(form_data.username, ip)

    return issue_tokens(db, user)


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"}
    )

    try:
        payload = decode_access_token(token)
        subject = payload.get("sub")

        if not subject:
            raise credentials_exception

        user_id = int(subject)

    except (JWTError, ValueError, TypeError):
        raise credentials_exception

    jti = payload.get("jti")
    if jti and db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
        raise credentials_exception

    user = db.query(User).filter(
        User.id == user_id
    ).first()

    if not user:
        raise credentials_exception

    if db.query(DisabledUser).filter(DisabledUser.user_id == user.id).first():
        raise credentials_exception

    cut = db.query(TokenCutoff).filter(TokenCutoff.user_id == user.id).first()
    if cut and payload.get("iat_f", 0) <= cut.valid_after:
        raise credentials_exception          # issued before a password change / reset / disable

    return user


class PasswordChange(BaseModel):
    old_password: str
    new_password: str = Field(min_length=12, max_length=128)


@router.post("/change-password")
def change_password(
    body: PasswordChange,
    token: str = Depends(oauth2_scheme),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(body.old_password, user.password):
        raise HTTPException(status_code=403, detail="Current password is wrong")
    if body.old_password == body.new_password:
        raise HTTPException(status_code=422, detail="New password must be different")
    user.password = hash_password(body.new_password)
    db.commit()
    ledger_bridge.record_event("PASSWORD_CHANGED", user_id=user.id)
    invalidate_sessions(db, user.id)    # every token on every device stops working
    return {"message": "Password changed. Please log in again."}


class RefreshIn(BaseModel):
    refresh_token: str


class LogoutIn(BaseModel):
    refresh_token: str | None = None


@router.post("/refresh")
def refresh(body: RefreshIn, db: Session = Depends(get_db)):
    """Swap a refresh token for a new access + refresh token. A refresh token works once."""
    bad = HTTPException(status_code=401, detail="Invalid or expired refresh token")
    row = db.query(RefreshToken).filter(RefreshToken.token_hash == _hash(body.refresh_token)).first()
    if not row:
        raise bad
    if row.revoked:
        # An already-used token came back: it may have been stolen. End every session of this user.
        invalidate_sessions(db, row.user_id)
        ledger_bridge.record_event("REFRESH_TOKEN_REUSE_DETECTED", user_id=row.user_id)
        raise bad
    if row.expires_at < datetime.utcnow():
        raise bad
    user = db.query(User).filter(User.id == row.user_id).first()
    if not user or db.query(DisabledUser).filter(DisabledUser.user_id == user.id).first():
        raise bad
    row.revoked = 1
    db.commit()
    return issue_tokens(db, user)


@router.post("/logout")
def logout(
    body: LogoutIn | None = None,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    """Revoke this token: it stops working immediately, even before it expires."""
    try:
        payload = decode_access_token(token)
    except JWTError:
        return {"message": "Logged out"}
    jti = payload.get("jti")
    if jti and not db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
        exp = datetime.fromtimestamp(payload.get("exp", 0), tz=timezone.utc).replace(tzinfo=None)
        db.add(RevokedToken(jti=jti, expires_at=exp))
        db.commit()
        ledger_bridge.record_event("LOGOUT", user_id=int(payload.get("sub", 0)))
    if body and body.refresh_token:
        db.query(RefreshToken).filter(RefreshToken.token_hash == _hash(body.refresh_token)).update({"revoked": 1})
        db.commit()
    return {"message": "Logged out"}


class EmailIn(BaseModel):
    email: str = Field(max_length=254)


@router.put("/email")
def set_email(body: EmailIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Save the address used for password-reset emails."""
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=422, detail="That does not look like an email address")
    other = db.query(UserEmail).filter(UserEmail.email == email, UserEmail.user_id != user.id).first()
    if other:
        raise HTTPException(status_code=409, detail="Email already in use")
    row = db.query(UserEmail).filter(UserEmail.user_id == user.id).first()
    if row:
        row.email = email
    else:
        db.add(UserEmail(user_id=user.id, email=email))
    db.commit()
    return {"message": "Email saved", "email": email}


@router.get("/email")
def get_email(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.query(UserEmail).filter(UserEmail.user_id == user.id).first()
    return {"email": row.email if row else None}


class ForgotIn(BaseModel):
    email: str = Field(max_length=254)


class CodeIn(BaseModel):
    email: str = Field(max_length=254)
    code: str = Field(pattern=r"^\d{6}$")


def _code_hash(user_id: int, code: str) -> str:
    """Keyed hash: a leaked database alone cannot be used to brute-force a 6-digit code."""
    import hmac
    from auth import SECRET_KEY
    return hmac.new(SECRET_KEY.encode(), f"otp:{user_id}:{code}".encode(), hashlib.sha256).hexdigest()


class ResetIn(BaseModel):
    token: str
    new_password: str = Field(min_length=12, max_length=128)


RESET_MINUTES = 30
CODE_MINUTES = 10
CODE_MAX_TRIES = 5
GENERIC = {"message": "If that email belongs to an account, a reset link has been sent."}


@router.post("/forgot-password")
def forgot_password(body: ForgotIn, request: Request, db: Session = Depends(get_db)):
    """Always answers the same, so it cannot be used to find out which emails are registered."""
    ip = request.client.host if request.client else "unknown"
    wait = ratelimit.check("forgot", ip)
    if wait:
        raise HTTPException(status_code=429, detail=f"Too many requests. Try again in {wait} seconds.", headers={"Retry-After": str(wait)})
    ratelimit.fail("forgot", ip)          # every request counts, 5 per 5 minutes per address
    email = body.email.strip().lower()
    row = db.query(UserEmail).filter(UserEmail.email == email).first()
    if row and not db.query(DisabledUser).filter(DisabledUser.user_id == row.user_id).first():
        db.query(PasswordResetToken).filter(PasswordResetToken.user_id == row.user_id, PasswordResetToken.used == 0).update({"used": 1})
        raw = secrets.token_urlsafe(40)
        db.add(PasswordResetToken(user_id=row.user_id, token_hash=_hash(raw),
                                  expires_at=datetime.utcnow() + timedelta(minutes=RESET_MINUTES)))
        db.query(PasswordResetCode).filter(PasswordResetCode.user_id == row.user_id, PasswordResetCode.used == 0).update({"used": 1})
        code = f"{secrets.randbelow(1_000_000):06d}"
        db.add(PasswordResetCode(user_id=row.user_id, code_hash=_code_hash(row.user_id, code),
                                 expires_at=datetime.utcnow() + timedelta(minutes=CODE_MINUTES)))
        db.commit()
        try:
            mailer.send_reset(email, raw, code)
        except Exception:
            import logging
            logging.getLogger("mailer").exception("could not send reset email")
    return GENERIC


@router.post("/verify-code")
def verify_code(body: CodeIn, request: Request, db: Session = Depends(get_db)):
    """Trade the emailed 6-digit code for a one-time reset token (the same kind the email link carries).
    Same answer for 'no such email', 'wrong code', 'expired' and 'too many tries', so nothing about accounts leaks."""
    ip = request.client.host if request.client else "unknown"
    wait = ratelimit.check("otp", ip)
    if wait:
        raise HTTPException(status_code=429, detail=f"Too many requests. Try again in {wait} seconds.", headers={"Retry-After": str(wait)})
    ratelimit.fail("otp", ip, max_fails=10)             # 10 tries per 5 minutes per address
    bad = HTTPException(status_code=400, detail="That code is not correct or has expired")
    em = db.query(UserEmail).filter(UserEmail.email == body.email.strip().lower()).first()
    if not em or db.query(DisabledUser).filter(DisabledUser.user_id == em.user_id).first():
        raise bad
    row = (db.query(PasswordResetCode).filter(PasswordResetCode.user_id == em.user_id, PasswordResetCode.used == 0)
           .order_by(PasswordResetCode.id.desc()).first())
    if not row or row.expires_at < datetime.utcnow() or row.attempts >= CODE_MAX_TRIES:
        raise bad
    import hmac
    if not hmac.compare_digest(row.code_hash, _code_hash(em.user_id, body.code)):
        row.attempts += 1
        if row.attempts >= CODE_MAX_TRIES:
            row.used = 1
        db.commit()
        raise bad
    row.used = 1
    raw = secrets.token_urlsafe(40)
    db.add(PasswordResetToken(user_id=em.user_id, token_hash=_hash(raw), expires_at=datetime.utcnow() + timedelta(minutes=15)))
    db.commit()
    return {"reset_token": raw}


@router.post("/reset-password")
def reset_password(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    wait = ratelimit.check("reset", ip)
    if wait:
        raise HTTPException(status_code=429, detail=f"Too many requests. Try again in {wait} seconds.")
    ratelimit.fail("reset", ip, max_fails=10)          # guessing reset tokens: 10 tries per 5 minutes per address
    row = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == _hash(body.token)).first()
    if not row or row.used or row.expires_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired")
    user = db.query(User).filter(User.id == row.user_id).first()
    if not user:
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired")
    user.password = hash_password(body.new_password)
    row.used = 1
    db.commit()
    invalidate_sessions(db, user.id)
    ledger_bridge.record_event("PASSWORD_RESET_BY_EMAIL", user_id=user.id)
    return {"message": "Password changed. You can log in now."}
