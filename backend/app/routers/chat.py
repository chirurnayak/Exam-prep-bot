import json
import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.database import get_db
from app.models import ChatConversation, ChatMessage, StudentSetting
from app.schemas import ChatMessageCreate
from app.services.ollama_service import ollama_service
from app.services.rag_service import rag_service
from app.services.curriculum_service import get_scoped_document
from app.services.tutor_prompts import SUGGESTED_QUESTIONS_BY_SUBJECT

router = APIRouter(prefix="/api/chat", tags=["Chatbot"])

@router.get("/conversations")
def list_conversations(db: Session = Depends(get_db)):
    convs = db.query(ChatConversation).order_by(desc(ChatConversation.updated_at)).all()
    result = []
    for c in convs:
        msg_count = db.query(ChatMessage).filter(ChatMessage.conversation_id == c.id).count()
        result.append({
            "id": c.id,
            "title": c.title,
            "document_id": c.document_id,
            "document_name": c.document.filename if c.document else None,
            "subject": c.subject,
            "class_grade": c.class_grade,
            "education_level": c.education_level,
            "university": c.university,
            "scheme": c.scheme,
            "branch": c.branch,
            "academic_year": c.academic_year,
            "semester": c.semester,
            "response_style": c.response_style,
            "message_count": msg_count,
            "created_at": c.created_at,
            "updated_at": c.updated_at
        })
    return result

