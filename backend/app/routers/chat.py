import json
import datetime
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.config import MAX_IMAGE_SIZE_MB
from app.database import get_db
from app.models import ChatConversation, ChatMessage, chat_conversation_documents
from app.schemas import ChatMessageCreate, ConversationContextUpdate, ConversationDocumentsUpdate
from app.services.gemini_service import GeminiServiceError, gemini_service
from app.services.rag_service import rag_service
from app.models import Document
from app.services.tutor_prompts import IMAGE_ANALYSIS_INSTRUCTIONS, SUGGESTED_QUESTIONS_BY_SUBJECT
from app.models import User
from app.security import get_current_user, owned_query, require_ai_user

router = APIRouter(prefix="/api/chat", tags=["Chatbot"])

IMAGE_TYPES = {
    ".png": ("image/png", lambda data: data.startswith(b"\x89PNG\r\n\x1a\n")),
    ".jpg": ("image/jpeg", lambda data: data.startswith(b"\xff\xd8\xff")),
    ".jpeg": ("image/jpeg", lambda data: data.startswith(b"\xff\xd8\xff")),
    ".webp": ("image/webp", lambda data: len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"),
}
DEFAULT_IMAGE_MESSAGE = (
    "Please inspect the attached image. Identify the visible content, extract and explain readable text, "
    "and answer any visible questions."
)


def _validate_chat_image(filename: str, content_type: Optional[str], image_data: bytes) -> str:
    extension = Path(filename or "").suffix.casefold()
    image_type = IMAGE_TYPES.get(extension)
    if not image_type:
        raise HTTPException(status_code=415, detail="Only PNG, JPG, JPEG, and WEBP images are supported.")
    if not image_data:
        raise HTTPException(status_code=400, detail="The uploaded image is empty.")
    if len(image_data) > MAX_IMAGE_SIZE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail=f"Image exceeds the maximum allowed size of {MAX_IMAGE_SIZE_MB}MB.",
        )

    mime_type, signature_check = image_type
    supplied_type = (content_type or "").split(";", 1)[0].strip().casefold()
    accepted_types = {mime_type, "application/octet-stream"}
    if extension in {".jpg", ".jpeg"}:
        accepted_types.add("image/jpg")
    if supplied_type and supplied_type not in accepted_types:
        raise HTTPException(status_code=415, detail="The image file type does not match its contents.")
    if not signature_check(image_data):
        raise HTTPException(status_code=415, detail="The uploaded file is not a valid supported image.")
    return mime_type


def _conversation_documents(conversation: ChatConversation):
    documents = list(conversation.documents or [])
    if conversation.document and all(document.id != conversation.document.id for document in documents):
        documents.append(conversation.document)
    return documents


def _serialize_chat_document(document):
    return {
        "id": document.id,
        "filename": document.filename,
        "processing_status": document.processing_status,
        "chunk_count": document.chunk_count,
        "subject": document.subject,
        "class_grade": document.class_grade,
        "education_level": document.education_level,
        "university": document.university,
        "scheme": document.scheme,
        "branch": document.branch,
        "academic_year": document.academic_year,
        "semester": document.semester,
    }


def _replace_conversation_documents(
    db: Session,
    conversation: ChatConversation,
    document_ids: List[int],
    user: User,
):
    unique_ids = list(dict.fromkeys(document_ids))
    documents_by_id = {
        document.id: document
        for document in owned_query(db, Document, user).filter(Document.id.in_(unique_ids)).all()
    } if unique_ids else {}
    if len(documents_by_id) != len(unique_ids):
        raise HTTPException(status_code=404, detail="One or more selected study materials were not found.")
    documents = [documents_by_id[document_id] for document_id in unique_ids]
    if any(document.processing_status != "completed" for document in documents):
        raise HTTPException(
            status_code=409,
            detail="Study materials must finish processing successfully before they can be used in chat.",
        )
    conversation.documents = documents
    conversation.document = documents[0] if documents else None
    db.commit()
    return documents


def _update_conversation_context(conversation: ChatConversation, payload: ConversationContextUpdate):
    if payload.education_level is not None and payload.education_level not in {"School", "Engineering"}:
        raise HTTPException(status_code=422, detail="Education level must be School or Engineering.")
    for field in (
        "subject", "class_grade", "response_style", "education_level", "university",
        "scheme", "branch", "academic_year", "semester",
    ):
        value = getattr(payload, field)
        if value is not None:
            setattr(conversation, field, value)


