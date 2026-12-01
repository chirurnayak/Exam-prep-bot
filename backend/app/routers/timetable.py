from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import TimetableSession, StudyPlan, StudyTask, User
from app.security import get_current_user, owned_query


router = APIRouter(prefix="/api/timetable", tags=["Timetable"])


class SessionCreateRequest(BaseModel):
    title: str
    subject: str
    session_date: str
    start_time: str
    end_time: str
    session_type: str = "Study"
    color: str = "#3366ff"
    plan_task_id: Optional[int] = None


class SessionUpdateRequest(BaseModel):
    title: Optional[str] = None
    subject: Optional[str] = None
    session_date: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    status: Optional[str] = None
    color: Optional[str] = None


def serialize_session(session: TimetableSession):
    task = session.plan_task
    plan = task.plan if task else None
    document = task.source_document if task else None
    return {
        "id": session.id,
        "title": session.title,
        "subject": session.subject,
        "session_date": session.session_date,
        "start_time": session.start_time,
        "end_time": session.end_time,
        "session_type": session.session_type,
        "status": session.status,
        "color": session.color,
        "plan_task_id": session.plan_task_id,
        "plan_id": plan.id if plan else None,
        "education_level": plan.education_level if plan else None,
        "class_grade": plan.class_grade if plan else None,
        "university": plan.university if plan else None,
        "scheme": plan.scheme if plan else None,
        "branch": plan.branch if plan else None,
        "academic_year": plan.academic_year if plan else None,
        "semester": plan.semester if plan else None,
        "document_id": document.id if document else None,
        "document_name": document.filename if document else None,
        "created_at": session.created_at,
        "updated_at": session.updated_at,
    }


def parse_time(value: str):
    try:
        return datetime.strptime(value, "%H:%M")
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid time '{value}'. Use HH:MM.")


def parse_date(value: str):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid date '{value}'. Use YYYY-MM-DD.")


def ensure_no_conflict(
    db: Session,
    session_date: str,
    start_time: str,
    end_time: str,
    owner: User,
    exclude_id: Optional[int] = None,
):
    start = parse_time(start_time)
    end = parse_time(end_time)
    if end <= start:
        raise HTTPException(status_code=400, detail="End time must be after start time.")
    parse_date(session_date)

    query = owned_query(db, TimetableSession, owner).filter(TimetableSession.session_date == session_date)
    if exclude_id:
        query = query.filter(TimetableSession.id != exclude_id)
    for existing in query.all():
        other_start = parse_time(existing.start_time)
        other_end = parse_time(existing.end_time)
        if start < other_end and end > other_start:
            raise HTTPException(status_code=409, detail="This session overlaps an existing timetable session.")


@router.get("/sessions")
def list_sessions(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    sessions = owned_query(db, TimetableSession, user).order_by(
        TimetableSession.session_date.asc(), TimetableSession.start_time.asc()
    ).all()
    return [serialize_session(session) for session in sessions]


@router.post("/sessions")
def create_session(
    payload: SessionCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ensure_no_conflict(db, payload.session_date, payload.start_time, payload.end_time, user)
    if payload.plan_task_id and not owned_query(db, StudyTask, user).filter(
        StudyTask.id == payload.plan_task_id
    ).first():
        raise HTTPException(status_code=404, detail="Study task not found")
    session = TimetableSession(owner_id=user.id, **payload.model_dump())
    db.add(session)
    db.commit()
    db.refresh(session)
    return serialize_session(session)


@router.patch("/sessions/{session_id}")
def update_session(
    session_id: int,
    payload: SessionUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = owned_query(db, TimetableSession, user).filter(TimetableSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Timetable session not found")

    changes = payload.model_dump(exclude_unset=True)
    updated = {**serialize_session(session), **changes}
    ensure_no_conflict(
        db,
        updated["session_date"],
        updated["start_time"],
        updated["end_time"],
        user,
        exclude_id=session.id,
    )
    for key, value in changes.items():
        setattr(session, key, value)
    db.commit()
    db.refresh(session)
    return serialize_session(session)


@router.delete("/sessions/{session_id}")
def delete_session(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session = owned_query(db, TimetableSession, user).filter(TimetableSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Timetable session not found")
    db.delete(session)
    db.commit()
    return {"message": "Timetable session deleted"}


@router.post("/from-plan/{plan_id}")
def convert_plan_to_timetable(
    plan_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    plan = owned_query(db, StudyPlan, user).filter(StudyPlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Study plan not found")

    created = []
    for task in owned_query(db, StudyTask, user).filter(StudyTask.plan_id == plan.id).all():
        existing = owned_query(db, TimetableSession, user).filter(
            TimetableSession.plan_task_id == task.id
        ).first()
        if existing:
            continue

        start = parse_time(task.start_time)
        while True:
            end = start + timedelta(minutes=task.duration_minutes)
            if end.strftime("%H:%M") > "23:59":
                end = datetime.strptime("23:59", "%H:%M")
            try:
                ensure_no_conflict(
                    db,
                    task.task_date,
                    start.strftime("%H:%M"),
                    end.strftime("%H:%M"),
                    user,
                )
                break
            except HTTPException as exc:
                if exc.status_code != 409:
                    raise
                start = start + timedelta(minutes=30)
                if start.strftime("%H:%M") >= "23:30":
                    break
        session = TimetableSession(
            owner_id=user.id,
            title=f"{task.subject}: {task.topic}",
            subject=task.subject,
            session_date=task.task_date,
            start_time=start.strftime("%H:%M"),
            end_time=end.strftime("%H:%M"),
            session_type=task.task_type,
            status=task.status,
            plan_task_id=task.id,
            color="#3366ff" if task.difficulty != "Hard" else "#9333ea",
        )
        db.add(session)
        db.flush()
        created.append(session)

    db.commit()
    return [serialize_session(session) for session in created]
