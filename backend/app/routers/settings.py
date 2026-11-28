from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from app.database import get_db
from app.models import StudentSetting
from app.schemas import SettingsBase
from app.services.ollama_service import ollama_service

router = APIRouter(prefix="/api/settings", tags=["Settings"])

class TestOllamaRequest(BaseModel):
    ollama_url: str

@router.get("/")
async def get_settings(db: Session = Depends(get_db)):
    setting = db.query(StudentSetting).first()
    if not setting:
        setting = StudentSetting()
        db.add(setting)
        db.commit()
        db.refresh(setting)

    ollama_health = await ollama_service.check_health(setting.ollama_url)

    return {
        "id": setting.id,
        "student_name": setting.student_name,
        "target_class": setting.target_class,
        "favorite_subject": setting.favorite_subject,
        "ollama_url": setting.ollama_url,
        "selected_model": setting.selected_model,
        "default_response_style": setting.default_response_style,
        "education_level": getattr(setting, "education_level", "School"),
        "university": getattr(setting, "university", ""),
        "scheme": getattr(setting, "scheme", ""),
        "branch": getattr(setting, "branch", "General"),
        "academic_year": getattr(setting, "academic_year", ""),
        "semester": getattr(setting, "semester", ""),
        "subjects": getattr(setting, "subjects", []) or [],
        "ollama_status": ollama_health
    }

@router.post("/")
async def update_settings(payload: SettingsBase, db: Session = Depends(get_db)):
    if payload.education_level not in {"School", "Engineering"}:
        raise HTTPException(status_code=422, detail="Education level must be School or Engineering.")
    if payload.education_level == "Engineering" and payload.university.strip().upper() != "VTU":
        raise HTTPException(status_code=422, detail="Only the VTU engineering curriculum is currently supported.")
    if payload.education_level == "Engineering" and not all(
        value.strip() for value in (payload.scheme, payload.branch, payload.academic_year, payload.semester, payload.favorite_subject)
    ):
        raise HTTPException(status_code=422, detail="VTU profile requires a verified scheme, branch, year, semester, and subject.")

    setting = db.query(StudentSetting).first()
    if not setting:
        setting = StudentSetting()
        db.add(setting)

    setting.student_name = payload.student_name
    setting.target_class = payload.academic_year if payload.education_level == "Engineering" else payload.target_class
    setting.favorite_subject = payload.favorite_subject
    setting.ollama_url = payload.ollama_url.rstrip("/")
    setting.selected_model = payload.selected_model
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

    ollama_health = await ollama_service.check_health(setting.ollama_url)

    return {
        "id": setting.id,
        "student_name": setting.student_name,
        "target_class": setting.target_class,
        "favorite_subject": setting.favorite_subject,
        "ollama_url": setting.ollama_url,
        "selected_model": setting.selected_model,
        "default_response_style": setting.default_response_style,
        "education_level": setting.education_level,
        "university": setting.university,
        "scheme": setting.scheme,
        "branch": setting.branch,
        "academic_year": setting.academic_year,
        "semester": setting.semester,
        "subjects": setting.subjects or [],
        "ollama_status": ollama_health,
        "message": "Settings updated successfully."
    }

@router.post("/test-ollama")
async def test_ollama_connection(payload: TestOllamaRequest):
    result = await ollama_service.check_health(payload.ollama_url)
    return result

@router.get("/models")
async def list_available_models(url: Optional[str] = Query(None)):
    health = await ollama_service.check_health(url)
    return {
        "connected": health.get("connected", False),
        "models": health.get("models", []),
        "message": health.get("message", "")
    }
