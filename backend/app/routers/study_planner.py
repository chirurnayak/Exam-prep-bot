from datetime import date, timedelta
from typing import List, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.database import get_db
from app.models import StudyPlan, StudyTask


router = APIRouter(prefix="/api/study-planner", tags=["Study Planner"])


class PlanCreateRequest(BaseModel):
    title: str = "My Examination Study Plan"
    education_level: str = "School"
    branch: str = "General"
    semester: str = ""
    subjects: List[str] = Field(default_factory=list)
    examination_dates: Dict[str, str] = Field(default_factory=dict)
    daily_hours: float = 2.0
    preferred_times: List[str] = Field(default_factory=lambda: ["18:00"])
    preparation_level: str = "Intermediate"
    difficult_subjects: List[str] = Field(default_factory=list)
    completed_topics: List[str] = Field(default_factory=list)
    remaining_topics: List[str] = Field(default_factory=list)
    target_score: float = 75.0


class TaskUpdateRequest(BaseModel):
    status: Optional[str] = None
    difficulty: Optional[str] = None
    task_date: Optional[str] = None
    start_time: Optional[str] = None


def serialize_plan(plan: StudyPlan):
    tasks = sorted(plan.tasks, key=lambda t: (t.task_date, t.start_time))
    return {
        "id": plan.id,
        "title": plan.title,
        "education_level": plan.education_level,
        "branch": plan.branch,
        "semester": plan.semester,
        "subjects": plan.subjects or [],
        "examination_dates": plan.examination_dates or {},
        "daily_hours": plan.daily_hours,
        "preferred_times": plan.preferred_times or [],
        "preparation_level": plan.preparation_level,
        "difficult_subjects": plan.difficult_subjects or [],
        "completed_topics": plan.completed_topics or [],
        "remaining_topics": plan.remaining_topics or [],
        "target_score": plan.target_score,
        "is_active": plan.is_active,
        "created_at": plan.created_at,
        "updated_at": plan.updated_at,
        "tasks": [
            {
                "id": task.id,
                "subject": task.subject,
                "topic": task.topic,
                "task_type": task.task_type,
                "task_date": task.task_date,
                "start_time": task.start_time,
                "duration_minutes": task.duration_minutes,
                "status": task.status,
                "difficulty": task.difficulty,
            }
            for task in tasks
        ],
    }


@router.get("/plans")
def list_plans(db: Session = Depends(get_db)):
    plans = db.query(StudyPlan).order_by(desc(StudyPlan.updated_at)).all()
    return [serialize_plan(plan) for plan in plans]


@router.post("/plans")
def generate_plan(payload: PlanCreateRequest, db: Session = Depends(get_db)):
    subjects = [subject.strip() for subject in payload.subjects if subject.strip()]
    if not subjects:
        raise HTTPException(status_code=400, detail="Select at least one subject.")

    for subject, exam_date in payload.examination_dates.items():
        try:
            date.fromisoformat(exam_date)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid examination date for {subject}.")

    plan = StudyPlan(
        title=payload.title,
        education_level=payload.education_level,
        branch=payload.branch,
        semester=payload.semester,
        subjects=subjects,
        examination_dates=payload.examination_dates,
        daily_hours=max(0.25, min(payload.daily_hours, 16.0)),
        preferred_times=payload.preferred_times or ["18:00"],
        preparation_level=payload.preparation_level,
        difficult_subjects=payload.difficult_subjects,
        completed_topics=payload.completed_topics,
        remaining_topics=payload.remaining_topics,
        target_score=payload.target_score,
    )
    db.add(plan)
    db.flush()

    start = date.today()
    total_minutes = int(plan.daily_hours * 60)
    subject_minutes = max(15, total_minutes // len(subjects))
    difficult = set(plan.difficult_subjects)

    for offset in range(21):
        day = start + timedelta(days=offset)
        remaining_minutes = total_minutes
        for index, subject in enumerate(subjects):
            if remaining_minutes <= 0:
                break
            exam_date = payload.examination_dates.get(subject)
            if exam_date:
                try:
                    exam = date.fromisoformat(exam_date)
                    if day > exam:
                        continue
                except ValueError:
                    pass

            duration = subject_minutes
            if subject in difficult:
                duration = int(subject_minutes * 1.25)
            duration = min(duration, remaining_minutes)
            preferred = payload.preferred_times[index % len(payload.preferred_times)] if payload.preferred_times else "18:00"

            topic = ""
            if payload.remaining_topics:
                topic = payload.remaining_topics[(offset + index) % len(payload.remaining_topics)]
            else:
                topic = f"{subject} revision and practice"

            task_type = "Revision" if offset % 5 == 4 else "Practice Quiz" if offset % 4 == 3 else "Study"
            db.add(StudyTask(
                plan_id=plan.id,
                subject=subject,
                topic=topic,
                task_type=task_type,
                task_date=day.isoformat(),
                start_time=preferred,
                duration_minutes=duration,
                status="pending",
                difficulty="Hard" if subject in difficult else "Medium",
            ))
            remaining_minutes -= duration

    db.commit()
    db.refresh(plan)
    return serialize_plan(plan)


@router.get("/plans/{plan_id}")
def get_plan(plan_id: int, db: Session = Depends(get_db)):
    plan = db.query(StudyPlan).filter(StudyPlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Study plan not found")
    return serialize_plan(plan)


@router.patch("/tasks/{task_id}")
def update_task(task_id: int, payload: TaskUpdateRequest, db: Session = Depends(get_db)):
    task = db.query(StudyTask).filter(StudyTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Study task not found")
    if payload.status is not None:
        task.status = payload.status
    if payload.difficulty is not None:
        task.difficulty = payload.difficulty
    if payload.task_date is not None:
        task.task_date = payload.task_date
    if payload.start_time is not None:
        task.start_time = payload.start_time
    db.commit()
    db.refresh(task)
    plan = db.query(StudyPlan).filter(StudyPlan.id == task.plan_id).first()
    return serialize_plan(plan)


@router.delete("/plans/{plan_id}")
def delete_plan(plan_id: int, db: Session = Depends(get_db)):
    plan = db.query(StudyPlan).filter(StudyPlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Study plan not found")
    db.delete(plan)
    db.commit()
    return {"message": "Study plan deleted successfully"}
