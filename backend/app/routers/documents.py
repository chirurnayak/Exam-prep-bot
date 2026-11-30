import shutil
import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.database import get_db
from app.models import Document, DocumentChunk
from app.config import UPLOADS_DIR, MAX_FILE_SIZE_MB
from app.services.pdf_service import PDFService
from app.services.rag_service import rag_service

router = APIRouter(prefix="/api/documents", tags=["Study Materials"])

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
    db: Session = Depends(get_db)
):
    query = db.query(Document)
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
    db: Session = Depends(get_db)
):
    query = db.query(Document).filter(Document.education_level == education_level)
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
def get_document_details(document_id: int, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    
    chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == document_id).order_by(DocumentChunk.chunk_index.asc()).limit(15).all()
    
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
    db: Session = Depends(get_db)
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

    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    # Generate unique filename on disk
    clean_filename = Path(file.filename).name
    unique_name = f"{uuid.uuid4().hex[:8]}_{clean_filename}"
    saved_path = UPLOADS_DIR / unique_name

    try:
        # Save file to disk
        with open(saved_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        file_size = saved_path.stat().st_size
        valid, msg = PDFService.validate_file(saved_path, file_size)
        if not valid:
            if saved_path.exists():
                saved_path.unlink()
            raise HTTPException(status_code=400, detail=msg)

        # Extract text and chunk using PyMuPDF
        page_count, chunks_data, _ = PDFService.extract_text_and_chunks(saved_path)

        if not chunks_data:
            # File might be scanned or image-only
            # Still record document with notice
            page_count = max(page_count, 1)

        # Save document record in SQLite
        doc_record = Document(
            filename=clean_filename,
            file_path=str(saved_path),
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
        db.commit()
        db.refresh(doc_record)

        # Save chunks in SQLite
        db_chunks = []
        for c in chunks_data:
            db_chunks.append(DocumentChunk(
                document_id=doc_record.id,
                chunk_index=c["chunk_index"],
                page_number=c["page_number"],
                content=c["content"]
            ))
        if db_chunks:
            db.bulk_save_objects(db_chunks)
            db.commit()

        # Embed and index into ChromaDB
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

    except Exception as e:
        if saved_path.exists():
            try:
                saved_path.unlink()
            except Exception:
                pass
        raise HTTPException(status_code=500, detail=f"Failed to process PDF: {str(e)}")

@router.delete("/{document_id}")
def delete_document(document_id: int, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    file_path = Path(doc.file_path)
    if file_path.exists() and not file_path.is_file():
        raise HTTPException(status_code=409, detail="Stored PDF path is not a file.")

    try:
        rag_service.delete_document_chunks(document_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not remove document embeddings: {str(exc)}")

    if file_path.exists():
        try:
            file_path.unlink()
        except OSError as exc:
            raise HTTPException(status_code=409, detail=f"Could not remove stored PDF: {exc}")

    # ORM cascades remove DocumentChunk rows and chat/quiz document associations.
    db.delete(doc)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not remove the document database record.")

    return {"message": f"Document '{doc.filename}' deleted successfully."}
