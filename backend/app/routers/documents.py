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
            "branch": d.branch,
            "semester": d.semester,
            "document_type": d.document_type,
            "module": d.module,
            "processing_status": d.processing_status,
            "uploaded_at": d.uploaded_at
        }
        for d in docs
    ]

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
        "branch": doc.branch,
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
    branch: str = Form("General"),
    semester: str = Form(""),
    document_type: str = Form("Notes"),
    module: str = Form(""),
    db: Session = Depends(get_db)
):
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
            branch=branch,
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
            "branch": doc_record.branch,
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

    # Delete physical file
    file_path = Path(doc.file_path)
    if file_path.exists():
        try:
            file_path.unlink()
        except Exception:
            pass

    # Delete vector embeddings from ChromaDB
    rag_service.delete_document_chunks(document_id)

    # Delete from SQLite
    db.delete(doc)
    db.commit()

    return {"message": f"Document '{doc.filename}' deleted successfully."}
