import re
import secrets
import smtplib
import ssl
from email.message import EmailMessage
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import (
    FRONTEND_URL,
    SECURE_COOKIES,
    SESSION_BROWSER_TTL_SECONDS,
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    SMTP_FROM_EMAIL,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_USERNAME,
)
from app.database import get_db
from app.models import AuthSession, PasswordResetToken, StudentSetting, User
from app.security import (
    enforce_auth_rate_limit,
    get_current_user,
    hash_session_token,
    password_hasher,
    perform_dummy_password_check,
    record_auth_attempt,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class EmailPayload(BaseModel):
    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().casefold()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("Enter a valid email address.")
        return email


class Credentials(EmailPayload):
    password: str = Field(min_length=12, max_length=128)
    remember_me: bool = True


class RegistrationPayload(EmailPayload):
    full_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        name = value.strip()
        if not name or not re.fullmatch(r"[^\x00-\x1f\x7f]+", name):
            raise ValueError("Enter a valid full name.")
        return name


class ResetPasswordPayload(BaseModel):
    token: str = Field(min_length=32, max_length=128)
    password: str = Field(min_length=12, max_length=128)


def _public_user(user: User) -> dict:
    return {"id": user.id, "full_name": user.full_name, "email": user.email}


def _set_session_cookie(response: Response, token: str, remember_me: bool) -> None:
    options = dict(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=SECURE_COOKIES,
        samesite="none" if SECURE_COOKIES else "lax",
        path="/api",
    )
    if remember_me:
        options["max_age"] = SESSION_TTL_SECONDS
    response.set_cookie(**options)


def _create_session(
    user: User,
    request: Request,
    response: Response,
    db: Session,
    remember_me: bool,
) -> None:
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
        expires_at=datetime.utcnow() + timedelta(
            seconds=SESSION_TTL_SECONDS if remember_me else SESSION_BROWSER_TTL_SECONDS
        ),
    ))
    db.commit()
    _set_session_cookie(response, token, remember_me)


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def sign_up(
    payload: RegistrationPayload,
    request: Request,
    db: Session = Depends(get_db),
):
    enforce_auth_rate_limit(request, payload.email, action="signup")
    record_auth_attempt(request, payload.email, action="signup")
    user = User(
        full_name=payload.full_name,
        email=payload.email,
        password_hash=password_hasher.hash(payload.password),
    )
    db.add(user)
    try:
        db.flush()
        db.add(StudentSetting(owner_id=user.id, student_name=user.full_name))
        db.commit()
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
        record_auth_attempt(request, payload.email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect.",
        )

    _create_session(user, request, response, db, payload.remember_me)
    return _public_user(user)


def _email_reset_link(email: str, token: str) -> None:
    message = EmailMessage()
    message["Subject"] = "Reset your ExamMate password"
    message["From"] = SMTP_FROM_EMAIL
    message["To"] = email
    message.set_content(
        f"Use this link to reset your ExamMate password. It expires in 30 minutes:\n\n"
        f"{FRONTEND_URL}/reset-password?token={token}\n\n"
        "If you did not request this, you can ignore this message."
    )
    smtp_factory = smtplib.SMTP_SSL if SMTP_PORT == 465 else smtplib.SMTP
    with smtp_factory(
        SMTP_HOST,
        SMTP_PORT,
        timeout=15,
        **({"context": ssl.create_default_context()} if SMTP_PORT == 465 else {}),
    ) as smtp:
        if SMTP_PORT != 465:
            smtp.starttls(context=ssl.create_default_context())
        if SMTP_USERNAME:
            smtp.login(SMTP_USERNAME, SMTP_PASSWORD)
        smtp.send_message(message)


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(
    payload: EmailPayload,
    request: Request,
    db: Session = Depends(get_db),
):
    enforce_auth_rate_limit(request, payload.email, action="password-reset")
    record_auth_attempt(request, payload.email, action="password-reset")
    if not (SMTP_HOST and SMTP_FROM_EMAIL) or (SMTP_USERNAME and not SMTP_PASSWORD):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Password reset email is not configured. Configure SMTP_HOST, SMTP_PORT, "
                "SMTP_USERNAME, SMTP_PASSWORD, SMTP_FROM_EMAIL, and FRONTEND_URL."
            ),
        )

    user = db.query(User).filter(User.email == payload.email).first()
    if user:
        token = secrets.token_urlsafe(32)
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id
        ).delete()
        db.add(PasswordResetToken(
            user_id=user.id,
            token_hash=hash_session_token(token),
            expires_at=datetime.utcnow() + timedelta(minutes=30),
        ))
        try:
            _email_reset_link(user.email, token)
            db.commit()
        except (OSError, smtplib.SMTPException) as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Password reset email could not be sent. Please try again later.",
            ) from exc

    return {"message": "If an account exists for that email, a password reset link has been sent."}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordPayload, db: Session = Depends(get_db)):
    reset = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.token_hash == hash_session_token(payload.token),
            PasswordResetToken.expires_at > datetime.utcnow(),
            PasswordResetToken.used_at.is_(None),
        )
        .first()
    )
    if not reset:
        raise HTTPException(status_code=400, detail="This password reset link is invalid or has expired.")

    user = db.query(User).filter(User.id == reset.user_id).first()
    if not user:
        raise HTTPException(status_code=400, detail="This password reset link is invalid or has expired.")

    user.password_hash = password_hasher.hash(payload.password)
    reset.used_at = datetime.utcnow()
    db.query(AuthSession).filter(AuthSession.user_id == user.id).delete()
    db.commit()
    return {"message": "Your password has been updated. Sign in with your new password."}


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
        samesite="none" if SECURE_COOKIES else "lax",
        path="/api",
    )
    return {"message": "Signed out."}


@router.get("/me")
def current_session(user: User = Depends(get_current_user)):
    return _public_user(user)
