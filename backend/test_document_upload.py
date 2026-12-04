import asyncio
import io
import random
import string
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pymupdf
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.database import Base, get_db
from app.main import app
from app.models import Document, User
from app.services import document_storage
from app.services.pdf_service import DocumentFileError, PDFService
from app.services.rag_service import RAGService, rag_service


class DocumentExtractionTests(unittest.TestCase):
    def test_extracts_plain_text_and_docx_content(self):
        with tempfile.TemporaryDirectory() as directory:
            text_path = Path(directory) / "notes.txt"
            text_path.write_text(
                "Cellular respiration produces ATP in the mitochondria.",
                encoding="utf-8",
            )
            text_pages, text_chunks, _ = PDFService.extract_document_text_and_chunks(
                text_path,
                "notes.txt",
            )

            docx_path = Path(directory) / "notes.docx"
            with zipfile.ZipFile(docx_path, "w") as archive:
                archive.writestr(
                    "word/document.xml",
                    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                    '<w:body><w:p><w:r><w:t>Cellular respiration produces ATP in the mitochondria.</w:t>'
                    "</w:r></w:p></w:body></w:document>",
                )
            docx_pages, docx_chunks, _ = PDFService.extract_document_text_and_chunks(
                docx_path,
                "notes.docx",
            )

        self.assertEqual(text_pages, 1)
        self.assertEqual(docx_pages, 1)
        self.assertIn("mitochondria", text_chunks[0]["content"])
        self.assertIn("mitochondria", docx_chunks[0]["content"])

    def test_rejects_encrypted_and_corrupted_documents_with_clear_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "corrupt.pdf"
            path.write_bytes(b"%PDF-1.7\nnot a valid PDF")
            with self.assertRaisesRegex(ValueError, "invalid or unreadable"):
                PDFService.extract_document_text_and_chunks(path, "corrupt.pdf")

            pdf = pymupdf.open()
            pdf.new_page().insert_text((72, 72), "Password-protected study notes")
            encrypted_path = Path(directory) / "encrypted.pdf"
            encrypted_path.write_bytes(
                pdf.tobytes(
                    encryption=pymupdf.PDF_ENCRYPT_AES_256,
                    owner_pw="owner",
                    user_pw="secret",
                )
            )
            pdf.close()
            with self.assertRaisesRegex(ValueError, "Password-protected"):
                PDFService.extract_document_text_and_chunks(encrypted_path, "encrypted.pdf")

            path = Path(directory) / "corrupt.docx"
            path.write_bytes(b"PK\x03\x04not a Word document")
            with self.assertRaisesRegex(ValueError, "corrupted or unreadable"):
                PDFService.extract_document_text_and_chunks(path, "corrupt.docx")

    def test_stages_uploads_with_size_limit_and_hash(self):
        with patch("app.services.pdf_service.MAX_FILE_SIZE_MB", 1):
            with self.assertRaises(DocumentFileError) as oversized:
                PDFService.stage_upload(
                    io.BytesIO(b"x" * (1024 * 1024 + 1)),
                    "notes.txt",
                    "text/plain",
                )
        self.assertEqual(oversized.exception.status_code, 413)

        staged = PDFService.stage_upload(
            io.BytesIO(b"Valid UTF-8 study notes with useful content."),
            "notes.txt",
            "text/plain",
        )
        try:
            self.assertEqual(staged.file_size, len(b"Valid UTF-8 study notes with useful content."))
            self.assertEqual(len(staged.content_hash), 64)
        finally:
            staged.file_path.unlink(missing_ok=True)

    def test_chunks_preserve_overlap_with_larger_context_windows(self):
        source = "A mitochondrion converts nutrients into ATP. " * 60
        chunks, _ = PDFService._extract_text_segments([source])

        self.assertLessEqual(max(map(lambda chunk: len(chunk["content"]), chunks)), 1000)
        self.assertLess(len(chunks), 5)
        self.assertTrue(
            any(
                left["content"][-100:] in right["content"]
                for left, right in zip(chunks, chunks[1:])
            )
        )

    def test_scanned_pages_use_optional_ocr_or_request_review(self):
        class ScannedPage:
            def __init__(self):
                self.text_calls = 0

            def get_text(self, *_args, **_kwargs):
                self.text_calls += 1
                return "" if self.text_calls == 1 else "OCR extracted readable study material."

            def get_images(self, **_kwargs):
                return [(1,)]

            def get_textpage_ocr(self, **kwargs):
                self.ocr_options = kwargs
                return object()

        with patch("app.services.pdf_service.shutil.which", return_value=None):
            with self.assertRaises(DocumentFileError) as unavailable:
                PDFService._extract_pdf_page_text(ScannedPage(), 3)
        self.assertTrue(unavailable.exception.needs_review)

        page = ScannedPage()
        with patch("app.services.pdf_service.shutil.which", return_value="tesseract"):
            text = PDFService._extract_pdf_page_text(page, 3)
        self.assertIn("OCR extracted", text)
        self.assertEqual(page.ocr_options, {"language": "eng", "dpi": 200, "full": False})

    def test_rejects_zero_byte_uploads(self):
        with self.assertRaisesRegex(DocumentFileError, "file is empty"):
            PDFService.stage_upload(io.BytesIO(b""), "empty.txt", "text/plain")


class DocumentUploadApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.engine = create_engine(
            f"sqlite:///{self.root / 'upload-test.db'}",
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(bind=self.engine)
        self.TestSession = sessionmaker(bind=self.engine, expire_on_commit=False)

        def override_get_db():
            db = self.TestSession()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.session_local_patch = patch("app.database.SessionLocal", self.TestSession)
        self.session_local_patch.start()
        from app.security import _auth_attempt_lock, _auth_attempts

        with _auth_attempt_lock:
            _auth_attempts.clear()
        self.storage_dir_patch = patch(
            "app.services.document_storage.UPLOADS_DIR",
            self.root / "uploads",
        )
        self.storage_dir_patch.start()
        document_storage.document_storage.bucket_name = ""
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        )

        registered = await self.client.post(
            "/api/auth/signup",
            json={
                "full_name": "Upload Student",
                "email": "upload@example.com",
                "password": "Strong-Testing-123",
            },
        )
        self.assertEqual(registered.status_code, 201, registered.text)
        signed_in = await self.client.post(
            "/api/auth/signin",
            json={"email": "upload@example.com", "password": "Strong-Testing-123"},
        )
        self.assertEqual(signed_in.status_code, 200, signed_in.text)

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        self.session_local_patch.stop()
        self.storage_dir_patch.stop()
        self.engine.dispose()
        self.temp_dir.cleanup()

    @staticmethod
    def make_pdf(text, pages=1):
        pdf = pymupdf.open()
        for page_number in range(pages):
            page = pdf.new_page()
            page.insert_text((72, 72), f"{text} Page {page_number + 1}")
        data = pdf.tobytes()
        pdf.close()
        return data

    @staticmethod
    def make_scanned_pdf():
        pixmap = pymupdf.Pixmap(
            pymupdf.csRGB,
            pymupdf.IRect(0, 0, 24, 24),
            False,
        )
        pixmap.clear_with(255)
        image = pixmap.tobytes("png")
        pdf = pymupdf.open()
        page = pdf.new_page()
        page.insert_image(page.rect, stream=image)
        data = pdf.tobytes()
        pdf.close()
        return data

    @staticmethod
    def make_large_pdf():
        rng = random.Random(42)
        pdf = pymupdf.open()
        for _ in range(120):
            page = pdf.new_page()
            text = "\n".join(
                "".join(rng.choices(string.ascii_letters + string.digits + " ", k=100))
                for _ in range(80)
            )
            remaining_height = page.insert_textbox(
                pymupdf.Rect(20, 20, 570, 780),
                text,
                fontsize=6,
            )
            if remaining_height < 0:
                raise ValueError("Large PDF fixture text did not fit on the page.")
        data = pdf.tobytes()
        pdf.close()
        return data

    @staticmethod
    def make_docx(text):
        data = io.BytesIO()
        escaped_text = (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr(
                "word/document.xml",
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                f"<w:body><w:p><w:r><w:t>{escaped_text}</w:t></w:r></w:p></w:body></w:document>",
            )
        return data.getvalue()

    async def upload(self, filename, data, content_type):
        return await self.client.post(
            "/api/documents/upload",
            files={"file": (filename, data, content_type)},
        )

    async def get_document(self, document_id):
        return await self.client.get(f"/api/documents/{document_id}")

    async def wait_for_document_status(self, document_id, expected_status=None):
        response = None
        terminal_statuses = {"completed", "failed", "needs_review"}
        for _ in range(300):
            response = await self.get_document(document_id)
            self.assertEqual(response.status_code, 200, response.text)
            status = response.json()["processing_status"]
            if status == expected_status or (
                expected_status is None and status in terminal_statuses
            ):
                return response
            await asyncio.sleep(0.05)
        self.fail(
            f"Document {document_id} did not reach {expected_status or 'a terminal status'}; "
            f"last status was {response.json()['processing_status']}."
        )

    async def test_small_and_large_pdfs_are_indexed_for_chatbot_retrieval(self):
        large_pdf = self.make_large_pdf()
        self.assertGreater(len(large_pdf), 1024 * 1024)
        with patch("app.routers.documents.rag_service.add_document_chunks"):
            small = await self.upload(
                "biology.pdf",
                self.make_pdf("Mitochondria produce ATP through cellular respiration."),
                "application/pdf",
            )
            large = await self.upload(
                "biology-large.pdf",
                large_pdf,
                "application/pdf",
            )
            small_details = await self.wait_for_document_status(
                small.json()["id"],
                "completed",
            )
            large_details = await self.wait_for_document_status(
                large.json()["id"],
                "completed",
            )

        self.assertEqual(small.status_code, 200, small.text)
        self.assertEqual(large.status_code, 200, large.text)
        self.assertEqual(small_details.json()["processing_status"], "completed")
        self.assertEqual(large_details.json()["page_count"], 120)
        self.assertGreater(small_details.json()["chunk_count"], 0)

        document_id = small.json()["id"]
        previous_collection = rag_service._collection
        rag_service._collection = None
        rag_service._query_cache.clear()
        try:
            with patch("app.database.engine", self.engine):
                matches = rag_service.query_relevant_chunks(
                    "mitochondria ATP respiration",
                    document_id=document_id,
                )
        finally:
            rag_service._collection = previous_collection
            rag_service._query_cache.clear()

        self.assertTrue(matches)
        self.assertIn("Mitochondria", matches[0]["content"])

    async def test_question_paper_and_question_bank_uploads_are_retrievable(self):
        with patch("app.routers.documents.rag_service.add_document_chunks"):
            question_paper = await self.upload(
                "physics-question-paper.pdf",
                self.make_pdf(
                    "Section A Question 1: Explain conservation of energy. "
                    "Question 2: Calculate the velocity of a moving object."
                ),
                "application/pdf",
            )
            question_bank = await self.upload(
                "algebra-question-bank.pdf",
                self.make_pdf(
                    "Question 1: Solve the quadratic equation x squared minus five x plus six equals zero. "
                    "Question 2: Find the roots and verify the sum."
                ),
                "application/pdf",
            )
            self.assertEqual(question_paper.status_code, 200, question_paper.text)
            self.assertEqual(question_bank.status_code, 200, question_bank.text)
            await self.wait_for_document_status(question_paper.json()["id"], "completed")
            await self.wait_for_document_status(question_bank.json()["id"], "completed")

        previous_collection = rag_service._collection
        rag_service._collection = None
        rag_service._query_cache.clear()
        try:
            with patch("app.database.engine", self.engine):
                paper_matches = rag_service.query_relevant_chunks(
                    "conservation energy velocity",
                    document_id=question_paper.json()["id"],
                )
                bank_matches = rag_service.query_relevant_chunks(
                    "quadratic equation roots",
                    document_id=question_bank.json()["id"],
                )
        finally:
            rag_service._collection = previous_collection
            rag_service._query_cache.clear()

        self.assertTrue(paper_matches)
        self.assertIn("conservation of energy", paper_matches[0]["content"])
        self.assertTrue(bank_matches)
        self.assertIn("quadratic equation", bank_matches[0]["content"])

    async def test_docx_and_txt_upload_and_duplicate_retry_are_supported(self):
        text = "Cellular respiration produces ATP in the mitochondria."
        with patch("app.routers.documents.rag_service.add_document_chunks"):
            docx = await self.upload(
                "lesson.docx",
                self.make_docx(text),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
            plain_text = await self.upload("lesson.txt", text.encode(), "text/plain")
            duplicate = await self.upload("lesson.txt", text.encode(), "text/plain")
            docx_details = await self.wait_for_document_status(
                docx.json()["id"],
                "completed",
            )
            text_details = await self.wait_for_document_status(
                plain_text.json()["id"],
                "completed",
            )

        self.assertEqual(docx.status_code, 200, docx.text)
        self.assertEqual(plain_text.status_code, 200, plain_text.text)
        self.assertEqual(docx_details.json()["processing_status"], "completed")
        self.assertEqual(text_details.json()["processing_status"], "completed")
        self.assertTrue(duplicate.json()["duplicate"])
        self.assertEqual(plain_text.json()["id"], duplicate.json()["id"])

    async def test_unsupported_and_corrupt_uploads_have_actionable_status(self):
        unsupported = await self.upload("notes.exe", b"not supported", "application/octet-stream")
        corrupt = await self.upload("broken.pdf", b"%PDF-1.7\ncorrupt", "application/pdf")

        self.assertEqual(unsupported.status_code, 415)
        self.assertIn("PDF, DOCX, TXT", unsupported.json()["detail"])
        self.assertEqual(corrupt.status_code, 200, corrupt.text)
        corrupt_details = await self.wait_for_document_status(corrupt.json()["id"], "failed")
        self.assertEqual(corrupt_details.json()["processing_status"], "failed")
        self.assertIn("PDF", corrupt_details.json()["processing_error"])

    async def test_scanned_pdf_without_tesseract_fails_with_retry_guidance(self):
        with patch("app.services.pdf_service.shutil.which", return_value=None):
            response = await self.upload(
                "scanned-notes.pdf",
                self.make_scanned_pdf(),
                "application/pdf",
            )
            details = await self.wait_for_document_status(response.json()["id"], "failed")

        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("Tesseract OCR", details.json()["processing_error"])

    async def test_multiple_uploads_isolate_failures_and_flag_empty_text(self):
        blank_pdf = pymupdf.open()
        blank_pdf.new_page()
        blank_pdf_data = blank_pdf.tobytes()
        blank_pdf.close()

        with patch("app.routers.documents.rag_service.add_document_chunks"):
            failed, successful = await asyncio.gather(
                self.upload("broken.pdf", b"%PDF-1.7\ncorrupt", "application/pdf"),
                self.upload("lesson.txt", b"Useful biology notes about cells and energy.", "text/plain"),
            )
            blank = await self.upload("blank.pdf", blank_pdf_data, "application/pdf")
            failed_details = await self.wait_for_document_status(failed.json()["id"], "failed")
            successful_details = await self.wait_for_document_status(
                successful.json()["id"],
                "completed",
            )
            blank_details = await self.wait_for_document_status(blank.json()["id"], "needs_review")

        self.assertEqual(failed.status_code, 200, failed.text)
        self.assertEqual(successful.status_code, 200, successful.text)
        self.assertEqual(failed_details.json()["processing_status"], "failed")
        self.assertEqual(successful_details.json()["processing_status"], "completed")
        self.assertEqual(blank_details.json()["processing_status"], "needs_review")
        self.assertIn("No selectable text", blank_details.json()["processing_error"])

    async def test_failed_indexing_can_be_retried_without_reuploading_a_second_record(self):
        data = self.make_pdf("Cell structure and mitochondria support energy production.")
        with (
            patch(
                "app.routers.documents.rag_service.add_document_chunks",
                side_effect=[RuntimeError("Temporary vector store failure"), None],
            ) as index_chunks,
            patch(
                "app.routers.documents.PDFService.extract_document_text_and_chunks",
                wraps=PDFService.extract_document_text_and_chunks,
            ) as extract,
        ):
            first = await self.upload("retry.pdf", data, "application/pdf")
            first_details = await self.wait_for_document_status(first.json()["id"], "failed")
            retry = await self.upload("retry.pdf", data, "application/pdf")
            retried_details = await self.wait_for_document_status(retry.json()["id"], "completed")

        self.assertEqual(first_details.json()["processing_status"], "failed")
        self.assertIn("index", first_details.json()["processing_error"])
        self.assertEqual(retry.json()["id"], first.json()["id"])
        self.assertTrue(retry.json()["duplicate"])
        self.assertEqual(retried_details.json()["processing_status"], "completed")
        self.assertEqual(extract.call_count, 1)
        self.assertEqual(index_chunks.call_count, 2)

    async def test_stale_processing_upload_can_be_retried(self):
        data = self.make_pdf("Cell structure and mitochondria support energy production.")
        with patch("app.routers.documents._schedule_document_processing"):
            initial = await self.upload("stale.pdf", data, "application/pdf")

        db = self.TestSession()
        try:
            document = db.query(Document).filter(Document.id == initial.json()["id"]).one()
            document.processing_status = "processing"
            document.processing_started_at = datetime.utcnow() - timedelta(minutes=16)
            db.commit()
        finally:
            db.close()

        with patch("app.routers.documents.rag_service.add_document_chunks"):
            retry = await self.upload("stale.pdf", data, "application/pdf")
            details = await self.wait_for_document_status(retry.json()["id"], "completed")

        self.assertTrue(retry.json()["duplicate"])
        self.assertEqual(details.json()["processing_status"], "completed")

    async def test_concurrent_duplicate_uploads_create_one_document(self):
        data = self.make_pdf("Cell structure and mitochondria support energy production.")
        with patch("app.routers.documents.rag_service.add_document_chunks") as index_chunks:
            first, second = await asyncio.gather(
                self.upload("same.pdf", data, "application/pdf"),
                self.upload("same.pdf", data, "application/pdf"),
            )
            await self.wait_for_document_status(first.json()["id"], "completed")

        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(first.json()["id"], second.json()["id"])

        db = self.TestSession()
        try:
            self.assertEqual(db.query(Document).count(), 1)
        finally:
            db.close()
        self.assertEqual(index_chunks.call_count, 1)

    async def test_upload_returns_before_processing_finishes(self):
        started = threading.Event()
        release = threading.Event()

        def wait_for_release(_document_id):
            started.set()
            release.wait(timeout=5)

        try:
            with patch(
                "app.routers.documents.process_document",
                side_effect=wait_for_release,
            ):
                started_at = time.perf_counter()
                response = await self.upload(
                    "background.txt",
                    b"Useful biology notes about cells and energy.",
                    "text/plain",
                )
                response_seconds = time.perf_counter() - started_at
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["processing_status"], "waiting")
                self.assertLess(response_seconds, 2)
                self.assertTrue(await asyncio.to_thread(started.wait, 1))
        finally:
            release.set()

    async def test_startup_requeues_waiting_and_stale_jobs_only(self):
        db = self.TestSession()
        try:
            user = db.query(User).filter(User.email == "upload@example.com").one()
            waiting = Document(
                owner_id=user.id,
                filename="waiting.txt",
                file_path="waiting.txt",
                file_size=20,
                processing_status="waiting",
            )
            stale = Document(
                owner_id=user.id,
                filename="stale.txt",
                file_path="stale.txt",
                file_size=20,
                processing_status="processing",
                processing_started_at=datetime.utcnow() - timedelta(minutes=16),
            )
            active = Document(
                owner_id=user.id,
                filename="active.txt",
                file_path="active.txt",
                file_size=20,
                processing_status="processing",
                processing_started_at=datetime.utcnow() - timedelta(minutes=1),
            )
            db.add_all([waiting, stale, active])
            db.commit()
            waiting_id, stale_id, active_id = waiting.id, stale.id, active.id
        finally:
            db.close()

        with patch("app.routers.documents._schedule_document_processing") as schedule:
            from app.routers.documents import _recover_pending_document_processing

            _recover_pending_document_processing()

        self.assertEqual(
            [call.args[0] for call in schedule.call_args_list],
            [waiting_id, stale_id],
        )
        db = self.TestSession()
        try:
            self.assertEqual(
                db.query(Document).filter(Document.id == stale_id).one().processing_status,
                "waiting",
            )
            self.assertEqual(
                db.query(Document).filter(Document.id == active_id).one().processing_status,
                "processing",
            )
        finally:
            db.close()


class RAGIndexingTests(unittest.TestCase):
    def test_chroma_retry_reuses_existing_vectors_and_batches_only_missing_text(self):
        class FakeCollection:
            def __init__(self):
                self.upserts = []
                self.failures_remaining = 2

            def get(self, ids, include):
                self.requested_ids = ids
                self.include = include
                return {"ids": ids[:1], "embeddings": [[0.25] * 384]}

            def upsert(self, **kwargs):
                self.upserts.append(kwargs)
                if self.failures_remaining:
                    self.failures_remaining -= 1
                    raise RuntimeError("temporary ChromaDB error")

        class FakeModel:
            def __init__(self):
                self.encoded = []

            def encode(self, texts, batch_size):
                self.encoded.extend(texts)

                class Embeddings(list):
                    def tolist(self):
                        return self

                return Embeddings([[0.5] * 384 for _ in texts])

        service = RAGService()
        service._collection = FakeCollection()
        model = FakeModel()
        service._get_embedding_model = lambda: model
        chunks = [
            {"chunk_index": 0, "page_number": 1, "content": "Existing vector chunk."},
            {"chunk_index": 1, "page_number": 1, "content": "Missing vector chunk."},
        ]
        with (
            patch(
                "app.database.engine",
                SimpleNamespace(dialect=SimpleNamespace(name="sqlite")),
            ),
            patch("app.services.rag_service.time.sleep") as sleep,
        ):
            service.add_document_chunks(
                document_id=7,
                filename="retry.pdf",
                chunks=chunks,
                reuse_existing=True,
            )

        self.assertEqual(model.encoded, ["Missing vector chunk."])
        self.assertEqual(len(service._collection.upserts), 3)
        self.assertEqual(
            [call.args[0] for call in sleep.call_args_list],
            [0.25, 0.5],
        )
        stored = service._collection.upserts[-1]
        self.assertEqual(stored["embeddings"][0], [0.25] * 384)
        self.assertEqual(stored["embeddings"][1], [0.5] * 384)


if __name__ == "__main__":
    unittest.main()
