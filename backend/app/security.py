"""Password hashing, login tokens and role checks."""
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .config import get_settings
from .database import get_db
from .models import User

COOKIE = "billsahi_session"
MAX_FAILURES = 5
LOCK_SECONDS = 300
_failures: dict[str, deque] = defaultdict(deque)


def hash_password(password: str) -> str:
    if len(password.encode()) > 72:
        raise HTTPException(422, "Password exceeds 72 UTF-8 bytes.")
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


# Used when the email is unknown, so that both cases take the same time.
_DUMMY_HASH = hash_password("not-a-real-password")


def check_login(db: Session, email: str, password: str, client: str) -> User:
    key = f"{client}|{email}"
    recent = _failures[key]
    while recent and time.monotonic() - recent[0] > LOCK_SECONDS:
        recent.popleft()
    if len(recent) >= MAX_FAILURES:
        raise HTTPException(429, "Too many wrong attempts. Wait 5 minutes and try again.")
    user = db.query(User).filter(User.email == email).first()
    correct = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    if not user or not correct:
        recent.append(time.monotonic())
        raise HTTPException(401, "The email or password is wrong.")
    if not user.is_active:
        raise HTTPException(403, "This account is turned off. Ask your admin to turn it on.")
    _failures.pop(key, None)
    return user


def create_token(user: User) -> str:
    settings = get_settings()
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": str(user.id), "ver": user.token_version, "exp": expires}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    try:
        data = jwt.decode(request.cookies.get(COOKIE, ""), get_settings().jwt_secret, algorithms=["HS256"])
        user = db.get(User, int(data["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        user = None
    if not user or not user.is_active or user.token_version != data.get("ver"):
        raise HTTPException(401, "Log in to continue.")
    return user


def require(*roles: str):
    """The role is read from the database on every request, never from the token."""

    def check(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Your role cannot open this.")
        return user

    return check
