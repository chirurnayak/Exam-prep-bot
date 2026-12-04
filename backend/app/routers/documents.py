import asyncio
import logging
import mimetypes
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy import and_, desc, or_
from starlette.concurrency import run_in_threadpool
from app.database import get_db
from app.models import Document, DocumentChunk
from app.models import User
from app.config import MAX_FILE_SIZE_MB
from app.services.pdf_service import DocumentFileError, PDFService
from app.services.rag_service import rag_service
from app.services.document_storage import document_storage
from app.security import get_current_user, owned_query

router = APIRouter(prefix="/api/documents", tags=["Study Materials"])
logger = logging.getLogger(__name__)
_document_processing_executor = ThreadPoolExecutor(
    max_workers=2,
    thread_name_prefix="study-material",
)
_document_processing_futures: dict[int, Future] = {}
_document_processing_futures_lock = threading.RLock()
_max_queued_document_processing = 100
_stale_processing_after = timedelta(minutes=15)


def _document_processing_error(document: Document):
    metadata = document.metadata_json or {}
    return metadata.get("processing_error") if isinstance(metadata, dict) else None


def _serialize_document(document: Document, *, duplicate: bool = False):
    result = {
        "id": document.id,
        "filename": document.filename,
        "file_size": document.file_size,
        "page_count": document.page_count,
        "chunk_count": document.chunk_count,
        "subject": document.subject,
        "class_grade": document.class_grade,
        "education_level": document.education_level,
        "university": document.university,
        "scheme": document.scheme,
        "branch": document.branch,
        "academic_year": document.academic_year,
        "semester": document.semester,
        "document_type": document.document_type,
        "module": document.module,
        "processing_status": document.processing_status,
        "processing_error": _document_processing_error(document),
        "uploaded_at": document.uploaded_at,
    }
    if duplicate:
        result["duplicate"] = True
    return result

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
    return [_serialize_document(document) for document in docs]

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
        "processing_error": _document_processing_error(doc),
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

def _mark_document_failed(
    document_id: int,
    message: str,
    processing_started_at: datetime,
    *,
    allow_waiting: bool = False,
) -> None:
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        processing_claim = and_(
            Document.processing_status == "processing",
            Document.processing_started_at == processing_started_at,
        )
        state_filter = (
            or_(processing_claim, Document.processing_status == "waiting")
            if allow_waiting
            else processing_claim
        )
        db.query(Document).filter(
            Document.id == document_id,
            state_filter,
        ).update(
            {
                Document.processing_status: "failed",
                Document.processing_started_at: None,
                Document.metadata_json: {"processing_error": message},
            },
            synchronize_session=False,
        )
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Could not mark study material %s as failed.", document_id)
    finally:
        db.close()


def _finish_document_processing(document_id: int, future: Future) -> None:
    try:
        future.result()
    except Exception:
        logger.exception("Unexpected study-material processing error for document %s.", document_id)
        from app.database import SessionLocal

        db = SessionLocal()
        try:
            db.query(Document).filter(
                Document.id == document_id,
                Document.processing_status.in_(("waiting", "processing")),
            ).update(
                {
                    Document.processing_status: "failed",
                    Document.processing_started_at: None,
                    Document.metadata_json: {
                        "processing_error": (
                            "The server could not process this document. Check that it is readable, "
                            "then retry."
                        )
                    },
                },
                synchronize_session=False,
            )
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Could not save the unexpected failure state for document %s.", document_id)
        finally:
            db.close()
    finally:
        with _document_processing_futures_lock:
            if _document_processing_futures.get(document_id) is future:
                _document_processing_futures.pop(document_id, None)


def _schedule_document_processing(document_id: int) -> Optional[Future]:
    with _document_processing_futures_lock:
        current = _document_processing_futures.get(document_id)
        if current and not current.done():
            return current
        if len(_document_processing_futures) >= _max_queued_document_processing:
            logger.warning(
                "Document processing queue is full; document %s will be picked up during recovery.",
                document_id,
            )
            return None
        try:
            future = _document_processing_executor.submit(process_document, document_id)
        except RuntimeError:
            logger.exception(
                "Could not queue document %s; it will be picked up during recovery.",
                document_id,
            )
            return None
        _document_processing_futures[document_id] = future
        future.add_done_callback(
            lambda completed: _finish_document_processing(document_id, completed)
        )
        return future


def _recover_pending_document_processing() -> None:
    from app.database import SessionLocal

    cutoff = datetime.utcnow() - _stale_processing_after
    db = SessionLocal()
    try:
        db.query(Document).filter(
            Document.processing_status == "processing",
            or_(
                Document.processing_started_at <= cutoff,
                (
                    Document.processing_started_at.is_(None)
                    & (Document.uploaded_at <= cutoff)
                ),
            ),
        ).update(
            {
                Document.processing_status: "waiting",
                Document.processing_started_at: None,
                Document.metadata_json: {},
            },
            synchronize_session=False,
        )
        db.commit()
        pending_ids = [
            document_id
            for (document_id,) in db.query(Document.id)
            .filter(Document.processing_status == "waiting")
            .order_by(Document.id.asc())
            .all()
        ]
    except Exception:
        db.rollback()
        logger.exception("Could not recover pending study-material processing jobs.")
        return
    finally:
        db.close()

    for document_id in pending_ids:
        if _schedule_document_processing(document_id) is None:
            break


