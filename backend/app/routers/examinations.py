import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.config import MAX_FILE_SIZE_MB, MAX_IMAGE_SIZE_MB
from app.database import get_db
from app.models import (
    Document,
    DocumentChunk,
    Examination,
    ExaminationAnswer,
    ExaminationAttempt,
    ExaminationQuestion,
    User,
)
from app.routers.chat import _validate_chat_image
from app.schemas import ExaminationCreateRequest, ExaminationProgressRequest
from app.services.examination_service import examination_service
from app.services.gemini_service import GeminiServiceError
from app.services.pdf_service import PDFService
from app.security import get_current_user, owned_query

router = APIRouter(prefix="/api/examinations", tags=["Examinations"])

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


def _now() -> datetime.datetime:
    return datetime.datetime.utcnow()


def _safe_question(question: ExaminationQuestion, include_answers: bool = False) -> dict:
    data = {
        "id": question.id,
        "order_index": question.order_index,
        "question_text": question.question_text,
        "question_type": question.question_type,
        "options": question.options,
        "marks": question.marks,
        "source_type": question.source_type,
    }
    if include_answers:
        data.update({
            "correct_answer": question.correct_answer,
            "explanation": question.explanation,
            "marking_guide": question.marking_guide,
            "answer_source": question.answer_source,
        })
    return data


def _exam_summary(examination: Examination) -> dict:
    return {
        "id": examination.id,
        "title": examination.title,
        "subject": examination.subject,
        "topic": examination.topic,
        "difficulty": examination.difficulty,
        "question_count": len(examination.questions),
        "requested_question_count": examination.requested_question_count,
        "duration_minutes": examination.duration_minutes,
        "question_types": examination.question_types,
        "marks_per_question": examination.marks_per_question,
        "negative_marking": examination.negative_marking,
        "source_mode": examination.source_mode,
        "source_labels": examination.source_labels or [],
        "practice_mode": examination.practice_mode,
        "created_at": examination.created_at,
    }


def _attempt_payload(attempt: ExaminationAttempt) -> dict:
    examination = attempt.examination
    answers = {answer.question_id: answer for answer in attempt.answers}
    remaining_seconds = max(0, int((attempt.deadline_at - _now()).total_seconds()))
    return {
        "attempt_id": attempt.id,
        "exam": _exam_summary(examination),
        "status": attempt.status,
        "started_at": attempt.started_at,
        "deadline_at": attempt.deadline_at,
        "submitted_at": attempt.submitted_at,
        "remaining_seconds": remaining_seconds,
        "answers": [
            {
                "question_id": question.id,
                "answer": answers[question.id].answer if question.id in answers else "",
                "visited": answers[question.id].visited if question.id in answers else False,
                "marked_for_review": answers[question.id].marked_for_review if question.id in answers else False,
            }
            for question in examination.questions
        ],
        "questions": [
            _safe_question(question, include_answers=examination.practice_mode)
            for question in examination.questions
        ],
        "result": attempt.result_json,
    }


async def _finalize_attempt(
    db: Session,
    attempt: ExaminationAttempt,
    owner_id: int,
) -> ExaminationAttempt:
    if attempt.status == "submitted":
        return attempt

    now = _now()
    attempt.status = "submitted"
    attempt.submitted_at = min(now, attempt.deadline_at)
    db.commit()
    db.refresh(attempt)

    questions = sorted(attempt.examination.questions, key=lambda question: question.order_index)
    answers_by_question = {answer.question_id: answer for answer in attempt.answers}
    result = await examination_service.evaluate_submission(
        questions,
        answers_by_question,
        float(attempt.examination.negative_marking or 0),
        owner_id=owner_id,
        db=db,
    )

    result["completion_seconds"] = max(
        0,
        int(((attempt.submitted_at or now) - attempt.started_at).total_seconds()),
    )
    result["submitted_at"] = attempt.submitted_at.isoformat() + "Z" if attempt.submitted_at else None
    attempt.result_json = result
    db.commit()
    db.refresh(attempt)
    return attempt


def _source_questions(payload: ExaminationCreateRequest) -> List[dict]:
    return [question.model_dump() for question in payload.source_questions]


