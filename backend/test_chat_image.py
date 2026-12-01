import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.datastructures import Headers, UploadFile

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.database import Base
from app.models import ChatMessage, User
from app.routers import chat as chat_router
from app.schemas import ChatMessageCreate
from app.services.gemini_service import GeminiService, GeminiServiceError


class ChatImageTests(unittest.IsolatedAsyncioTestCase):
    def test_supported_image_formats_require_matching_signatures(self):
        samples = (
            ("notes.png", "image/png", b"\x89PNG\r\n\x1a\nimage"),
            ("notes.jpg", "image/jpeg", b"\xff\xd8\xffimage"),
            ("notes.jpeg", "image/jpeg", b"\xff\xd8\xffimage"),
            ("notes.webp", "image/webp", b"RIFF1234WEBPimage"),
        )

        for filename, mime_type, data in samples:
            with self.subTest(filename=filename):
                self.assertEqual(chat_router._validate_chat_image(filename, mime_type, data), mime_type)

    def test_unsupported_or_mismatched_images_are_rejected(self):
        with self.assertRaises(HTTPException) as unsupported:
            chat_router._validate_chat_image("notes.gif", "image/gif", b"GIF89a")
        self.assertEqual(unsupported.exception.status_code, 415)

        with self.assertRaises(HTTPException) as mismatched:
            chat_router._validate_chat_image("notes.png", "image/png", b"not a png")
        self.assertEqual(mismatched.exception.status_code, 415)

    def test_images_over_the_configured_limit_are_rejected(self):
        data = b"\x89PNG\r\n\x1a\n" + b"x" * (chat_router.MAX_IMAGE_SIZE_MB * 1024 * 1024)
        with self.assertRaises(HTTPException) as oversized:
            chat_router._validate_chat_image("large.png", "image/png", data)
        self.assertEqual(oversized.exception.status_code, 413)

    async def test_gemini_image_stream_receives_inline_image_data(self):
        class FakeStream:
            def __aiter__(self):
                async def chunks():
                    yield SimpleNamespace(text="Visible text")
                return chunks()

        models = SimpleNamespace(
            generate_content_stream=AsyncMock(return_value=FakeStream()),
        )
        service = GeminiService(api_key="test-key", model="gemini-test")
        service._client = SimpleNamespace(aio=SimpleNamespace(models=models))

        chunks = [
            chunk async for chunk in service.stream_image(
                "Analyze this study image.",
                b"\x89PNG\r\n\x1a\n",
                "image/png",
            )
        ]

        request = models.generate_content_stream.await_args.kwargs
        image_part = request["contents"][1]
        self.assertEqual(chunks, ["Visible text"])
        self.assertEqual(request["model"], "gemini-test")
        self.assertEqual(image_part.inline_data.mime_type, "image/png")
        self.assertEqual(image_part.inline_data.data, b"\x89PNG\r\n\x1a\n")

    async def test_unsupported_vision_model_returns_actionable_error(self):
        models = SimpleNamespace(
            generate_content_stream=AsyncMock(
                side_effect=RuntimeError("This model does not support image input."),
            ),
        )
        service = GeminiService(api_key="test-key", model="text-only-model")
        service._client = SimpleNamespace(aio=SimpleNamespace(models=models))

        with self.assertRaisesRegex(GeminiServiceError, "vision-capable model"):
            async for _ in service.stream_image("Analyze this.", b"image", "image/png"):
                pass

    async def test_image_chat_endpoint_streams_image_without_persisting_the_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            engine = create_engine(
                f"sqlite:///{Path(temp_dir) / 'chat-test.db'}",
                connect_args={"check_same_thread": False},
            )
            Base.metadata.create_all(engine)
            session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
            db = session_factory()
            user = User(email="image-test@example.com", password_hash="test-hash")
            db.add(user)
            db.commit()
            db.refresh(user)

            upload = UploadFile(
                filename="question.png",
                file=BytesIO(b"\x89PNG\r\n\x1a\nimage"),
                headers=Headers({"content-type": "image/png"}),
            )

            async def fake_stream(prompt, image_data, mime_type):
                self.assertIn(chat_router.DEFAULT_IMAGE_MESSAGE, prompt)
                self.assertEqual(image_data, b"\x89PNG\r\n\x1a\nimage")
                self.assertEqual(mime_type, "image/png")
                yield "Image analyzed."

            async def fake_text_stream(prompt):
                self.assertIn("Explain this topic.", prompt)
                yield "Text answer."

            with (
                patch.object(chat_router.gemini_service, "stream_image", fake_stream),
                patch("app.database.SessionLocal", session_factory),
            ):
                response = await chat_router.stream_chat_image(
                    image=upload,
                    message="",
                    conversation_id=None,
                    document_id=None,
                    document_ids=[],
                    subject=None,
                    class_grade=None,
                    response_style="detailed",
                    education_level=None,
                    university=None,
                    scheme=None,
                    branch=None,
                    academic_year=None,
                    semester=None,
                    db=db,
                    user=user,
                )
                chunks = []
                async for chunk in response.body_iterator:
                    chunks.append(chunk.encode() if isinstance(chunk, str) else chunk)
                body = b"".join(chunks).decode()

            self.assertIn('"event": "token"', body)
            self.assertIn("Image analyzed.", body)
            self.assertEqual(db.query(ChatMessage).count(), 2)

            with (
                patch.object(chat_router.gemini_service, "stream_text", fake_text_stream),
                patch("app.database.SessionLocal", session_factory),
            ):
                text_response = await chat_router.stream_chat_message(
                    ChatMessageCreate(message="Explain this topic."),
                    db,
                    user,
                )
                text_chunks = []
                async for chunk in text_response.body_iterator:
                    text_chunks.append(chunk.encode() if isinstance(chunk, str) else chunk)
                text_body = b"".join(text_chunks).decode()

            self.assertIn('"event": "token"', text_body)
            self.assertIn("Text answer.", text_body)
            self.assertEqual(db.query(ChatMessage).count(), 4)
            self.assertFalse(any(Path(temp_dir).glob("*.png")))
            db.close()
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