def _retrieve_document_context(message: str, documents):
    context_chunks = []
    sources = []
    for document in documents:
        if document.processing_status != "completed":
            continue
        chunks = rag_service.query_relevant_chunks(message, document_id=document.id, top_k=4)
        for chunk in chunks:
            context_chunks.append(chunk)
            sources.append({
                "document": chunk.get("document", document.filename),
                "page": chunk.get("page", 1),
                "snippet": chunk.get("content", "")[:180] + "...",
            })
    return context_chunks, sources


def _recent_chat_history(db: Session, conversation_id: int, current_message_id: int, user: User):
    messages = (
        owned_query(db, ChatMessage, user)
        .filter(
            ChatMessage.conversation_id == conversation_id,
            ChatMessage.id != current_message_id,
        )
        .order_by(desc(ChatMessage.created_at))
        .limit(8)
        .all()
    )
    return [
        {"role": message.sender, "content": message.content}
        for message in reversed(messages)
    ]


def _prepare_conversation(payload: ChatMessageCreate, db: Session, user: User):
    conversation = None
    if payload.conversation_id:
        conversation = owned_query(db, ChatConversation, user).filter(ChatConversation.id == payload.conversation_id).first()
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")

    if not conversation:
        title = payload.message[:35] + ("..." if len(payload.message) > 35 else "")
        conversation = ChatConversation(
            owner_id=user.id,
            title=title,
            subject=payload.subject or "General",
            class_grade=payload.class_grade or "Any Level",
            education_level=payload.education_level or "General",
        )
        db.add(conversation)

    conversation.subject = payload.subject or conversation.subject or "General"
    conversation.class_grade = payload.class_grade or conversation.class_grade or "Any Level"
    conversation.response_style = payload.response_style or conversation.response_style or "detailed"
    conversation.education_level = payload.education_level or conversation.education_level or "General"
    conversation.university = payload.university or conversation.university or ""
    conversation.scheme = payload.scheme or conversation.scheme or ""
    conversation.branch = payload.branch or conversation.branch or "General"
    conversation.academic_year = payload.academic_year or conversation.academic_year or ""
    conversation.semester = payload.semester or conversation.semester or ""
    if conversation.title == "New Study Session":
        conversation.title = payload.message[:35] + ("..." if len(payload.message) > 35 else "")
    db.flush()

    requested_ids = list(payload.document_ids)
    if payload.document_id and payload.document_id not in requested_ids:
        requested_ids.append(payload.document_id)
    documents = (
        _replace_conversation_documents(db, conversation, requested_ids, user)
        if requested_ids
        else _conversation_documents(conversation)
    )
    conversation.updated_at = datetime.datetime.utcnow()
    db.commit()
    return conversation, documents


