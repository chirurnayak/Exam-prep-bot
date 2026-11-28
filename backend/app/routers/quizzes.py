from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.database import get_db
from app.models import Quiz, QuizQuestion, QuizAttempt, StudentSetting, Document
from app.schemas import QuizCreateRequest, QuizSubmitRequest
from app.services.quiz_service import QuizService
from app.services.curriculum_service import get_scoped_document

router = APIRouter(prefix="/api/quizzes", tags=["Quiz"])

@router.get("/")
def list_quizzes(db: Session = Depends(get_db)):
    quizzes = db.query(Quiz).order_by(desc(Quiz.created_at)).all()
    res = []
    for q in quizzes:
        attempt_count = db.query(QuizAttempt).filter(QuizAttempt.quiz_id == q.id).count()
        last_attempt = (
            db.query(QuizAttempt)
            .filter(QuizAttempt.quiz_id == q.id)
            .order_by(desc(QuizAttempt.completed_at))
            .first()
        )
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
            "document_name": q.document.filename if q.document else None,
            "attempt_count": attempt_count,
            "last_score": f"{last_attempt.score}/{last_attempt.total_marks} ({last_attempt.percentage}%)" if last_attempt else None,
            "created_at": q.created_at
        })
    return res

@router.post("/generate")
async def generate_quiz(payload: QuizCreateRequest, db: Session = Depends(get_db)):
    setting = db.query(StudentSetting).first()
    ollama_url = setting.ollama_url if setting else "http://localhost:11434"
    selected_model = setting.selected_model if setting else "qwen2.5:3b"

    title = payload.title or f"{payload.subject} Quiz: {payload.topic}"
    if payload.document_id:
        get_scoped_document(
            db, payload.document_id,
            education_level=payload.education_level,
            class_grade=payload.class_grade,
            university=payload.university,
            scheme=payload.scheme,
            branch=payload.branch,
            academic_year=payload.academic_year,
            semester=payload.semester,
            subject=payload.subject,
        )

    # Generate questions via LLM / RAG / Curriculum generator
    try:
        questions_data = await QuizService.generate_quiz_questions(
            topic=payload.topic,
            subject=payload.subject,
            class_grade=payload.class_grade,
            difficulty=payload.difficulty,
            question_count=payload.question_count,
            document_id=payload.document_id,
            question_type=payload.question_type,
            education_level=payload.education_level,
            university=payload.university,
            scheme=payload.scheme,
            branch=payload.branch,
            academic_year=payload.academic_year,
            semester=payload.semester,
            ollama_url=ollama_url,
            model_name=selected_model
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    if not questions_data:
        raise HTTPException(status_code=500, detail="Failed to generate questions. Please try another topic.")

    # Save Quiz
    quiz = Quiz(
        title=title,
        subject=payload.subject,
        class_grade=payload.class_grade,
        topic=payload.topic,
        difficulty=payload.difficulty,
        question_count=len(questions_data),
        document_id=payload.document_id,
        education_level=payload.education_level,
        university=payload.university,
        scheme=payload.scheme,
        branch=payload.branch,
        academic_year=payload.academic_year,
        semester=payload.semester,
        question_type=payload.question_type,
        source_verified=bool(payload.document_id)
    )
    db.add(quiz)
    db.commit()
    db.refresh(quiz)

    # Save Questions
    db_questions = []
    for qd in questions_data:
        db_q = QuizQuestion(
            quiz_id=quiz.id,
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
    saved_qs = db.query(QuizQuestion).filter(QuizQuestion.quiz_id == quiz.id).order_by(QuizQuestion.id.asc()).all()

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
def get_quiz_for_taking(quiz_id: int, db: Session = Depends(get_db)):
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")

    questions = db.query(QuizQuestion).filter(QuizQuestion.quiz_id == quiz_id).order_by(QuizQuestion.id.asc()).all()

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
def submit_quiz_attempt(quiz_id: int, payload: QuizSubmitRequest, db: Session = Depends(get_db)):
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")

    questions = db.query(QuizQuestion).filter(QuizQuestion.quiz_id == quiz_id).all()
    user_answers_dict = {ans.question_id: ans.answer for ans in payload.answers}

    evaluation_result = QuizService.evaluate_quiz_submission(questions, user_answers_dict)

    # Save attempt
    attempt = QuizAttempt(
        quiz_id=quiz.id,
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
def get_quiz_history(db: Session = Depends(get_db)):
    attempts = db.query(QuizAttempt).order_by(desc(QuizAttempt.completed_at)).all()
    res = []
    for a in attempts:
        quiz = db.query(Quiz).filter(Quiz.id == a.quiz_id).first()
        res.append({
            "id": a.id,
            "quiz_id": a.quiz_id,
            "quiz_title": quiz.title if quiz else "Quiz",
            "topic": quiz.topic if quiz else "Topic",
            "subject": quiz.subject if quiz else "General",
            "difficulty": quiz.difficulty if quiz else "Medium",
            "score": a.score,
            "total_marks": a.total_marks,
            "percentage": a.percentage,
            "completed_at": a.completed_at
        })
    return res

@router.get("/attempts/{attempt_id}")
def get_attempt_detail(attempt_id: int, db: Session = Depends(get_db)):
    attempt = db.query(QuizAttempt).filter(QuizAttempt.id == attempt_id).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="Attempt not found")

    quiz = db.query(Quiz).filter(Quiz.id == attempt.quiz_id).first()

    return {
        "id": attempt.id,
        "quiz_id": attempt.quiz_id,
        "quiz_title": quiz.title if quiz else "Quiz",
        "topic": quiz.topic if quiz else "General",
        "subject": quiz.subject if quiz else "Science",
        "difficulty": quiz.difficulty if quiz else "Medium",
        "score": attempt.score,
        "total_marks": attempt.total_marks,
        "percentage": attempt.percentage,
        "completed_at": attempt.completed_at,
        "evaluations": attempt.evaluations
    }
