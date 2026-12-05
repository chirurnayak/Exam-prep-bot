import asyncio
import logging
from typing import Any, AsyncGenerator, Dict, List, Optional

from google import genai
from google.genai import types

from app.config import GEMINI_API_KEY, GEMINI_MODEL, GEMINI_TIMEOUT_SECONDS
from app.services.tutor_prompts import BASE_SYSTEM_PROMPT, RESPONSE_STYLE_GUIDES

logger = logging.getLogger(__name__)


class GeminiServiceError(RuntimeError):
    """A safe, user-facing error raised for Gemini configuration and API failures."""


class GeminiService:
    def __init__(
        self,
        api_key: str = GEMINI_API_KEY,
        model: str = GEMINI_MODEL,
        timeout_seconds: int = GEMINI_TIMEOUT_SECONDS,
    ):
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self._client = None

    def _get_client(self):
        if not self.api_key:
            logger.error("Gemini API key is not configured (model=%s).", self.model)
            raise GeminiServiceError(
                "Gemini is not configured. Set GEMINI_API_KEY in the backend environment and restart the service."
            )
        if self._client is None:
            self._client = genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(timeout=self.timeout_seconds * 1000),
            )
        return self._client

    def _api_error(self, exc: Exception) -> GeminiServiceError:
        message = " ".join((
            str(exc),
            str(getattr(exc, "message", "") or ""),
            str(getattr(exc, "status", "") or ""),
        )).casefold()
        status_code = getattr(exc, "code", None)
        status_code = status_code if isinstance(status_code, int) else None
        logger.warning(
            "Gemini request failed (model=%s, error_type=%s, status_code=%s, status=%s).",
            self.model,
            type(exc).__name__,
            status_code,
            getattr(exc, "status", None),
        )

        if isinstance(exc, (TimeoutError, asyncio.TimeoutError)) or "timeout" in message or "timed out" in message:
            return GeminiServiceError(
                "Gemini did not respond before the request timed out. Please try again."
            )
        if status_code == 429 or any(term in message for term in ("quota", "rate limit", "resource_exhausted", "resource exhausted")):
            return GeminiServiceError(
                "Gemini API rate limit or quota reached. Check your Google AI Studio project and try again later."
            )
        if status_code in {500, 502, 503, 504} or any(
            term in message for term in ("500", "502", "503", "504", "servererror", "internal")
        ):
            return GeminiServiceError(
                "Gemini is temporarily unavailable. Please try again shortly."
            )
        if (
            status_code in {401, 403}
            or "api key" in message
            or "api_key" in message
            or "unauthorized" in message
            or "permission" in message
            or "401" in message
            or "403" in message
            or "permission_denied" in message
        ):
            return GeminiServiceError(
                "Gemini rejected the configured API key or project permissions. Verify GEMINI_API_KEY and the Google AI Studio project configuration."
            )
        if status_code == 404 or any(term in message for term in ("404", "not found", "unsupported model", "model_not_found")):
            return GeminiServiceError(
                f"The configured Gemini model '{self.model}' is unavailable. Check GEMINI_MODEL in the backend environment."
            )
        return GeminiServiceError(
            "Gemini could not complete the request. Check the API key, model availability, Google AI Studio quota, and backend connection."
        )

    async def generate_text(
        self,
        prompt: str,
        temperature: float = 0.4,
    ) -> str:
        try:
            async with asyncio.timeout(self.timeout_seconds):
                response = await self._get_client().aio.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(temperature=temperature),
                )
        except GeminiServiceError:
            raise
        except TimeoutError as exc:
            raise self._api_error(exc) from exc
        except Exception as exc:
            raise self._api_error(exc) from exc

        text = (response.text or "").strip()
        if not text:
            raise GeminiServiceError("Gemini returned an empty response. Please try again.")
        return text

    async def generate_json(self, prompt: str, temperature: float = 0.3) -> str:
        try:
            async with asyncio.timeout(self.timeout_seconds):
                response = await self._get_client().aio.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=temperature,
                        response_mime_type="application/json",
                    ),
                )
        except GeminiServiceError:
            raise
        except TimeoutError as exc:
            raise self._api_error(exc) from exc
        except Exception as exc:
            raise self._api_error(exc) from exc

        text = (response.text or "").strip()
        if not text:
            raise GeminiServiceError("Gemini returned an empty response. Please try again.")
        return text

    async def generate_json_with_image(
        self,
        prompt: str,
        image_data: bytes,
        mime_type: str,
        temperature: float = 0.1,
    ) -> str:
        try:
            async with asyncio.timeout(self.timeout_seconds):
                image_part = types.Part.from_bytes(data=image_data, mime_type=mime_type)
                response = await self._get_client().aio.models.generate_content(
                    model=self.model,
                    contents=[prompt, image_part],
                    config=types.GenerateContentConfig(
                        temperature=temperature,
                        response_mime_type="application/json",
                    ),
                )
        except GeminiServiceError:
            raise
        except TimeoutError as exc:
            raise self._api_error(exc) from exc
        except Exception as exc:
            message = str(exc).casefold()
            if any(term in message for term in (
                "image input", "image modality", "image not supported", "support image",
                "unsupported image", "vision input", "multimodal", "inline_data",
                "only supports text", "unsupported modality", "does not support image",
                "image part", "mime_type",
            )):
                raise GeminiServiceError(
                    f"The configured Gemini model '{self.model}' could not process image input. "
                    "Set GEMINI_MODEL in backend/.env to a Gemini vision-capable model and restart the backend."
                ) from exc
            raise self._api_error(exc) from exc

        text = (response.text or "").strip()
        if not text:
            raise GeminiServiceError("Gemini returned an empty response. Please try again.")
        return text

    async def stream_text(self, prompt: str) -> AsyncGenerator[str, None]:
        try:
            async with asyncio.timeout(self.timeout_seconds):
                stream = await self._get_client().aio.models.generate_content_stream(
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(temperature=0.4),
                )
                async for response in stream:
                    if response.text:
                        yield response.text
        except GeminiServiceError:
            raise
        except TimeoutError as exc:
            raise self._api_error(exc) from exc
        except Exception as exc:
            raise self._api_error(exc) from exc

    async def stream_image(
        self,
        prompt: str,
        image_data: bytes,
        mime_type: str,
    ) -> AsyncGenerator[str, None]:
        try:
            async with asyncio.timeout(self.timeout_seconds):
                image_part = types.Part.from_bytes(data=image_data, mime_type=mime_type)
                stream = await self._get_client().aio.models.generate_content_stream(
                    model=self.model,
                    contents=[prompt, image_part],
                    config=types.GenerateContentConfig(temperature=0.4),
                )
                async for response in stream:
                    if response.text:
                        yield response.text
        except GeminiServiceError:
            raise
        except TimeoutError as exc:
            raise self._api_error(exc) from exc
        except Exception as exc:
            message = str(exc).casefold()
            if any(term in message for term in (
                "image input", "image modality", "image not supported", "support image",
                "unsupported image", "vision input", "multimodal", "inline_data",
            )):
                raise GeminiServiceError(
                    f"The configured Gemini model '{self.model}' could not process image input. "
                    "Set GEMINI_MODEL in backend/.env to a Gemini vision-capable model and restart the backend."
                ) from exc
            raise self._api_error(exc) from exc

    async def test_connection(self) -> Dict[str, Any]:
        await self.generate_text("Reply with exactly: Gemini connection successful.", temperature=0)
        return {
            "connected": True,
            "provider": "Google Gemini",
            "model": self.model,
            "message": f"Connected to Google Gemini ({self.model}).",
        }

    @staticmethod
    def build_chat_prompt(
        question: str,
        class_grade: str = "Class 10",
        subject: str = "Science",
        response_style: str = "detailed",
        education_level: str = "School",
        university: str = "",
        scheme: str = "",
        branch: str = "General",
        academic_year: str = "",
        semester: str = "",
        context_chunks: Optional[List[Dict[str, Any]]] = None,
        chat_history: Optional[List[Dict[str, str]]] = None,
        document_selected: bool = False,
    ) -> str:
        system_intro = BASE_SYSTEM_PROMPT.format(class_grade=class_grade, subject=subject)
        academic_context = ""
        if not (
            education_level == "General"
            and class_grade in {"General", "Any Level"}
            and subject in {"General", "Study Material"}
        ):
            academic_context = (
                f"\nAcademic context: {education_level}; university/curriculum: {university or 'Not specified'}; "
                f"scheme: {scheme or 'Not specified'}; branch: {branch}; "
                f"academic year: {academic_year or 'Not specified'}; semester: {semester or 'Not specified'}."
            )
        style_instruction = RESPONSE_STYLE_GUIDES.get(
            response_style.lower(), RESPONSE_STYLE_GUIDES["detailed"]
        )
        curriculum_guard = ""
        if document_selected and not context_chunks:
            curriculum_guard = """
Uploaded-material guard: A study document is selected, but no relevant excerpts were retrieved for this question.
Clearly say that the selected material did not provide enough information. Do not answer as if the material supports a claim, and do not replace it with unrelated general knowledge.
"""
        if education_level == "Engineering" and not context_chunks:
            curriculum_guard += """
VTU curriculum safety: No verified VTU syllabus or selected study-material excerpts are available in this request.
Do not invent VTU course names, codes, scheme details, module topics, or exam patterns. If asked for VTU-specific facts, say the verified information is unavailable. You may explain a general academic concept only if you clearly label it as general and not verified against VTU.
"""

        rag_section = ""
        if context_chunks:
            rag_section = "\n\n=== RELEVANT STUDY MATERIAL EXCERPTS FROM STUDENT'S UPLOADED PDF ===\n"
            for index, chunk in enumerate(context_chunks, start=1):
                document = chunk.get("document", "Document")
                page = chunk.get("page", 1)
                text = chunk.get("content", "").strip()
                rag_section += f"\n--- Excerpt {index} [From: {document}, Page: {page}] ---\n{text}\n"
            rag_section += """\n=== INSTRUCTIONS REGARDING EXCERPTS ===
1. Treat the provided excerpts as the only evidence for claims attributed to the selected document.
2. Cite document name and page number for supported claims.
3. If the excerpts do not contain enough information, say so plainly. Do not invent PDF content, citations, or unsupported facts.
4. Do not supplement a document-grounded answer with facts from general knowledge or other sources.
"""

        conversation_context = ""
        if chat_history:
            conversation_context = "\n\n=== RECENT CONVERSATION HISTORY ===\n"
            for message in chat_history[-8:]:
                role = "Student" if message.get("role") == "user" else "ExamMate AI"
                conversation_context += f"{role}: {message.get('content', '')}\n"

        return f"""{system_intro}
{academic_context}

{style_instruction}
{curriculum_guard}
{rag_section}
{conversation_context}

Student's Question: {question}

ExamMate AI Tutor Answer:"""


gemini_service = GeminiService()
