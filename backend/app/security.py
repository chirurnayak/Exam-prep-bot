import hashlib
import threading
from datetime import date, datetime, timedelta
from typing import Dict, List

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import SESSION_COOKIE_NAME
from app.config import (
    DEV_AI_TEST_MODE,
    GEMINI_DAILY_LIMIT_GLOBAL,
    GEMINI_DAILY_LIMIT_PER_USER,
)
from app.database import get_db
from app.models import AIUsage, AuthSession, User

password_hasher = PasswordHasher()
_dummy_password_hash = password_hasher.hash("not-a-real-user-password")
_usage_lock = threading.Lock()
_auth_attempt_lock = threading.Lock()
_auth_attempts: Dict[str, List[datetime]] = {}


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def owned_query(db: Session, model, user: User):
    return db.query(model).filter(model.owner_id == user.id)


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in to continue.",
        )

    session = (
        db.query(AuthSession)
        .filter(
            AuthSession.token_hash == hash_session_token(token),
            AuthSession.expires_at > datetime.utcnow(),
        )
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Sign in again.",
        )

    user = db.query(User).filter(User.id == session.user_id).first()
    if not user:
        db.delete(session)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session is no longer valid. Sign in again.",
        )
    return user


def consume_ai_usage(db: Session, user_id: int) -> None:
    today = date.today().isoformat()
    with _usage_lock:
        user_scope = f"user:{user_id}"
        user_count = (
            db.query(AIUsage)
            .filter(AIUsage.scope == user_scope, AIUsage.usage_date == today)
            .first()
        )
        global_count = (
            db.query(AIUsage)
            .filter(AIUsage.scope == "global", AIUsage.usage_date == today)
            .first()
        )
        user_requests = user_count.request_count if user_count else 0
        global_requests = global_count.request_count if global_count else 0
        if user_requests >= GEMINI_DAILY_LIMIT_PER_USER and not DEV_AI_TEST_MODE:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Your daily AI request limit has been reached. Try again tomorrow.",
            )
        if global_requests >= GEMINI_DAILY_LIMIT_GLOBAL:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="The shared daily AI request limit has been reached. Try again tomorrow.",
            )

        for scope, counter in (("global", global_count), (user_scope, user_count)):
            if counter is None:
                counter = AIUsage(scope=scope, usage_date=today, request_count=0)
                db.add(counter)
            counter.request_count += 1
        db.commit()


def require_ai_user(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    consume_ai_usage(db, user.id)
    return user


def enforce_auth_rate_limit(request: Request, identifier: str, action: str = "signin") -> None:
    client_ip = request.client.host if request.client else "unknown"
    keys = (f"{action}:ip:{client_ip}", f"{action}:identity:{identifier}")
    now = datetime.utcnow()
    cutoff = now - timedelta(minutes=15)
    with _auth_attempt_lock:
        if len(_auth_attempts) > 10000:
            for key, attempts in list(_auth_attempts.items()):
                active = [attempt for attempt in attempts if attempt > cutoff]
                if active:
                    _auth_attempts[key] = active
                else:
                    del _auth_attempts[key]
        for key in keys:
            recent = [attempt for attempt in _auth_attempts.get(key, []) if attempt > cutoff]
            if len(recent) >= 10:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many authentication attempts. Wait 15 minutes and try again.",
                )


def record_auth_attempt(request: Request, identifier: str, action: str = "signin") -> None:
    client_ip = request.client.host if request.client else "unknown"
    now = datetime.utcnow()
    with _auth_attempt_lock:
        for key in (f"{action}:ip:{client_ip}", f"{action}:identity:{identifier}"):
            _auth_attempts.setdefault(key, []).append(now)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def perform_dummy_password_check(password: str) -> None:
    verify_password(password, _dummy_password_hash)
