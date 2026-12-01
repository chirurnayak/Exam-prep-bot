import re
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import SECURE_COOKIES, SESSION_COOKIE_NAME, SESSION_TTL_SECONDS
from app.database import get_db
from app.models import AuthSession, StudentSetting, User
from app.security import (
    enforce_auth_rate_limit,
    get_current_user,
    hash_session_token,
    password_hasher,
    perform_dummy_password_check,
    record_auth_failure,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().casefold()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Enter a valid email address.")
        return email


def _public_user(user: User) -> dict:
    return {"id": user.id, "email": user.email}


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=SECURE_COOKIES,
        samesite="lax",
        path="/api",
    )


def _create_session(user: User, request: Request, response: Response, db: Session) -> None:
    old_token = request.cookies.get(SESSION_COOKIE_NAME)
    if old_token:
        old_session = (
            db.query(AuthSession)
            .filter(AuthSession.token_hash == hash_session_token(old_token))
            .first()
        )
        if old_session:
            db.delete(old_session)

    token = secrets.token_urlsafe(32)
    db.add(AuthSession(
        user_id=user.id,
        token_hash=hash_session_token(token),
        expires_at=datetime.utcnow() + timedelta(seconds=SESSION_TTL_SECONDS),
    ))
    db.commit()
    _set_session_cookie(response, token)


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def sign_up(
    payload: Credentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    enforce_auth_rate_limit(request, payload.email)
    user = User(email=payload.email, password_hash=password_hasher.hash(payload.password))
    db.add(user)
    try:
        db.flush()
        db.add(StudentSetting(owner_id=user.id))
        db.flush()
        _create_session(user, request, response, db)
    except IntegrityError as exc:
        db.rollback()
        if db.query(User).filter(User.email == payload.email).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with that email already exists.",
            ) from exc
        raise

    return _public_user(user)


@router.post("/signin")
def sign_in(
    payload: Credentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    enforce_auth_rate_limit(request, payload.email)
    user = db.query(User).filter(User.email == payload.email).first()
    if user is None:
        perform_dummy_password_check(payload.password)
    if user is None or not verify_password(payload.password, user.password_hash):
        record_auth_failure(request, payload.email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect.",
        )

    _create_session(user, request, response, db)
    return _public_user(user)


@router.post("/signout")
def sign_out(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        session = (
            db.query(AuthSession)
            .filter(AuthSession.token_hash == hash_session_token(token))
            .first()
        )
        if session:
            db.delete(session)
            db.commit()
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        secure=SECURE_COOKIES,
        samesite="lax",
        path="/api",
    )
    return {"message": "Signed out."}


@router.get("/me")
def current_session(user: User = Depends(get_current_user)):
    return _public_user(user)
