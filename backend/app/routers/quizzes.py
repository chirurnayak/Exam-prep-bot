import re
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.database import get_db
from app.models import Quiz, QuizQuestion, QuizAttempt, Document, DocumentChunk
from app.models import User
from app.schemas import QuizCreateRequest, QuizSubmitRequest
from app.services.quiz_service import QuizService
from app.services.gemini_service import GeminiServiceError
from app.services.rag_service import rag_service
from app.security import get_current_user, owned_query, require_ai_user

router = APIRouter(prefix="/api/quizzes", tags=["Quiz"])

def _quiz_documents(quiz: Quiz):
    documents = list(quiz.documents or [])
    if quiz.document and all(document.id != quiz.document.id for document in documents):
        documents.append(quiz.document)
    return documents


def _build_source_chunks(db: Session, documents: List[Document], topic: str, user: User):
    chunks_by_document = []
    for document in documents:
        rows = owned_query(db, DocumentChunk, user).filter(
            DocumentChunk.document_id == document.id
        ).order_by(DocumentChunk.chunk_index.asc()).all()
        if not rows:
            chunks_by_document.append([])
            continue

        document_chunks = []
        if topic.strip():
            relevant = rag_service.query_relevant_chunks(topic, document_id=document.id, top_k=12)
            if relevant:
                document_chunks.extend(relevant)
            else:
                topic_terms = [
                    term.casefold()
                    for term in re.findall(r"[A-Za-z0-9]+", topic)
                    if len(term) > 2
                ]
                for row in rows:
                    content = row.content or ""
                    if topic_terms and any(term in content.casefold() for term in topic_terms):
                        document_chunks.append({
                            "document": document.filename,
                            "page": row.page_number,
                            "content": content,
                        })
        else:
            document_chunks.extend({
                "document": document.filename,
                "page": row.page_number,
                "content": row.content or "",
            } for row in rows)
        chunks_by_document.append(document_chunks)

    if topic.strip() and not any(chunks_by_document):
        raise HTTPException(
            status_code=422,
            detail="The requested topic was not found in the selected PDFs. No unrelated questions were generated.",
        )
    if not any(chunks_by_document):
        raise HTTPException(
            status_code=422,
            detail="The selected PDFs contain no extractable text. Upload text-based PDFs and try again.",
        )

    max_context_chars = 60000
    selected = []
    used_chars = 0
    max_chunks = max((len(document_chunks) for document_chunks in chunks_by_document), default=0)
    for chunk_index in range(max_chunks):
        for document_chunks in chunks_by_document:
            if chunk_index >= len(document_chunks):
                continue
            chunk = document_chunks[chunk_index]
            content = str(chunk.get("content", "")).strip()
            if not content:
                continue
            if used_chars + len(content) > max_context_chars:
                remaining = max_context_chars - used_chars
                if remaining < 300:
                    return selected
                content = content[:remaining]
            selected.append({**chunk, "content": content})
            used_chars += len(content)
            if used_chars >= max_context_chars:
                return selected
    return selected


