from fastapi import APIRouter, Depends, Query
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
        "ollama_status": ollama_health
    }

@router.post("/")
async def update_settings(payload: SettingsBase, db: Session = Depends(get_db)):
    setting = db.query(StudentSetting).first()
    if not setting:
        setting = StudentSetting()
        db.add(setting)

    setting.student_name = payload.student_name
    setting.target_class = payload.target_class
    setting.favorite_subject = payload.favorite_subject
    setting.ollama_url = payload.ollama_url.rstrip("/")
    setting.selected_model = payload.selected_model
    setting.default_response_style = payload.default_response_style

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
