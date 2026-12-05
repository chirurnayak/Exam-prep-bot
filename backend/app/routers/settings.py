import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import StudentSetting
from app.models import User
from app.security import get_current_user, owned_query, require_ai_user
from app.schemas import SettingsBase
from app.config import GEMINI_MODEL
from app.services.gemini_service import GeminiServiceError, gemini_service

router = APIRouter(prefix="/api/settings", tags=["Settings"])
logger = logging.getLogger(__name__)

@router.get("/")
def get_settings(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    setting = owned_query(db, StudentSetting, user).first()
    if not setting:
        setting = StudentSetting(owner_id=user.id)
        db.add(setting)
        db.commit()
        db.refresh(setting)

    return {
        "id": setting.id,
        "student_name": setting.student_name,
        "target_class": setting.target_class,
        "favorite_subject": setting.favorite_subject,
        "default_response_style": setting.default_response_style,
        "education_level": getattr(setting, "education_level", "School"),
        "university": getattr(setting, "university", ""),
        "scheme": getattr(setting, "scheme", ""),
        "branch": getattr(setting, "branch", "General"),
        "academic_year": getattr(setting, "academic_year", ""),
        "semester": getattr(setting, "semester", ""),
        "subjects": getattr(setting, "subjects", []) or [],
        "ai_provider": "Google Gemini",
        "gemini_model": GEMINI_MODEL,
    }

@router.post("/")
def update_settings(
    payload: SettingsBase,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if payload.education_level not in {"School", "Engineering"}:
        raise HTTPException(status_code=422, detail="Education level must be School or Engineering.")
    if payload.education_level == "Engineering" and payload.university.strip().upper() != "VTU":
        raise HTTPException(status_code=422, detail="Only the VTU engineering curriculum is currently supported.")
    if payload.education_level == "Engineering" and not all(
        value.strip() for value in (payload.scheme, payload.branch, payload.academic_year, payload.semester)
    ):
        raise HTTPException(status_code=422, detail="VTU profile requires a verified scheme, branch, year, and semester.")

    setting = owned_query(db, StudentSetting, user).first()
    if not setting:
        setting = StudentSetting(owner_id=user.id)
        db.add(setting)

    setting.student_name = payload.student_name
    setting.target_class = payload.academic_year if payload.education_level == "Engineering" else payload.target_class
    setting.favorite_subject = payload.favorite_subject
    setting.default_response_style = payload.default_response_style
    setting.education_level = payload.education_level
    setting.university = payload.university if payload.education_level == "Engineering" else ""
    setting.scheme = payload.scheme if payload.education_level == "Engineering" else ""
    setting.branch = payload.branch if payload.education_level == "Engineering" else "General"
    setting.academic_year = payload.academic_year if payload.education_level == "Engineering" else ""
    setting.semester = payload.semester if payload.education_level == "Engineering" else ""
    setting.subjects = payload.subjects if payload.education_level == "Engineering" else []

    db.commit()
    db.refresh(setting)

    return {
        "id": setting.id,
        "student_name": setting.student_name,
        "target_class": setting.target_class,
        "favorite_subject": setting.favorite_subject,
        "default_response_style": setting.default_response_style,
        "education_level": setting.education_level,
        "university": setting.university,
        "scheme": setting.scheme,
        "branch": setting.branch,
        "academic_year": setting.academic_year,
        "semester": setting.semester,
        "subjects": setting.subjects or [],
        "ai_provider": "Google Gemini",
        "gemini_model": GEMINI_MODEL,
        "message": "Settings updated successfully."
    }

@router.post("/test-gemini")
async def test_gemini_connection(user: User = Depends(require_ai_user)):
    try:
        result = await gemini_service.test_connection()
        logger.info("Gemini connection test succeeded (model=%s).", result["model"])
        return result
    except GeminiServiceError as exc:
        logger.warning("Gemini connection test failed (model=%s): %s", GEMINI_MODEL, exc)
        raise HTTPException(status_code=503, detail=str(exc)) from exc