@router.get("/")
def list_quizzes(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    quizzes = owned_query(db, Quiz, user).order_by(desc(Quiz.created_at)).all()
    res = []
    for q in quizzes:
        attempt_count = owned_query(db, QuizAttempt, user).filter(QuizAttempt.quiz_id == q.id).count()
        last_attempt = (
            owned_query(db, QuizAttempt, user)
            .filter(QuizAttempt.quiz_id == q.id)
            .order_by(desc(QuizAttempt.completed_at))
            .first()
        )
        quiz_documents = _quiz_documents(q)
        res.append({
            "id": q.id,
            "title": q.title,
            "subject": q.subject,
            "class_grade": q.class_grade,
            "education_level": q.education_level,
            "university": q.university,
            "scheme": q.scheme,
            "branch": q.branch,
            "academic_year": q.academic_year,
            "semester": q.semester,
            "topic": q.topic,
            "difficulty": q.difficulty,
            "question_count": q.question_count,
            "document_id": q.document_id,
            "document_name": quiz_documents[0].filename if quiz_documents else None,
            "document_ids": [document.id for document in quiz_documents],
            "document_names": [document.filename for document in quiz_documents],
            "attempt_count": attempt_count,
            "last_score": f"{last_attempt.score}/{last_attempt.total_marks} ({last_attempt.percentage}%)" if last_attempt else None,
            "created_at": q.created_at
        })
    return res

@router.post("/generate")
async def generate_quiz(
    payload: QuizCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_ai_user),
):
    if payload.difficulty not in {"Easy", "Medium", "Hard"}:
        raise HTTPException(status_code=422, detail="Difficulty must be Easy, Medium, or Hard.")
    document_ids = list(dict.fromkeys(payload.document_ids + ([payload.document_id] if payload.document_id else [])))
    if not document_ids:
        raise HTTPException(status_code=422, detail="Upload and select at least one PDF study material.")
    documents_by_id = {
        document.id: document
        for document in owned_query(db, Document, user).filter(Document.id.in_(document_ids)).all()
    }
    if len(documents_by_id) != len(document_ids):
        raise HTTPException(status_code=404, detail="One or more selected study materials were not found.")
    documents = [documents_by_id[document_id] for document_id in document_ids]
    source_chunks = _build_source_chunks(db, documents, payload.topic, user)
    topic = payload.topic.strip() or "Entire uploaded material"
    title = payload.title or (
        f"Quiz: {topic}" if payload.topic.strip()
        else f"Study Material Quiz: {documents[0].filename}"
    )

    # Generate questions using only excerpts from the selected PDFs.
    try:
        questions_data = await QuizService.generate_quiz_questions(
            topic=payload.topic,
            subject="Study Material",
            class_grade="Any Level",
            difficulty=payload.difficulty,
            question_count=payload.question_count,
            document_ids=document_ids,
            source_chunks=source_chunks,
            question_type=payload.question_type,
            education_level="Any Level",
        )
    except GeminiServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    if not questions_data:
        raise HTTPException(status_code=500, detail="Failed to generate questions. Please try another topic.")

    # Save Quiz
    quiz = Quiz(
        title=title,
        subject="Study Material",
        class_grade="Any Level",
        topic=topic,
        difficulty=payload.difficulty,
        question_count=len(questions_data),
        document_id=documents[0].id,
        owner_id=user.id,
        education_level="Any Level",
        university="",
        scheme="",
        branch="General",
        academic_year="",
        semester="",
        question_type="mcq",
        source_verified=True,
        documents=documents,
    )
    db.add(quiz)
    db.commit()
    db.refresh(quiz)

    # Save Questions
    db_questions = []
    for qd in questions_data:
        db_q = QuizQuestion(
            quiz_id=quiz.id,
            owner_id=user.id,
            question_text=qd.get("question_text", "Question"),
            question_type=qd.get("question_type", "mcq"),
            options=qd.get("options", []),
            correct_answer=qd.get("correct_answer", ""),
            explanation=qd.get("explanation", ""),
            marks=qd.get("marks", 1)
        )
        db_questions.append(db_q)

    db.bulk_save_objects(db_questions)
    db.commit()

    # Re-fetch created questions
    saved_qs = owned_query(db, QuizQuestion, user).filter(QuizQuestion.quiz_id == quiz.id).order_by(QuizQuestion.id.asc()).all()

    return {
        "id": quiz.id,
        "title": quiz.title,
        "subject": quiz.subject,
        "class_grade": quiz.class_grade,
        "education_level": quiz.education_level,
        "university": quiz.university,
        "scheme": quiz.scheme,
        "branch": quiz.branch,
        "academic_year": quiz.academic_year,
        "semester": quiz.semester,
        "topic": quiz.topic,
        "difficulty": quiz.difficulty,
        "question_count": len(saved_qs),
        "document_id": quiz.document_id,
        "document_ids": [document.id for document in documents],
        "document_names": [document.filename for document in documents],
        "created_at": quiz.created_at,
        "questions": [
            {
                "id": q.id,
                "question_text": q.question_text,
                "question_type": q.question_type,
                "options": q.options,
                "marks": q.marks
                # Note: correct_answer & explanation are hidden during quiz taking!
            }
            for q in saved_qs
        ]
    }

