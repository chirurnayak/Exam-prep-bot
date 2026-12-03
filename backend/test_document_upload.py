import asyncio
import io
import random
import string
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import httpx
import pymupdf
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.database import Base, get_db
from app.main import app
from app.models import Document
from app.services import document_storage
from app.services.pdf_service import DocumentFileError, PDFService
from app.services.rag_service import rag_service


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

        self.assertEqual(small.status_code, 200, small.text)
        self.assertEqual(large.status_code, 200, large.text)
        small_details = await self.get_document(small.json()["id"])
        large_details = await self.get_document(large.json()["id"])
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

        self.assertEqual(docx.status_code, 200, docx.text)
        self.assertEqual(plain_text.status_code, 200, plain_text.text)
        docx_details = await self.get_document(docx.json()["id"])
        text_details = await self.get_document(plain_text.json()["id"])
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
        corrupt_details = await self.get_document(corrupt.json()["id"])
        self.assertEqual(corrupt_details.json()["processing_status"], "failed")
        self.assertIn("PDF", corrupt_details.json()["processing_error"])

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

        self.assertEqual(failed.status_code, 200, failed.text)
        self.assertEqual(successful.status_code, 200, successful.text)
        failed_details = await self.get_document(failed.json()["id"])
        successful_details = await self.get_document(successful.json()["id"])
        blank_details = await self.get_document(blank.json()["id"])
        self.assertEqual(failed_details.json()["processing_status"], "failed")
        self.assertEqual(successful_details.json()["processing_status"], "completed")
        self.assertEqual(blank_details.json()["processing_status"], "needs_review")
        self.assertIn("No selectable text", blank_details.json()["processing_error"])

    async def test_failed_indexing_can_be_retried_without_reuploading_a_second_record(self):
        data = self.make_pdf("Cell structure and mitochondria support energy production.")
        with patch(
            "app.routers.documents.rag_service.add_document_chunks",
            side_effect=[RuntimeError("Temporary vector store failure"), None],
        ):
            first = await self.upload("retry.pdf", data, "application/pdf")
            first_details = await self.get_document(first.json()["id"])
            retry = await self.upload("retry.pdf", data, "application/pdf")
            retried_details = await self.get_document(retry.json()["id"])

        self.assertEqual(first_details.json()["processing_status"], "failed")
        self.assertEqual(retry.json()["id"], first.json()["id"])
        self.assertTrue(retry.json()["duplicate"])
        self.assertEqual(retried_details.json()["processing_status"], "completed")

    async def test_stale_processing_upload_can_be_retried(self):
        data = self.make_pdf("Cell structure and mitochondria support energy production.")
        with patch("app.routers.documents.process_document"):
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
            details = await self.get_document(retry.json()["id"])

        self.assertTrue(retry.json()["duplicate"])
        self.assertEqual(details.json()["processing_status"], "completed")

    async def test_concurrent_duplicate_uploads_create_one_document(self):
        data = self.make_pdf("Cell structure and mitochondria support energy production.")
        with patch("app.routers.documents.rag_service.add_document_chunks") as index_chunks:
            first, second = await asyncio.gather(
                self.upload("same.pdf", data, "application/pdf"),
                self.upload("same.pdf", data, "application/pdf"),
            )

        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(first.json()["id"], second.json()["id"])

        db = self.TestSession()
        try:
            self.assertEqual(db.query(Document).count(), 1)
        finally:
            db.close()
        self.assertEqual(index_chunks.call_count, 1)


if __name__ == "__main__":
    unittest.main()