def _build_document_context(db: Session, documents: List[Document], user: User) -> str:
    sections = []
    remaining = 60000
    for document in documents:
        chunks = (
            owned_query(db, DocumentChunk, user)
            .filter(DocumentChunk.document_id == document.id)
            .order_by(DocumentChunk.chunk_index.asc())
            .all()
        )
        text = "\n".join(chunk.content or "" for chunk in chunks)
        if not text.strip():
            raise HTTPException(
                status_code=422,
                detail=f'"{document.filename}" contains no readable text. Upload a text-based PDF or use an image source.',
            )
        content = text[:remaining]
        sections.append(f"[Source: {document.filename}]\n{content}")
        remaining -= len(content)
        if remaining <= 0:
            break
    return "\n\n".join(sections)


def _validate_pdf_upload(filename: str, content_type: Optional[str], data: bytes) -> None:
    supplied_type = (content_type or "").split(";", 1)[0].strip().casefold()
    if Path(filename).suffix.casefold() != ".pdf":
        raise HTTPException(status_code=415, detail="Only PDF and PNG/JPG/JPEG/WEBP source files are supported.")
    if supplied_type and supplied_type not in {"application/pdf", "application/octet-stream"}:
        raise HTTPException(status_code=415, detail="The selected PDF file type does not match its contents.")
    if b"%PDF-" not in data[:1024]:
        raise HTTPException(status_code=415, detail="The uploaded file is not a valid PDF.")


async def _read_and_extract_upload(
    file: UploadFile,
    owner_id: int,
    db: Session,
) -> Tuple[str, List[dict]]:
    filename = Path(file.filename or "question-paper").name
    suffix = Path(filename).suffix.casefold()
    if suffix == ".pdf":
        max_bytes = MAX_FILE_SIZE_MB * 1024 * 1024
        data = await file.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f'"{filename}" exceeds the maximum PDF size of {MAX_FILE_SIZE_MB}MB.',
            )
        _validate_pdf_upload(filename, file.content_type, data)
        try:
            page_count, text = PDFService.extract_text_from_bytes(data)
        except ValueError as exc:
            raise HTTPException(status_code=415, detail=f'"{filename}": {exc}') from exc
        if page_count == 0:
            raise HTTPException(status_code=422, detail=f'"{filename}" contains no pages.')
        questions = await examination_service.extract_questions_from_text(
            text,
            filename,
            owner_id=owner_id,
            db=db,
        )
        return filename, questions

    if suffix not in IMAGE_SUFFIXES:
        raise HTTPException(status_code=415, detail="Only PDF and PNG/JPG/JPEG/WEBP source files are supported.")
    max_bytes = MAX_IMAGE_SIZE_MB * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f'"{filename}" exceeds the maximum image size of {MAX_IMAGE_SIZE_MB}MB.',
        )
    mime_type = _validate_chat_image(filename, file.content_type, data)
    questions = await examination_service.extract_questions_from_image(
        data,
        mime_type,
        filename,
        owner_id=owner_id,
        db=db,
    )
    return filename, questions


def _status_payload(attempt: ExaminationAttempt) -> dict:
    if attempt.status == "submitted":
        result = attempt.result_json or {}
        return {
            "attempt_id": attempt.id,
            "status": "submitted",
            "exam": _exam_summary(attempt.examination),
            "submitted_at": attempt.submitted_at,
            "result": result,
            "questions": [
                _safe_question(question, include_answers=True)
                for question in sorted(attempt.examination.questions, key=lambda item: item.order_index)
            ],
        }
    return _attempt_payload(attempt)


