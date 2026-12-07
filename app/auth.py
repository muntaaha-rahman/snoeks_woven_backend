"""Password hashing and cookie sessions.

An HttpOnly cookie is used (rather than a bearer token) because photos and PDFs
are opened with plain <img>/<a> URLs, which cannot send custom headers.
"""

import hashlib
import hmac
import secrets
from datetime import timedelta
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app import models
from app.config import settings
from app.database import get_db

COOKIE_NAME = "snoeks_session"
MIN_PASSWORD_LENGTH = 12

_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt_hex, digest_hex = stored.split("$")
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), **_SCRYPT)
    return hmac.compare_digest(digest.hex(), digest_hex)


# Compared against when the email is unknown, so response time does not reveal it.
DUMMY_HASH = hash_password(secrets.token_urlsafe())


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.session_days * 24 * 3600,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
    )


def _expiry():
    return models.utcnow() + timedelta(days=settings.session_days)


def start_session(db: Session, response: Response, user: models.User) -> None:
    db.query(models.AuthSession).filter(models.AuthSession.expires_at <= models.utcnow()).delete()
    token = secrets.token_urlsafe(32)
    db.add(models.AuthSession(token_hash=_token_hash(token), user_id=user.id, expires_at=_expiry()))
    db.commit()
    _set_cookie(response, token)


def renew_session(db: Session, request: Request, response: Response) -> None:
    """Push the expiry forward, so a device in regular use stays signed in."""
    token = request.cookies[COOKIE_NAME]
    db.get(models.AuthSession, _token_hash(token)).expires_at = _expiry()
    db.commit()
    _set_cookie(response, token)


def end_session(db: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(COOKIE_NAME)
    if token:
        db.query(models.AuthSession).filter_by(token_hash=_token_hash(token)).delete()
        db.commit()
    response.delete_cookie(
        COOKIE_NAME, httponly=True, secure=settings.auth_cookie_secure, samesite="lax"
    )


def _check_origin(request: Request) -> None:
    """Refuse state-changing requests sent by a page we don't serve (CSRF)."""
    origin = request.headers.get("origin")
    if request.method in {"GET", "HEAD", "OPTIONS"} or origin is None:
        return
    if origin in settings.cors_origin_list or urlsplit(origin).netloc == request.headers.get("host"):
        return
    raise HTTPException(status_code=403, detail="Origin not allowed")


def require_user(request: Request, db: Session = Depends(get_db)) -> models.User:
    _check_origin(request)
    token = request.cookies.get(COOKIE_NAME)
    session = db.get(models.AuthSession, _token_hash(token)) if token else None
    if session is None or session.expires_at <= models.utcnow():
        raise HTTPException(status_code=401, detail="Not signed in")
    return db.get(models.User, session.user_id)
