import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.services.gemini_service import GeminiService, GeminiServiceError, gemini_service
from app.services.quiz_service import QuizService


class GeminiServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_api_key_returns_configuration_error(self):
        service = GeminiService(api_key="")

        with self.assertRaisesRegex(GeminiServiceError, "GEMINI_API_KEY"):
            await service.generate_text("Explain photosynthesis.")

    async def test_text_generation_uses_gemini_and_returns_text(self):
        models = SimpleNamespace(
            generate_content=AsyncMock(return_value=SimpleNamespace(text="A plant makes food.")),
        )
        service = GeminiService(api_key="test-key", model="gemini-test")
        service._client = SimpleNamespace(aio=SimpleNamespace(models=models))

        answer = await service.generate_text("Explain photosynthesis.")

        self.assertEqual(answer, "A plant makes food.")
        self.assertEqual(models.generate_content.await_args.kwargs["model"], "gemini-test")

    async def test_easy_quiz_is_generated_from_selected_pdf_context(self):
        generated_questions = {
            "topic_not_found": False,
            "questions": [
                {
                    "question_text": "Which pigment absorbs light?",
                    "options": ["Chlorophyll", "Haemoglobin", "Insulin", "Keratin"],
                    "correct_answer": "Chlorophyll",
                    "explanation": "The provided material identifies chlorophyll as the light-absorbing pigment.",
                }
            ],
        }
        with patch.object(
            gemini_service,
            "generate_json",
            new=AsyncMock(return_value=json.dumps(generated_questions)),
        ) as generate_json:
            questions = await QuizService.generate_quiz_questions(
                topic="Photosynthesis",
                difficulty="Easy",
                question_count=1,
                document_ids=[17],
                source_chunks=[
                    {
                        "document": "science.pdf",
                        "page": 2,
                        "content": "Chlorophyll absorbs light energy for photosynthesis.",
                    }
                ],
            )

        self.assertEqual(len(questions), 1)
        self.assertEqual(len(questions[0]["options"]), 4)
        self.assertEqual(questions[0]["correct_answer"], "Chlorophyll")
        self.assertIn("science.pdf", generate_json.await_args.args[0])


if __name__ == "__main__":
    unittest.main()