@router.post("/sources/preview")
async def preview_sources(
    files: List[UploadFile] = File(default=[]),
    document_ids: List[int] = Form(default=[]),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    unique_ids = list(dict.fromkeys(document_ids))
    if len(files) + len(unique_ids) > 10:
        raise HTTPException(status_code=422, detail="Select no more than 10 source files or study documents.")
    if not files and not document_ids:
        raise HTTPException(status_code=422, detail="Choose a question-paper file or an uploaded study document.")

    source_results = []
    try:
        for file in files:
            source_label, questions = await _read_and_extract_upload(file, user.id, db)
            source_results.append({"source_label": source_label, "questions": questions})

        documents_by_id = {
            document.id: document
            for document in owned_query(db, Document, user).filter(Document.id.in_(unique_ids)).all()
        }
        if len(documents_by_id) != len(unique_ids):
            raise HTTPException(status_code=404, detail="One or more selected study documents were not found.")
        for document_id in unique_ids:
            document = documents_by_id[document_id]
            text = _build_document_context(db, [document], user)
            questions = await examination_service.extract_questions_from_text(
                text,
                document.filename,
                owner_id=user.id,
                db=db,
            )
            source_results.append({"source_label": document.filename, "questions": questions})
    except HTTPException:
        raise
    except GeminiServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    count = sum(len(source["questions"]) for source in source_results)
    return {
        "sources": source_results,
        "question_count": count,
        "message": None if count else "No readable questions were extracted. Try a clearer source.",
    }


@router.get("/")
def list_examinations(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    examinations = (
        owned_query(db, Examination, user)
        .options(joinedload(Examination.questions), joinedload(Examination.attempts))
        .order_by(desc(Examination.created_at))
        .all()
    )
    summaries = []
    for examination in examinations:
        summary = _exam_summary(examination)
        summary["attempt_count"] = len(examination.attempts)
        summary["latest_attempt"] = next(
            (
                {
                    "id": attempt.id,
                    "status": attempt.status,
                    "score": (attempt.result_json or {}).get("score"),
                    "total_marks": (attempt.result_json or {}).get("total_marks"),
                    "submitted_at": attempt.submitted_at,
                }
                for attempt in sorted(
                    examination.attempts,
                    key=lambda item: item.started_at,
                    reverse=True,
                )
            ),
            None,
        )
        summaries.append(summary)
    return summaries


@router.post("/")
async def create_examination(
    payload: ExaminationCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    source_questions = _source_questions(payload)
    if payload.source_mode in {"paper_only", "similar", "mix"} and not source_questions:
        raise HTTPException(status_code=422, detail="Preview a question paper or select study material before using this source mode.")
    if payload.source_mode == "paper_only" and len(source_questions) < payload.question_count:
        raise HTTPException(
            status_code=422,
            detail=f"The source contains {len(source_questions)} readable questions, fewer than the {payload.question_count} requested. Reduce the question count or choose a mode that generates additional questions.",
        )

    document_ids = list(dict.fromkeys(payload.source_document_ids))
    documents_by_id = {
        document.id: document
        for document in owned_query(db, Document, user).filter(Document.id.in_(document_ids)).all()
    } if document_ids else {}
    if len(documents_by_id) != len(document_ids):
        raise HTTPException(status_code=404, detail="One or more selected study documents were not found.")
    documents = [documents_by_id[document_id] for document_id in document_ids]
    context_text = _build_document_context(db, documents, user) if documents else ""
    try:
        questions_data = await examination_service.build_exam_questions(
            source_mode=payload.source_mode,
            owner_id=user.id,
            db=db,
            question_count=payload.question_count,
            question_types=payload.question_types,
            difficulty=payload.difficulty,
            subject=payload.subject.strip(),
            topic=payload.topic.strip(),
            marks_per_question=payload.marks_per_question,
            source_questions=source_questions,
            context_text=context_text,
        )
    except GeminiServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if not questions_data:
        raise HTTPException(status_code=422, detail="No questions are available for this examination.")
    if any(question["question_type"] not in payload.question_types for question in questions_data):
        raise HTTPException(
            status_code=422,
            detail="The selected source contains question types that were not requested. Preview the source and select matching types.",
        )

    source_labels = list(dict.fromkeys(payload.source_labels + [document.filename for document in documents]))
    examination = Examination(
        owner_id=user.id,
        title=payload.title.strip(),
        subject=payload.subject.strip(),
        topic=payload.topic.strip(),
        difficulty=payload.difficulty,
        requested_question_count=payload.question_count,
        duration_minutes=payload.duration_minutes,
        question_types=payload.question_types,
        marks_per_question=payload.marks_per_question,
        negative_marking=payload.negative_marking,
        source_mode=payload.source_mode,
        source_document_ids=document_ids,
        source_labels=source_labels,
        practice_mode=payload.practice_mode,
    )
    db.add(examination)
    db.flush()
    for index, question_data in enumerate(questions_data):
        db.add(ExaminationQuestion(
            examination_id=examination.id,
            owner_id=user.id,
            order_index=index,
            question_text=question_data["question_text"],
            question_type=question_data["question_type"],
            options=question_data["options"],
            correct_answer=question_data["correct_answer"],
            explanation=question_data["explanation"],
            marking_guide=question_data["marking_guide"],
            marks=question_data["marks"],
            source_type=question_data["source_type"],
            answer_source=question_data["answer_source"],
        ))
    db.commit()
    db.refresh(examination)
    return {
        **_exam_summary(examination),
        "questions": [
            _safe_question(question, include_answers=False)
            for question in sorted(examination.questions, key=lambda item: item.order_index)
        ],
    }


@router.get("/detail/{examination_id}")
def get_examination(
    examination_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    examination = (
        owned_query(db, Examination, user)
        .options(joinedload(Examination.questions))
        .filter(Examination.id == examination_id)
        .first()
    )
    if not examination:
        raise HTTPException(status_code=404, detail="Examination not found.")
    return {
        **_exam_summary(examination),
        "questions": [
            _safe_question(question, include_answers=False)
            for question in sorted(examination.questions, key=lambda item: item.order_index)
        ],
    }


async def _new_attempt(db: Session, examination: Examination, user: User) -> ExaminationAttempt:
    now = _now()
    active_attempt = (
        owned_query(db, ExaminationAttempt, user)
        .options(joinedload(ExaminationAttempt.examination).joinedload(Examination.questions),
                 joinedload(ExaminationAttempt.answers))
        .filter(
            ExaminationAttempt.examination_id == examination.id,
            ExaminationAttempt.status == "active",
        )
        .order_by(desc(ExaminationAttempt.started_at))
        .first()
    )
    if active_attempt:
        if active_attempt.deadline_at > now:
            return active_attempt
        await _finalize_attempt(db, active_attempt, user.id)

    attempt = ExaminationAttempt(
        examination_id=examination.id,
        owner_id=user.id,
        status="active",
        started_at=now,
        deadline_at=now + datetime.timedelta(minutes=examination.duration_minutes),
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return (
        db.query(ExaminationAttempt)
        .options(joinedload(ExaminationAttempt.examination).joinedload(Examination.questions),
                 joinedload(ExaminationAttempt.answers))
        .filter(ExaminationAttempt.id == attempt.id, ExaminationAttempt.owner_id == user.id)
        .first()
    )


@router.post("/{examination_id}/start")
async def start_examination(
    examination_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    examination = (
        owned_query(db, Examination, user)
        .options(joinedload(Examination.questions))
        .filter(Examination.id == examination_id)
        .first()
    )
    if not examination:
        raise HTTPException(status_code=404, detail="Examination not found.")
    if not examination.questions:
        raise HTTPException(status_code=422, detail="This examination has no questions.")
    attempt = await _new_attempt(db, examination, user)
    return _attempt_payload(attempt)


async def _get_attempt_or_404(db: Session, attempt_id: int, user: User) -> ExaminationAttempt:
    attempt = (
        owned_query(db, ExaminationAttempt, user)
        .options(
            joinedload(ExaminationAttempt.examination).joinedload(Examination.questions),
            joinedload(ExaminationAttempt.answers),
        )
        .filter(ExaminationAttempt.id == attempt_id)
        .first()
    )
    if not attempt:
        raise HTTPException(status_code=404, detail="Examination attempt not found.")
    return attempt


@router.get("/attempts/{attempt_id}")
async def get_attempt(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    attempt = await _get_attempt_or_404(db, attempt_id, user)
    if attempt.status == "active" and _now() >= attempt.deadline_at:
        attempt = await _finalize_attempt(db, attempt, user.id)
    return _status_payload(attempt)


@router.patch("/attempts/{attempt_id}/progress")
async def save_progress(
    attempt_id: int,
    payload: ExaminationProgressRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    attempt = await _get_attempt_or_404(db, attempt_id, user)
    if attempt.status != "active":
        raise HTTPException(status_code=409, detail="This examination has already been submitted and is read-only.")
    if _now() >= attempt.deadline_at:
        await _finalize_attempt(db, attempt, user.id)
        raise HTTPException(status_code=409, detail="The examination time has expired and the attempt was submitted.")

    question_ids = {question.id for question in attempt.examination.questions}
    submitted_ids = {entry.question_id for entry in payload.answers}
    visited_ids = set(payload.visited_question_ids)
    review_ids = set(payload.review_question_ids)
    if not submitted_ids.issubset(question_ids) or not visited_ids.issubset(question_ids) or not review_ids.issubset(question_ids):
        raise HTTPException(status_code=422, detail="Progress contains a question that does not belong to this examination.")
    if len(submitted_ids) != len(payload.answers):
        raise HTTPException(status_code=422, detail="Progress contains duplicate answers for a question.")

    answers_by_question = {answer.question_id: answer for answer in attempt.answers}
    for entry in payload.answers:
        answer = answers_by_question.get(entry.question_id)
        if answer is None:
            answer = ExaminationAnswer(
                attempt_id=attempt.id,
                owner_id=user.id,
                question_id=entry.question_id,
                answer=entry.answer,
            )
            db.add(answer)
            answers_by_question[entry.question_id] = answer
        else:
            answer.answer = entry.answer

    for question_id in visited_ids | review_ids:
        answer = answers_by_question.get(question_id)
        if answer is None:
            answer = ExaminationAnswer(
                attempt_id=attempt.id,
                owner_id=user.id,
                question_id=question_id,
                answer="",
            )
            db.add(answer)
            answers_by_question[question_id] = answer
        answer.visited = True
    for question_id, answer in answers_by_question.items():
        answer.marked_for_review = question_id in review_ids
    db.commit()
    return {
        "saved": True,
        "saved_at": _now(),
        "remaining_seconds": max(0, int((attempt.deadline_at - _now()).total_seconds())),
    }


@router.post("/attempts/{attempt_id}/submit")
async def submit_examination(
    attempt_id: int,
    payload: Optional[ExaminationProgressRequest] = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    attempt = await _get_attempt_or_404(db, attempt_id, user)
    if attempt.status == "submitted":
        return _status_payload(attempt)
    if payload is not None:
        await save_progress(attempt_id, payload, db, user)
        attempt = await _get_attempt_or_404(db, attempt_id, user)
    attempt = await _finalize_attempt(db, attempt, user.id)
    return _status_payload(attempt)


@router.post("/attempts/{attempt_id}/reevaluate")
async def reevaluate_attempt(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    attempt = await _get_attempt_or_404(db, attempt_id, user)
    if attempt.status != "submitted":
        raise HTTPException(status_code=409, detail="Only submitted examinations can be reevaluated.")

    questions = sorted(attempt.examination.questions, key=lambda question: question.order_index)
    answers_by_question = {answer.question_id: answer for answer in attempt.answers}
    result = await examination_service.evaluate_submission(
        questions,
        answers_by_question,
        float(attempt.examination.negative_marking or 0),
        owner_id=user.id,
        db=db,
    )
    previous_result = attempt.result_json or {}
    result["completion_seconds"] = previous_result.get("completion_seconds", 0)
    result["submitted_at"] = attempt.submitted_at.isoformat() + "Z" if attempt.submitted_at else None
    attempt.result_json = result
    db.commit()
    db.refresh(attempt)
    return _status_payload(attempt)


@router.get("/history")
def examination_history(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    attempts = (
        owned_query(db, ExaminationAttempt, user)
        .options(joinedload(ExaminationAttempt.examination))
        .filter(ExaminationAttempt.status == "submitted")
        .order_by(desc(ExaminationAttempt.submitted_at))
        .all()
    )
    return [
        {
            "attempt_id": attempt.id,
            "exam_id": attempt.examination_id,
            "title": attempt.examination.title,
            "subject": attempt.examination.subject,
            "question_count": len(attempt.examination.questions),
            "duration_minutes": attempt.examination.duration_minutes,
            "score": (attempt.result_json or {}).get("score", 0),
            "total_marks": (attempt.result_json or {}).get("total_marks", 0),
            "accuracy": (attempt.result_json or {}).get("accuracy", 0),
            "submitted_at": attempt.submitted_at,
            "completion_seconds": (attempt.result_json or {}).get("completion_seconds", 0),
        }
        for attempt in attempts
    ]


@router.post("/attempts/{attempt_id}/retry")
async def retry_examination(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    previous_attempt = await _get_attempt_or_404(db, attempt_id, user)
    if previous_attempt.status != "submitted":
        raise HTTPException(status_code=409, detail="Submit the active examination before retrying it.")
    examination = previous_attempt.examination
    new_attempt = await _new_attempt(db, examination, user)
    return _attempt_payload(new_attempt)