async def recover_pending_document_processing() -> None:
    await run_in_threadpool(_recover_pending_document_processing)


async def monitor_pending_document_processing() -> None:
    while True:
        await asyncio.sleep(60)
        await recover_pending_document_processing()


def process_document(document_id: int) -> None:
    from app.database import SessionLocal

    processing_phase = "extract text from"
    processing_started_at = datetime.utcnow()
    db = SessionLocal()
    try:
        claimed = (
            db.query(Document)
            .filter(
                Document.id == document_id,
                Document.processing_status == "waiting",
            )
            .update(
                {
                    Document.processing_status: "processing",
                    Document.processing_started_at: processing_started_at,
                    Document.metadata_json: {},
                },
                synchronize_session=False,
            )
        )
        db.commit()
        if not claimed:
            return
        document = db.query(Document).filter(Document.id == document_id).first()
        if not document:
            return
        stored_path = document.file_path
        filename = document.filename
        owner_id = document.owner_id
        page_count = document.page_count
        cached_chunks = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index.asc())
            .all()
        )
        expected_chunk_count = document.chunk_count or 0
        can_reuse_chunks = expected_chunk_count > 0 and len(cached_chunks) == expected_chunk_count
        chunks_data = (
            [
                {
                    "chunk_index": chunk.chunk_index,
                    "page_number": chunk.page_number,
                    "content": chunk.content,
                }
                for chunk in cached_chunks
            ]
            if can_reuse_chunks
            else None
        )
    except Exception:
        db.rollback()
        logger.exception("Could not start processing study material %s.", document_id)
        _mark_document_failed(
            document_id,
            "The server could not start processing this upload. Please retry it.",
            processing_started_at,
            allow_waiting=True,
        )
        return
    finally:
        db.close()

    try:
        if chunks_data is None:
            with document_storage.local_document_file(stored_path) as local_path:
                page_count, chunks_data, _ = PDFService.extract_document_text_and_chunks(
                    local_path,
                    filename,
                )

        if not chunks_data:
            db = SessionLocal()
            try:
                db.query(Document).filter(
                    Document.id == document_id,
                    Document.processing_status == "processing",
                    Document.processing_started_at == processing_started_at,
                ).update(
                    {
                        Document.page_count: max(page_count, 1),
                        Document.chunk_count: 0,
                        Document.processing_status: "needs_review",
                        Document.processing_started_at: None,
                        Document.metadata_json: {
                            "processing_error": (
                                "No selectable text was found. Check that the PDF contains "
                                "readable text or scanned pages supported by server-side OCR."
                            )
                        },
                    },
                    synchronize_session=False,
                )
                db.commit()
            finally:
                db.close()
            return

        processing_phase = "save extracted text for"
        db = SessionLocal()
        try:
            document = db.query(Document).filter(Document.id == document_id).first()
            if (
                not document
                or document.processing_status != "processing"
                or document.processing_started_at != processing_started_at
            ):
                return
            if not can_reuse_chunks:
                db.query(DocumentChunk).filter(
                    DocumentChunk.document_id == document_id
                ).delete(synchronize_session=False)
                db.add_all(
                    DocumentChunk(
                        document_id=document_id,
                        owner_id=owner_id,
                        chunk_index=chunk["chunk_index"],
                        page_number=chunk["page_number"],
                        content=chunk["content"],
                    )
                    for chunk in chunks_data
                )
            document.page_count = page_count
            document.chunk_count = len(chunks_data)
            db.commit()
        finally:
            db.close()

        processing_phase = "index"
        rag_service.add_document_chunks(
            document_id=document_id,
            filename=filename,
            chunks=chunks_data,
            reuse_existing=can_reuse_chunks,
        )

        db = SessionLocal()
        try:
            document = db.query(Document).filter(Document.id == document_id).first()
            if (
                document
                and document.processing_status == "processing"
                and document.processing_started_at == processing_started_at
            ):
                document.processing_status = "completed"
                document.processing_started_at = None
                document.metadata_json = {}
                db.commit()
        finally:
            db.close()
    except DocumentFileError as exc:
        logger.info("Study material %s could not be processed: %s", document_id, exc)
        if exc.needs_review:
            db = SessionLocal()
            review_saved = False
            try:
                db.query(Document).filter(
                    Document.id == document_id,
                    Document.processing_status == "processing",
                    Document.processing_started_at == processing_started_at,
                ).update(
                    {
                        Document.processing_status: "failed",
                        Document.processing_started_at: None,
                        Document.metadata_json: {"processing_error": exc.detail},
                    },
                    synchronize_session=False,
                )
                db.commit()
                review_saved = True
            except Exception:
                db.rollback()
                logger.exception("Could not mark study material %s for review.", document_id)
            finally:
                db.close()
            if not review_saved:
                _mark_document_failed(
                    document_id,
                    "The server could not save the OCR failure state. Retry this study material.",
                    processing_started_at,
                )
        else:
            _mark_document_failed(document_id, exc.detail, processing_started_at)
    except Exception:
        logger.exception("Study material processing failed for document %s.", document_id)
        _mark_document_failed(
            document_id,
            f"The server could not {processing_phase} this study material. Retry it; "
            "you do not need to upload another copy.",
            processing_started_at,
        )