@router.post("/conversations")
def create_conversation(
    title: str = "New Study Session",
    subject: str = "Science",
    class_grade: str = "Class 10",
    response_style: str = "detailed",
    document_id: int = None,
    education_level: str = "School",
    university: str = "",
    scheme: str = "",
    branch: str = "General",
    academic_year: str = "",
    semester: str = "",
    db: Session = Depends(get_db)
):
    conv = ChatConversation(
        title=title,
        subject=subject,
        class_grade=class_grade,
        response_style=response_style,
        education_level=education_level,
        university=university,
        scheme=scheme,
        branch=branch,
        academic_year=academic_year,
        semester=semester,
        document_id=document_id
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv

@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: int, db: Session = Depends(get_db)):
    conv = db.query(ChatConversation).filter(ChatConversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    
    return {
        "id": conv.id,
        "title": conv.title,
        "document_id": conv.document_id,
        "document_name": conv.document.filename if conv.document else None,
        "subject": conv.subject,
        "class_grade": conv.class_grade,
        "education_level": conv.education_level,
        "university": conv.university,
        "scheme": conv.scheme,
        "branch": conv.branch,
        "academic_year": conv.academic_year,
        "semester": conv.semester,
        "response_style": conv.response_style,
        "created_at": conv.created_at,
        "updated_at": conv.updated_at,
        "messages": [
            {
                "id": m.id,
                "conversation_id": m.conversation_id,
                "sender": m.sender,
                "content": m.content,
                "response_style": m.response_style,
                "sources": m.sources,
                "created_at": m.created_at
            }
            for m in messages
        ]
    }

@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, db: Session = Depends(get_db)):
    conv = db.query(ChatConversation).filter(ChatConversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    db.delete(conv)
    db.commit()
    return {"message": "Conversation deleted successfully"}

@router.delete("/conversations")
def clear_all_conversations(db: Session = Depends(get_db)):
    db.query(ChatMessage).delete()
    db.query(ChatConversation).delete()
    db.commit()
    return {"message": "All conversations cleared"}

@router.get("/suggested-questions")
def get_suggested_questions(subject: str = Query("Science")):
    questions = SUGGESTED_QUESTIONS_BY_SUBJECT.get(subject, SUGGESTED_QUESTIONS_BY_SUBJECT["General"])
    return {"subject": subject, "questions": questions}

@router.post("/send")
async def send_chat_message(payload: ChatMessageCreate, db: Session = Depends(get_db)):
    """
    Non-streaming endpoint for sending messages and getting a full structured response.
    """
    conversation = None
    if payload.conversation_id:
        conversation = db.query(ChatConversation).filter(ChatConversation.id == payload.conversation_id).first()

    if not conversation:
        # Create conversation automatically if not provided
        title = payload.message[:35] + ("..." if len(payload.message) > 35 else "")
        conversation = ChatConversation(
            title=title,
            subject=payload.subject or "Science",
            class_grade=payload.class_grade or "Class 10",
            response_style=payload.response_style or "detailed",
            education_level=payload.education_level or "School",
            university=payload.university or "",
            scheme=payload.scheme or "",
            branch=payload.branch or "General",
            academic_year=payload.academic_year or "",
            semester=payload.semester or "",
            document_id=payload.document_id
        )
        db.add(conversation)
        db.commit()
        db.refresh(conversation)

    # Save user message
    user_msg = ChatMessage(
        conversation_id=conversation.id,
        sender="user",
        content=payload.message,
        response_style=payload.response_style
    )
    db.add(user_msg)
    db.commit()

    # Retrieve RAG context if document attached or specified
    doc_id = payload.document_id or conversation.document_id
    context_chunks = []
    sources = []
    if doc_id:
        get_scoped_document(
            db, doc_id,
            education_level=payload.education_level or conversation.education_level,
            class_grade=payload.class_grade or conversation.class_grade,
            university=payload.university or conversation.university,
            scheme=payload.scheme or conversation.scheme,
            branch=payload.branch or conversation.branch,
            academic_year=payload.academic_year or conversation.academic_year,
            semester=payload.semester or conversation.semester,
            subject=payload.subject or conversation.subject,
        )
        chunks = rag_service.query_relevant_chunks(payload.message, document_id=doc_id, top_k=4)
        for c in chunks:
            context_chunks.append(c)
            sources.append({
                "document": c.get("document", "Document"),
                "page": c.get("page", 1),
                "snippet": c.get("content", "")[:180] + "..."
            })

    # Fetch recent conversation history
    past_msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conversation.id)
        .order_by(ChatMessage.created_at.asc())
        .limit(8)
        .all()
    )
    history = [{"role": m.sender, "content": m.content} for m in past_msgs]

    # Get settings for Ollama configuration
    setting = db.query(StudentSetting).first()
    ollama_url = setting.ollama_url if setting else "http://localhost:11434"
    selected_model = setting.selected_model if setting else "qwen2.5:3b"

    # Build prompt
    prompt = ollama_service.build_prompt(
        question=payload.message,
        class_grade=payload.class_grade or conversation.class_grade,
        subject=payload.subject or conversation.subject,
        response_style=payload.response_style or conversation.response_style,
        education_level=payload.education_level or conversation.education_level,
        university=payload.university or conversation.university,
        scheme=payload.scheme or conversation.scheme,
        branch=payload.branch or conversation.branch,
        academic_year=payload.academic_year or conversation.academic_year,
        semester=payload.semester or conversation.semester,
        context_chunks=context_chunks,
        chat_history=history
    )

    # Generate response
    response_tokens = []
    async for token in ollama_service.generate_response_stream(
        prompt=prompt,
        model=selected_model,
        url=ollama_url,
        response_style=payload.response_style or conversation.response_style,
        document_context=bool(context_chunks)
    ):
        response_tokens.append(token)

    full_answer = "".join(response_tokens)

    # Save assistant message
    asst_msg = ChatMessage(
        conversation_id=conversation.id,
        sender="assistant",
        content=full_answer,
        response_style=payload.response_style,
        sources=sources
    )
    db.add(asst_msg)
    
    # Update conversation timestamp
    conversation.updated_at = datetime.datetime.utcnow()
    db.commit()
    db.refresh(asst_msg)

    return {
        "conversation_id": conversation.id,
        "message_id": asst_msg.id,
        "sender": "assistant",
        "content": full_answer,
        "sources": sources,
        "created_at": asst_msg.created_at
    }