@router.get("/conversations")
def list_conversations(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    convs = owned_query(db, ChatConversation, user).order_by(desc(ChatConversation.updated_at)).all()
    result = []
    for c in convs:
        msg_count = owned_query(db, ChatMessage, user).filter(ChatMessage.conversation_id == c.id).count()
        result.append({
            "id": c.id,
            "title": c.title,
            "document_id": c.document_id,
            "document_name": c.document.filename if c.document else None,
            "document_ids": [document.id for document in _conversation_documents(c)],
            "documents": [_serialize_chat_document(document) for document in _conversation_documents(c)],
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
    subject: str = "General",
    class_grade: str = "Any Level",
    response_style: str = "detailed",
    document_id: int = None,
    education_level: str = "General",
    university: str = "",
    scheme: str = "",
    branch: str = "General",
    academic_year: str = "",
    semester: str = "",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conv = ChatConversation(
        owner_id=user.id,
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
    if document_id:
        document = owned_query(db, Document, user).filter(Document.id == document_id).first()
        if not document:
            raise HTTPException(status_code=404, detail="Study material not found.")
        conv.document = document
        conv.documents = [document]
    db.add(conv)
    db.commit()
    db.refresh(conv)
    documents = _conversation_documents(conv)
    return {
        "id": conv.id,
        "title": conv.title,
        "document_id": conv.document_id,
        "document_name": conv.document.filename if conv.document else None,
        "document_ids": [document.id for document in documents],
        "documents": [_serialize_chat_document(document) for document in documents],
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
    }

@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conv = owned_query(db, ChatConversation, user).filter(ChatConversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    messages = (
        owned_query(db, ChatMessage, user)
        .filter(ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    
    return {
        "id": conv.id,
        "title": conv.title,
        "document_id": conv.document_id,
        "document_name": conv.document.filename if conv.document else None,
        "document_ids": [document.id for document in _conversation_documents(conv)],
        "documents": [_serialize_chat_document(document) for document in _conversation_documents(conv)],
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

@router.put("/conversations/{conversation_id}/documents")
def update_conversation_documents(
    conversation_id: int,
    payload: ConversationDocumentsUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conversation = owned_query(db, ChatConversation, user).filter(ChatConversation.id == conversation_id).first()
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    _update_conversation_context(conversation, payload)
    documents = _replace_conversation_documents(db, conversation, payload.document_ids, user)
    conversation.updated_at = datetime.datetime.utcnow()
    db.commit()
    return {
        "conversation_id": conversation.id,
        "document_ids": [document.id for document in documents],
        "documents": [_serialize_chat_document(document) for document in documents],
    }

@router.patch("/conversations/{conversation_id}")
def update_conversation_context(
    conversation_id: int,
    payload: ConversationContextUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conversation = owned_query(db, ChatConversation, user).filter(ChatConversation.id == conversation_id).first()
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    _update_conversation_context(conversation, payload)
    conversation.updated_at = datetime.datetime.utcnow()
    db.commit()
    return {"conversation_id": conversation.id, "subject": conversation.subject, "class_grade": conversation.class_grade}

@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conv = owned_query(db, ChatConversation, user).filter(ChatConversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    db.delete(conv)
    db.commit()
    return {"message": "Conversation deleted successfully"}

@router.delete("/conversations")
def clear_all_conversations(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conversation_ids = [
        conversation.id
        for conversation in owned_query(db, ChatConversation, user).all()
    ]
    if conversation_ids:
        db.execute(
            chat_conversation_documents.delete().where(
                chat_conversation_documents.c.conversation_id.in_(conversation_ids)
            )
        )
        owned_query(db, ChatMessage, user).filter(
            ChatMessage.conversation_id.in_(conversation_ids)
        ).delete(synchronize_session=False)
        owned_query(db, ChatConversation, user).filter(
            ChatConversation.id.in_(conversation_ids)
        ).delete(synchronize_session=False)
    db.commit()
    return {"message": "All conversations cleared"}

@router.get("/suggested-questions")
def get_suggested_questions(
    subject: str = Query("Science"),
    user: User = Depends(get_current_user),
):
    questions = SUGGESTED_QUESTIONS_BY_SUBJECT.get(subject, SUGGESTED_QUESTIONS_BY_SUBJECT["General"])
    return {"subject": subject, "questions": questions}

@router.post("/send")
async def send_chat_message(
    payload: ChatMessageCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_ai_user),
):
    """
    Non-streaming endpoint for sending messages and getting a full structured response.
    """
    conversation, documents = _prepare_conversation(payload, db, user)

    # Save user message
    user_msg = ChatMessage(
        conversation_id=conversation.id,
        owner_id=user.id,
        sender="user",
        content=payload.message,
        response_style=payload.response_style
    )
    db.add(user_msg)
    db.commit()

    context_chunks, sources = _retrieve_document_context(payload.message, documents)

    history = _recent_chat_history(db, conversation.id, user_msg.id, user)

    prompt = gemini_service.build_chat_prompt(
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
        chat_history=history,
        document_selected=bool(documents),
    )

    try:
        full_answer = await gemini_service.generate_text(prompt)
    except GeminiServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    # Save assistant message
    asst_msg = ChatMessage(
        conversation_id=conversation.id,
        owner_id=user.id,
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

def _stream_chat_response(
    payload: ChatMessageCreate,
    db: Session,
    user: User,
    image_data: Optional[bytes] = None,
    image_mime_type: Optional[str] = None,
):
    conversation, documents = _prepare_conversation(payload, db, user)

    conv_id = conversation.id

    # Save user message
    user_msg = ChatMessage(
        conversation_id=conv_id,
        owner_id=user.id,
        sender="user",
        content=payload.message,
        response_style=payload.response_style
    )
    db.add(user_msg)
    db.commit()

    context_chunks, sources = _retrieve_document_context(payload.message, documents)

    history = _recent_chat_history(db, conv_id, user_msg.id, user)

    prompt = gemini_service.build_chat_prompt(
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
        chat_history=history,
        document_selected=bool(documents),
    )
    if image_data is not None:
        prompt = f"{prompt}{IMAGE_ANALYSIS_INSTRUCTIONS}"

    async def event_generator():
        # First send metadata (sources and conversation ID)
        yield f"data: {json.dumps({'event': 'meta', 'conversation_id': conv_id, 'sources': sources})}\n\n"
        
        full_tokens = []
        try:
            token_stream = (
                gemini_service.stream_image(prompt, image_data, image_mime_type)
                if image_data is not None and image_mime_type
                else gemini_service.stream_text(prompt)
            )
            async for token in token_stream:
                full_tokens.append(token)
                yield f"data: {json.dumps({'event': 'token', 'text': token})}\n\n"
        except GeminiServiceError as exc:
            yield f"data: {json.dumps({'event': 'error', 'message': str(exc)})}\n\n"
            return

        complete_response = "".join(full_tokens)
        if not complete_response.strip():
            yield f"data: {json.dumps({'event': 'error', 'message': 'Gemini returned an empty response. Please try again.'})}\n\n"
            return

        # Save to database in a new session
        from app.database import SessionLocal
        save_db = SessionLocal()
        try:
            saved_asst_msg = ChatMessage(
                conversation_id=conv_id,
                owner_id=user.id,
                sender="assistant",
                content=complete_response,
                response_style=payload.response_style,
                sources=sources
            )
            save_db.add(saved_asst_msg)
            conv_obj = (
                save_db.query(ChatConversation)
                .filter(
                    ChatConversation.id == conv_id,
                    ChatConversation.owner_id == user.id,
                )
                .first()
            )
            if conv_obj:
                conv_obj.updated_at = datetime.datetime.utcnow()
            save_db.commit()
            save_db.refresh(saved_asst_msg)
            msg_id = saved_asst_msg.id
        finally:
            save_db.close()

        yield f"data: {json.dumps({'event': 'done', 'message_id': msg_id, 'complete': True})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/stream")
async def stream_chat_message(
    payload: ChatMessageCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_ai_user),
):
    """Server-Sent Events (SSE) endpoint for text and selected PDF materials."""
    return _stream_chat_response(payload, db, user)


@router.post("/stream-image")
async def stream_chat_image(
    image: UploadFile = File(...),
    message: str = Form(""),
    conversation_id: Optional[int] = Form(None),
    document_id: Optional[int] = Form(None),
    document_ids: List[int] = Form(default=[]),
    subject: Optional[str] = Form(None),
    class_grade: Optional[str] = Form(None),
    response_style: Optional[str] = Form("detailed"),
    education_level: Optional[str] = Form(None),
    university: Optional[str] = Form(None),
    scheme: Optional[str] = Form(None),
    branch: Optional[str] = Form(None),
    academic_year: Optional[str] = Form(None),
    semester: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_ai_user),
):
    try:
        image_data = await image.read(MAX_IMAGE_SIZE_MB * 1024 * 1024 + 1)
    except OSError as exc:
        raise HTTPException(status_code=400, detail="Could not read the uploaded image.") from exc
    finally:
        await image.close()

    image_mime_type = _validate_chat_image(image.filename, image.content_type, image_data)
    message = message.strip() or DEFAULT_IMAGE_MESSAGE
    if len(message) > 10000:
        raise HTTPException(status_code=422, detail="Message must be 10,000 characters or fewer.")
    if len(document_ids) > 10:
        raise HTTPException(status_code=422, detail="Select no more than 10 study materials.")

    payload = ChatMessageCreate(
        message=message,
        conversation_id=conversation_id,
        document_id=document_id,
        document_ids=document_ids,
        subject=subject,
        class_grade=class_grade,
        response_style=response_style,
        education_level=education_level,
        university=university,
        scheme=scheme,
        branch=branch,
        academic_year=academic_year,
        semester=semester,
    )
    return _stream_chat_response(
        payload,
        db,
        user,
        image_data=image_data,
        image_mime_type=image_mime_type,
    )