def _reuse_existing_document(
    document: Document,
    db: Session,
):
    should_process = False
    if document.processing_status == "failed":
        document.processing_status = "waiting"
        document.processing_started_at = None
        document.metadata_json = {}
        db.commit()
        should_process = True
    elif document.processing_status == "waiting":
        should_process = True
    elif document.processing_status == "processing":
        started_at = document.processing_started_at
        cutoff = datetime.utcnow() - _stale_processing_after
        is_stale = (
            started_at <= cutoff
            if started_at
            else document.uploaded_at <= cutoff
        )
        if is_stale:
            stale_query = db.query(Document).filter(
                Document.id == document.id,
                Document.processing_status == "processing",
            )
            if started_at:
                stale_query = stale_query.filter(
                    Document.processing_started_at == started_at
                )
            else:
                stale_query = stale_query.filter(
                    Document.processing_started_at.is_(None),
                    Document.uploaded_at == document.uploaded_at,
                )
            requeued = stale_query.update(
                {
                    Document.processing_status: "waiting",
                    Document.processing_started_at: None,
                    Document.metadata_json: {},
                },
                synchronize_session=False,
            )
            if requeued:
                db.commit()
                db.refresh(document)
                should_process = True
    if should_process:
        _schedule_document_processing(document.id)
    return {
        **_serialize_document(document, duplicate=True),
        "message": "This study material already exists in your library.",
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

    if not file.filename:
        raise HTTPException(status_code=400, detail="Choose a study material to upload.")
    clean_filename = Path(file.filename.replace("\\", "/")).name[:255]
    if not clean_filename:
        raise HTTPException(status_code=400, detail="The uploaded filename is invalid.")
    if file.size is not None and file.size > MAX_FILE_SIZE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the {MAX_FILE_SIZE_MB}MB upload limit.",
        )

    staged_upload = None
    stored_path = None
    try:
        try:
            staged_upload = await run_in_threadpool(
                PDFService.stage_upload,
                file.file,
                clean_filename,
                file.content_type or "",
                document_storage.staging_directory,
            )
        except DocumentFileError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

        existing = owned_query(db, Document, user).filter(
            Document.content_hash == staged_upload.content_hash
        ).first()
        if existing:
            return _reuse_existing_document(existing, db)

        content_type = mimetypes.guess_type(clean_filename)[0] or "application/octet-stream"
        stored_name = f"{uuid.uuid4().hex}{staged_upload.extension}"
        stored_path = await run_in_threadpool(
            document_storage.save_document_from_file,
            stored_name,
            staged_upload.file_path,
            content_type,
        )
        document = Document(
            filename=clean_filename,
            owner_id=user.id,
            file_path=stored_path,
            file_size=staged_upload.file_size,
            content_hash=staged_upload.content_hash,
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
            processing_status="waiting",
            metadata_json={},
        )
        db.add(document)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            duplicate = owned_query(db, Document, user).filter(
                Document.content_hash == staged_upload.content_hash
            ).first()
            if duplicate:
                await run_in_threadpool(document_storage.delete_pdf, stored_path)
                stored_path = None
                return _reuse_existing_document(duplicate, db)
            raise

        db.refresh(document)
        _schedule_document_processing(document.id)
        return {
            **_serialize_document(document),
            "message": "Upload received. Processing and indexing is queued in the background.",
        }
    except HTTPException:
        db.rollback()
        if stored_path:
            try:
                await run_in_threadpool(document_storage.delete_pdf, stored_path)
            except Exception:
                logger.exception("Could not remove a partially saved study material.")
        raise
    except Exception as exc:
        db.rollback()
        if stored_path:
            try:
                await run_in_threadpool(document_storage.delete_pdf, stored_path)
            except Exception:
                logger.exception("Could not remove a partially saved study material.")
        logger.exception("Could not accept study material upload.")
        raise HTTPException(
            status_code=500,
            detail="The server could not save this study material. Please retry the upload.",
        ) from exc
    finally:
        if staged_upload:
            staged_upload.file_path.unlink(missing_ok=True)
        await file.close()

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
