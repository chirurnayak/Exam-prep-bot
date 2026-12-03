import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
import pymupdf
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.database import Base, get_db
from app.main import app
from app.services.document_storage import DocumentStorage
from app.services.pdf_service import PDFService


class DocumentStorageTests(unittest.TestCase):
    def test_local_pdf_is_saved_and_deleted(self):
        with tempfile.TemporaryDirectory() as directory:
            storage = DocumentStorage()
            storage.bucket_name = ""
            with patch("app.services.document_storage.UPLOADS_DIR", Path(directory)):
                stored_path = storage.save_pdf("paper.pdf", b"pdf bytes")
                self.assertEqual(Path(stored_path).read_bytes(), b"pdf bytes")

                storage.delete_pdf(stored_path)

            self.assertFalse(Path(stored_path).exists())

    def test_cloud_pdf_is_uploaded_and_deleted(self):
        storage = DocumentStorage()
        storage.bucket_name = "exam-pdfs"
        storage._client = Mock()
        blob = storage._client.bucket.return_value.blob.return_value

        stored_path = storage.save_pdf("paper.pdf", b"pdf bytes")
        storage.delete_pdf(stored_path)

        self.assertEqual(stored_path, "gs://exam-pdfs/paper.pdf")
        blob.upload_from_string.assert_called_once_with(
            b"pdf bytes",
            content_type="application/pdf",
        )
        blob.delete.assert_called_once_with()

    def test_cloud_pdf_delete_rejects_mismatched_bucket(self):
        storage = DocumentStorage()
        storage.bucket_name = "exam-pdfs"

        with self.assertRaises(ValueError):
            storage.delete_pdf("gs://other-bucket/paper.pdf")


class PDFBytesTests(unittest.TestCase):
    def test_extracts_chunks_without_a_local_file(self):
        pdf = pymupdf.open()
        page = pdf.new_page()
        page.insert_text(
            (72, 72),
            "This is a sufficiently long study passage for testing in-memory PDF extraction.",
        )
        data = pdf.tobytes()
        pdf.close()

        page_count, chunks, _ = PDFService.extract_text_and_chunks_from_bytes(data)

        self.assertEqual(page_count, 1)
        self.assertEqual(len(chunks), 1)
        self.assertIn("study passage", chunks[0]["content"])

    def test_rejects_invalid_pdf_bytes(self):
        with self.assertRaisesRegex(ValueError, "invalid or unreadable"):
            PDFService.extract_text_and_chunks_from_bytes(b"not a pdf")


class DocumentUploadApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.TestSession = sessionmaker(bind=self.engine)

        def override_get_db():
            db = self.TestSession()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        )
        signed_up = await self.client.post(
            "/api/auth/signup",
            json={
                "full_name": "Storage Student",
                "email": "storage@example.com",
                "password": "Strong-Testing-123",
            },
        )
        self.assertEqual(signed_up.status_code, 201, signed_up.text)
        signed_in = await self.client.post(
            "/api/auth/signin",
            json={"email": "storage@example.com", "password": "Strong-Testing-123"},
        )
        self.assertEqual(signed_in.status_code, 200, signed_in.text)

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    async def test_upload_and_delete_use_storage_adapter_for_cloud_paths(self):
        pdf = pymupdf.open()
        page = pdf.new_page()
        page.insert_text(
            (72, 72),
            "This is a sufficiently long study passage for testing PDF upload storage.",
        )
        pdf_data = pdf.tobytes()
        pdf.close()

        with (
            patch(
                "app.routers.documents.document_storage.save_document_from_file",
                return_value="gs://exam-pdfs/paper.pdf",
            ) as save_document,
            patch("app.routers.documents.document_storage.delete_pdf") as delete_pdf,
            patch("app.routers.documents.process_document") as process_document,
            patch("app.routers.documents.rag_service.delete_document_chunks"),
        ):
            uploaded = await self.client.post(
                "/api/documents/upload",
                files={"file": ("paper.pdf", pdf_data, "application/pdf")},
            )
            self.assertEqual(uploaded.status_code, 200, uploaded.text)
            self.assertEqual(uploaded.json()["processing_status"], "waiting")
            save_document.assert_called_once()
            process_document.assert_called_once_with(uploaded.json()["id"])

            deleted = await self.client.delete(f"/api/documents/{uploaded.json()['id']}")

        self.assertEqual(deleted.status_code, 200, deleted.text)
        delete_pdf.assert_called_once_with("gs://exam-pdfs/paper.pdf")


if __name__ == "__main__":
    unittest.main()
