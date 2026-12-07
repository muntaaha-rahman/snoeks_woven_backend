import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app import auth, models, schemas
from app.database import get_db

router = APIRouter(prefix="/auth", tags=["auth"])

MAX_FAILURES = 10
WINDOW_SECONDS = 15 * 60
# In memory: resets on restart, and is per process (the app runs a single one).
_failures: dict[str, list[float]] = {}


@router.post("/login", response_model=schemas.UserOut)
def login(data: schemas.LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    client = request.client.host if request.client else "unknown"
    now = time.monotonic()
    recent = [t for t in _failures.get(client, []) if now - t < WINDOW_SECONDS]
    if len(recent) >= MAX_FAILURES:
        raise HTTPException(status_code=429, detail="Too many attempts, try again later")

    user = db.query(models.User).filter_by(email=data.email.strip().lower()).first()
    valid = auth.verify_password(data.password, user.password_hash if user else auth.DUMMY_HASH)
    if user is None or not valid:
        _failures[client] = [*recent, now]
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    _failures.pop(client, None)
    auth.start_session(db, response, user)
    return user


@router.get("/me", response_model=schemas.UserOut)
def me(
    request: Request,
    response: Response,
    user: models.User = Depends(auth.require_user),
    db: Session = Depends(get_db),
):
    auth.renew_session(db, request, response)
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    auth.end_session(db, request, response)
