import logging
import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.database import get_db
from app.models import Document, DocumentChunk
from app.models import User
from app.config import MAX_FILE_SIZE_MB
from app.services.pdf_service import PDFService
from app.services.rag_service import rag_service
from app.services.document_storage import document_storage
from app.security import get_current_user, owned_query

router = APIRouter(prefix="/api/documents", tags=["Study Materials"])
logger = logging.getLogger(__name__)

@router.get("/")
def list_documents(
    search: str = None,
    subject: str = None,
    branch: str = None,
    semester: str = None,
    education_level: str = None,
    university: str = None,
    scheme: str = None,
    academic_year: str = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = owned_query(db, Document, user)
    if search:
        query = query.filter(Document.filename.ilike(f"%{search}%"))
    if subject:
        query = query.filter(Document.subject == subject)
    if branch:
        query = query.filter(Document.branch == branch)
    if semester:
        query = query.filter(Document.semester == semester)
    if education_level:
        query = query.filter(Document.education_level == education_level)
    if university:
        query = query.filter(Document.university == university)
    if scheme:
        query = query.filter(Document.scheme == scheme)
    if academic_year:
        query = query.filter(Document.academic_year == academic_year)
    docs = query.order_by(desc(Document.uploaded_at)).all()
    return [
        {
            "id": d.id,
            "filename": d.filename,
            "file_size": d.file_size,
            "page_count": d.page_count,
            "chunk_count": d.chunk_count,
            "subject": d.subject,
            "class_grade": d.class_grade,
            "education_level": d.education_level,
            "university": d.university,
            "scheme": d.scheme,
            "branch": d.branch,
            "academic_year": d.academic_year,
            "semester": d.semester,
            "document_type": d.document_type,
            "module": d.module,
            "processing_status": d.processing_status,
            "uploaded_at": d.uploaded_at
        }
        for d in docs
    ]

@router.get("/subjects")
def list_document_subjects(
    education_level: str,
    university: str = None,
    scheme: str = None,
    branch: str = None,
    academic_year: str = None,
    semester: str = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = owned_query(db, Document, user).filter(Document.education_level == education_level)
    for field, value in (
        (Document.university, university),
        (Document.scheme, scheme),
        (Document.branch, branch),
        (Document.academic_year, academic_year),
        (Document.semester, semester),
    ):
        if value:
            query = query.filter(field == value)
    documents = query.order_by(Document.subject.asc(), Document.uploaded_at.desc()).all()
    subjects = {}
    for document in documents:
        if document.subject and document.subject not in subjects:
            subjects[document.subject] = {
                "subject": document.subject,
                "document_id": document.id,
                "filename": document.filename,
            }
    return list(subjects.values())

@router.get("/{document_id}")
def get_document_details(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    doc = owned_query(db, Document, user).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    
    chunks = owned_query(db, DocumentChunk, user).filter(DocumentChunk.document_id == document_id).order_by(DocumentChunk.chunk_index.asc()).limit(15).all()
    
    return {
        "id": doc.id,
        "filename": doc.filename,
        "file_size": doc.file_size,
        "page_count": doc.page_count,
        "chunk_count": doc.chunk_count,
        "subject": doc.subject,
        "class_grade": doc.class_grade,
        "education_level": doc.education_level,
        "university": doc.university,
        "scheme": doc.scheme,
        "branch": doc.branch,
        "academic_year": doc.academic_year,
        "semester": doc.semester,
        "document_type": doc.document_type,
        "module": doc.module,
        "processing_status": doc.processing_status,
        "uploaded_at": doc.uploaded_at,
        "chunks_preview": [
            {
                "id": c.id,
                "chunk_index": c.chunk_index,
                "page_number": c.page_number,
                "content": c.content
            }
            for c in chunks
        ]
    }

@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    subject: str = Form("Science"),
    class_grade: str = Form("Class 10"),
    education_level: str = Form("School"),
    university: str = Form(""),
    scheme: str = Form(""),
    branch: str = Form("General"),
    academic_year: str = Form(""),
    semester: str = Form(""),
    document_type: str = Form("Notes"),
    module: str = Form(""),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if education_level not in {"School", "Engineering"}:
        raise HTTPException(status_code=422, detail="Education level must be School or Engineering.")
    if education_level == "Engineering":
        if university.strip().upper() != "VTU":
            raise HTTPException(status_code=422, detail="Engineering materials must use the VTU curriculum.")
        if not all(value.strip() for value in (scheme, branch, academic_year, semester, subject)):
            raise HTTPException(status_code=422, detail="VTU uploads require scheme, branch, year, semester, and subject from the official syllabus.")
        class_grade = academic_year
    else:
        university = ""
        scheme = ""
        branch = "General"
        academic_year = ""
        semester = ""
        if class_grade not in {f"Class {grade}" for grade in range(6, 13)}:
            raise HTTPException(status_code=422, detail="School materials must use an NCERT class from 6 to 12.")

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    # Generate a unique local filename or Cloud Storage object name.
    clean_filename = Path(file.filename).name
    unique_name = f"{uuid.uuid4().hex[:8]}_{clean_filename}"
    stored_path = None
    try:
        pdf_data = await file.read(MAX_FILE_SIZE_MB * 1024 * 1024 + 1)
        file_size = len(pdf_data)
        if file_size > MAX_FILE_SIZE_MB * 1024 * 1024:
            raise HTTPException(
                status_code=400,
                detail=f"File size exceeds maximum allowed limit of {MAX_FILE_SIZE_MB}MB.",
            )
        page_count, chunks_data, _ = PDFService.extract_text_and_chunks_from_bytes(pdf_data)

        if not chunks_data:
            # File might be scanned or image-only
            # Still record document with notice
            page_count = max(page_count, 1)

        stored_path = document_storage.save_pdf(unique_name, pdf_data)
        doc_record = Document(
            filename=clean_filename,
            owner_id=user.id,
            file_path=stored_path,
            file_size=file_size,
            page_count=page_count,
            chunk_count=len(chunks_data),
            subject=subject,
            class_grade=class_grade,
            education_level=education_level,
            university=university,
            scheme=scheme,
            branch=branch,
            academic_year=academic_year,
            semester=semester,
            document_type=document_type,
            module=module,
            processing_status="completed" if chunks_data else "needs_review"
        )
        db.add(doc_record)
        db.flush()

        db_chunks = []
        for c in chunks_data:
            db_chunks.append(DocumentChunk(
                document_id=doc_record.id,
                owner_id=user.id,
                chunk_index=c["chunk_index"],
                page_number=c["page_number"],
                content=c["content"]
            ))
        if db_chunks:
            db.add_all(db_chunks)
        db.commit()
        db.refresh(doc_record)

        # Embed and index into the configured vector store.
        if chunks_data:
            rag_service.add_document_chunks(
                document_id=doc_record.id,
                filename=clean_filename,
                chunks=chunks_data
            )

        return {
            "id": doc_record.id,
            "filename": doc_record.filename,
            "file_size": doc_record.file_size,
            "page_count": doc_record.page_count,
            "chunk_count": doc_record.chunk_count,
            "subject": doc_record.subject,
            "class_grade": doc_record.class_grade,
            "education_level": doc_record.education_level,
            "university": doc_record.university,
            "scheme": doc_record.scheme,
            "branch": doc_record.branch,
            "academic_year": doc_record.academic_year,
            "semester": doc_record.semester,
            "document_type": doc_record.document_type,
            "module": doc_record.module,
            "processing_status": doc_record.processing_status,
            "message": f"Successfully processed {page_count} pages and created {len(chunks_data)} knowledge chunks."
        }

    except HTTPException:
        db.rollback()
        if stored_path:
            try:
                document_storage.delete_pdf(stored_path)
            except Exception:
                logger.exception("Could not remove a partially saved study PDF.")
        raise
    except ValueError as e:
        db.rollback()
        if stored_path:
            try:
                document_storage.delete_pdf(stored_path)
            except Exception:
                logger.exception("Could not remove a partially saved study PDF.")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        db.rollback()
        if stored_path:
            try:
                document_storage.delete_pdf(stored_path)
            except Exception:
                logger.exception("Could not remove a partially saved study PDF.")
        raise HTTPException(status_code=500, detail=f"Failed to process PDF: {str(e)}")

@router.delete("/{document_id}")
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    doc = owned_query(db, Document, user).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        rag_service.delete_document_chunks(document_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not remove document embeddings: {str(exc)}")

    try:
        document_storage.delete_pdf(doc.file_path)
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=409, detail=f"Could not remove stored PDF: {exc}")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not remove stored PDF: {exc}")

    # ORM cascades remove DocumentChunk rows and chat/quiz document associations.
    db.delete(doc)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not remove the document database record.")

    return {"message": f"Document '{doc.filename}' deleted successfully."}
