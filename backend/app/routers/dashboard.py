from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.database import get_db
from app.models import Document, ChatMessage, ChatConversation, QuizAttempt, Quiz, StudentSetting
from app.services.ollama_service import ollama_service

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])

@router.get("/stats")
async def get_dashboard_stats(db: Session = Depends(get_db)):
    total_docs = db.query(Document).count()
    total_questions = db.query(ChatMessage).filter(ChatMessage.sender == "user").count()
    total_quizzes = db.query(QuizAttempt).count()

    # Recent conversations
    recent_convs = (
        db.query(ChatConversation)
        .order_by(desc(ChatConversation.updated_at))
        .limit(5)
        .all()
    )
    conv_list = []
    for c in recent_convs:
        last_msg = (
            db.query(ChatMessage)
            .filter(ChatMessage.conversation_id == c.id)
            .order_by(desc(ChatMessage.created_at))
            .first()
        )
        msg_count = db.query(ChatMessage).filter(ChatMessage.conversation_id == c.id).count()
        conv_list.append({
            "id": c.id,
            "title": c.title,
            "subject": c.subject,
            "class_grade": c.class_grade,
            "message_count": msg_count,
            "last_message": last_msg.content[:100] if last_msg else "No messages yet",
            "updated_at": c.updated_at
        })

    # Recent quiz attempts
    recent_attempts = (
        db.query(QuizAttempt)
        .order_by(desc(QuizAttempt.completed_at))
        .limit(5)
        .all()
    )
    attempt_list = []
    for a in recent_attempts:
        quiz = db.query(Quiz).filter(Quiz.id == a.quiz_id).first()
        attempt_list.append({
            "id": a.id,
            "quiz_id": a.quiz_id,
            "quiz_title": quiz.title if quiz else "Quiz",
            "topic": quiz.topic if quiz else "General",
            "subject": quiz.subject if quiz else "Science",
            "score": a.score,
            "total_marks": a.total_marks,
            "percentage": a.percentage,
            "completed_at": a.completed_at
        })

    # Student setting
    setting = db.query(StudentSetting).first()
    if not setting:
        setting = StudentSetting()
        db.add(setting)
        db.commit()
        db.refresh(setting)

    ollama_health = await ollama_service.check_health(setting.ollama_url)

    return {
        "total_documents": total_docs,
        "total_questions_asked": total_questions,
        "total_quizzes_completed": total_quizzes,
        "recent_conversations": conv_list,
        "recent_quiz_results": attempt_list,
        "current_settings": {
            "student_name": setting.student_name,
            "target_class": setting.target_class,
            "favorite_subject": setting.favorite_subject,
            "selected_model": setting.selected_model,
            "ollama_url": setting.ollama_url,
            "default_response_style": setting.default_response_style
        },
        "ollama_status": ollama_health
    }
