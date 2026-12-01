from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.database import get_db
from app.models import Document, ChatMessage, ChatConversation, QuizAttempt, Quiz, StudentSetting
from app.models import User
from app.security import get_current_user, owned_query

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])

@router.get("/stats")
def get_dashboard_stats(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    total_docs = owned_query(db, Document, user).count()
    total_questions = owned_query(db, ChatMessage, user).filter(ChatMessage.sender == "user").count()
    total_quizzes = owned_query(db, QuizAttempt, user).count()

    # Recent conversations
    recent_convs = (
        owned_query(db, ChatConversation, user)
        .order_by(desc(ChatConversation.updated_at))
        .limit(5)
        .all()
    )
    conv_list = []
    for c in recent_convs:
        last_msg = (
            owned_query(db, ChatMessage, user)
            .filter(ChatMessage.conversation_id == c.id)
            .order_by(desc(ChatMessage.created_at))
            .first()
        )
        msg_count = owned_query(db, ChatMessage, user).filter(ChatMessage.conversation_id == c.id).count()
        conv_list.append({
            "id": c.id,
            "title": c.title,
            "subject": c.subject,
            "class_grade": c.class_grade,
            "message_count": msg_count,
            "last_message": (
                last_msg.content
                if last_msg and last_msg.sender == "assistant"
                else last_msg.content[:100]
                if last_msg
                else "No messages yet"
            ),
            "last_message_sender": last_msg.sender if last_msg else None,
            "updated_at": c.updated_at
        })

    # Recent quiz attempts
    recent_attempts = (
        owned_query(db, QuizAttempt, user)
        .order_by(desc(QuizAttempt.completed_at))
        .limit(5)
        .all()
    )
    attempt_list = []
    for a in recent_attempts:
        quiz = owned_query(db, Quiz, user).filter(Quiz.id == a.quiz_id).first()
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
    setting = owned_query(db, StudentSetting, user).first()
    if not setting:
        setting = StudentSetting(owner_id=user.id)
        db.add(setting)
        db.commit()
        db.refresh(setting)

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
            "default_response_style": setting.default_response_style
        },
    }