@router.get("/{quiz_id}")
def get_quiz_for_taking(
    quiz_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    quiz = owned_query(db, Quiz, user).filter(Quiz.id == quiz_id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")

    questions = owned_query(db, QuizQuestion, user).filter(QuizQuestion.quiz_id == quiz_id).order_by(QuizQuestion.id.asc()).all()

    return {
        "id": quiz.id,
        "title": quiz.title,
        "subject": quiz.subject,
        "class_grade": quiz.class_grade,
        "education_level": quiz.education_level,
        "university": quiz.university,
        "scheme": quiz.scheme,
        "branch": quiz.branch,
        "academic_year": quiz.academic_year,
        "semester": quiz.semester,
        "topic": quiz.topic,
        "difficulty": quiz.difficulty,
        "question_count": len(questions),
        "document_id": quiz.document_id,
        "document_ids": [document.id for document in _quiz_documents(quiz)],
        "document_names": [document.filename for document in _quiz_documents(quiz)],
        "created_at": quiz.created_at,
        "questions": [
            {
                "id": q.id,
                "question_text": q.question_text,
                "question_type": q.question_type,
                "options": q.options,
                "marks": q.marks
            }
            for q in questions
        ]
    }

@router.post("/{quiz_id}/submit")
def submit_quiz_attempt(
    quiz_id: int,
    payload: QuizSubmitRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    quiz = owned_query(db, Quiz, user).filter(Quiz.id == quiz_id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")

    questions = owned_query(db, QuizQuestion, user).filter(QuizQuestion.quiz_id == quiz_id).all()
    user_answers_dict = {ans.question_id: ans.answer for ans in payload.answers}

    evaluation_result = QuizService.evaluate_quiz_submission(questions, user_answers_dict)

    # Save attempt
    attempt = QuizAttempt(
        quiz_id=quiz.id,
        owner_id=user.id,
        score=evaluation_result["score"],
        total_marks=evaluation_result["total_marks"],
        percentage=evaluation_result["percentage"],
        user_answers=user_answers_dict,
        evaluations=evaluation_result["evaluations"]
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    return {
        "attempt_id": attempt.id,
        "quiz_id": quiz.id,
        "quiz_title": quiz.title,
        "score": attempt.score,
        "total_marks": attempt.total_marks,
        "percentage": attempt.percentage,
        "completed_at": attempt.completed_at,
        "evaluations": attempt.evaluations
    }

@router.get("/history/all")
def get_quiz_history(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    attempts = owned_query(db, QuizAttempt, user).order_by(desc(QuizAttempt.completed_at)).all()
    res = []
    for a in attempts:
        quiz = owned_query(db, Quiz, user).filter(Quiz.id == a.quiz_id).first()
        quiz_documents = _quiz_documents(quiz) if quiz else []
        res.append({
            "id": a.id,
            "quiz_id": a.quiz_id,
            "quiz_title": quiz.title if quiz else "Quiz",
            "topic": quiz.topic if quiz else "Topic",
            "subject": quiz.subject if quiz else "General",
            "difficulty": quiz.difficulty if quiz else "Medium",
            "question_count": quiz.question_count if quiz else 0,
            "document_names": [document.filename for document in quiz_documents],
            "score": a.score,
            "total_marks": a.total_marks,
            "percentage": a.percentage,
            "completed_at": a.completed_at
        })
    return res

@router.get("/attempts/{attempt_id}")
def get_attempt_detail(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    attempt = owned_query(db, QuizAttempt, user).filter(QuizAttempt.id == attempt_id).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="Attempt not found")

    quiz = owned_query(db, Quiz, user).filter(Quiz.id == attempt.quiz_id).first()
    quiz_documents = _quiz_documents(quiz) if quiz else []

    return {
        "id": attempt.id,
        "quiz_id": attempt.quiz_id,
        "quiz_title": quiz.title if quiz else "Quiz",
        "topic": quiz.topic if quiz else "General",
        "subject": quiz.subject if quiz else "Science",
        "difficulty": quiz.difficulty if quiz else "Medium",
        "question_count": quiz.question_count if quiz else 0,
        "document_names": [document.filename for document in quiz_documents],
        "score": attempt.score,
        "total_marks": attempt.total_marks,
        "percentage": attempt.percentage,
        "completed_at": attempt.completed_at,
        "evaluations": attempt.evaluations
    }

@router.delete("/attempts/{attempt_id}")
def delete_quiz_attempt(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    attempt = owned_query(db, QuizAttempt, user).filter(QuizAttempt.id == attempt_id).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="Quiz history entry not found")

    db.delete(attempt)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not delete the quiz history entry.")

    return {"message": "Quiz history entry deleted successfully."}