@router.post("/stream")
async def stream_chat_message(payload: ChatMessageCreate, db: Session = Depends(get_db)):
    """
    Server-Sent Events (SSE) streaming endpoint for real-time typing animation.
    """
    conversation = None
    if payload.conversation_id:
        conversation = db.query(ChatConversation).filter(ChatConversation.id == payload.conversation_id).first()

    if not conversation:
        title = payload.message[:35] + ("..." if len(payload.message) > 35 else "")
        conversation = ChatConversation(
            title=title,
            subject=payload.subject or "Science",
            class_grade=payload.class_grade or "Class 10",
            response_style=payload.response_style or "detailed",
            education_level=payload.education_level or "School",
            university=payload.university or "",
            scheme=payload.scheme or "",
            branch=payload.branch or "General",
            academic_year=payload.academic_year or "",
            semester=payload.semester or "",
            document_id=payload.document_id
        )
        db.add(conversation)
        db.commit()
        db.refresh(conversation)

    conv_id = conversation.id

    # Save user message
    user_msg = ChatMessage(
        conversation_id=conv_id,
        sender="user",
        content=payload.message,
        response_style=payload.response_style
    )
    db.add(user_msg)
    db.commit()

    # Retrieve RAG context if document attached
    doc_id = payload.document_id or conversation.document_id
    context_chunks = []
    sources = []
    if doc_id:
        get_scoped_document(
            db, doc_id,
            education_level=payload.education_level or conversation.education_level,
            class_grade=payload.class_grade or conversation.class_grade,
            university=payload.university or conversation.university,
            scheme=payload.scheme or conversation.scheme,
            branch=payload.branch or conversation.branch,
            academic_year=payload.academic_year or conversation.academic_year,
            semester=payload.semester or conversation.semester,
            subject=payload.subject or conversation.subject,
        )
        chunks = rag_service.query_relevant_chunks(payload.message, document_id=doc_id, top_k=4)
        for c in chunks:
            context_chunks.append(c)
            sources.append({
                "document": c.get("document", "Document"),
                "page": c.get("page", 1),
                "snippet": c.get("content", "")[:180] + "..."
            })

    past_msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conv_id)
        .order_by(ChatMessage.created_at.asc())
        .limit(8)
        .all()
    )
    history = [{"role": m.sender, "content": m.content} for m in past_msgs]

    setting = db.query(StudentSetting).first()
    ollama_url = setting.ollama_url if setting else "http://localhost:11434"
    selected_model = setting.selected_model if setting else "qwen2.5:3b"

    prompt = ollama_service.build_prompt(
        question=payload.message,
        class_grade=payload.class_grade or conversation.class_grade,
        subject=payload.subject or conversation.subject,
        response_style=payload.response_style or conversation.response_style,
        education_level=payload.education_level or conversation.education_level,
        university=payload.university or conversation.university,
        scheme=payload.scheme or conversation.scheme,
        branch=payload.branch or conversation.branch,
        academic_year=payload.academic_year or conversation.academic_year,
        semester=payload.semester or conversation.semester,
        context_chunks=context_chunks,
        chat_history=history
    )

    async def event_generator():
        # First send metadata (sources and conversation ID)
        yield f"data: {json.dumps({'event': 'meta', 'conversation_id': conv_id, 'sources': sources})}\n\n"
        
        full_tokens = []
        async for token in ollama_service.generate_response_stream(
            prompt=prompt,
            model=selected_model,
            url=ollama_url,
            response_style=payload.response_style or conversation.response_style,
            document_context=bool(context_chunks)
        ):
            full_tokens.append(token)
            yield f"data: {json.dumps({'event': 'token', 'text': token})}\n\n"

        complete_response = "".join(full_tokens)

        # Save to database in a new session
        from app.database import SessionLocal
        save_db = SessionLocal()
        try:
            saved_asst_msg = ChatMessage(
                conversation_id=conv_id,
                sender="assistant",
                content=complete_response,
                response_style=payload.response_style,
                sources=sources
            )
            save_db.add(saved_asst_msg)
            conv_obj = save_db.query(ChatConversation).filter(ChatConversation.id == conv_id).first()
            if conv_obj:
                conv_obj.updated_at = datetime.datetime.utcnow()
            save_db.commit()
            save_db.refresh(saved_asst_msg)
            msg_id = saved_asst_msg.id
        finally:
            save_db.close()

        yield f"data: {json.dumps({'event': 'done', 'message_id': msg_id, 'complete': True})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
