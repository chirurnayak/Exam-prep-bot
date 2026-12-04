import datetime
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pymupdf
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.database import Base, get_db
from app.main import app
from app.models import AIUsage, User
from app.services.examination_service import examination_service
from app.services.gemini_service import GeminiServiceError
from app.security import _auth_attempt_lock, _auth_attempts


MCQ_QUESTIONS = {
    "questions": [
        {
            "question_text": "Which planet is closest to the Sun?",
            "question_type": "mcq",
            "options": ["Venus", "Mercury", "Earth", "Mars"],
            "correct_answer": "Mercury",
            "explanation": "Mercury is the innermost planet.",
            "marks": 1,
        },
        {
            "question_text": "How many sides does a hexagon have?",
            "question_type": "mcq",
            "options": ["Five", "Six", "Seven", "Eight"],
            "correct_answer": "Six",
            "explanation": "A hexagon has six sides.",
            "marks": 1,
        },
    ]
}


class ExaminationApiTests(unittest.IsolatedAsyncioTestCase):
    def test_exam_parser_accepts_json_array_responses(self):
        response = json.dumps([
            {
                "question_text": "Which process changes liquid water into vapor?",
                "question_type": "mcq",
                "options": ["Evaporation", "Condensation", "Precipitation", "Collection"],
                "correct_answer": "Evaporation",
                "explanation": "Evaporation changes liquid water into vapor.",
                "marks": 1,
            }
        ])

        questions = examination_service._parse_questions(response)

        self.assertEqual(len(questions), 1)
        self.assertEqual(questions[0]["correct_answer"], "Evaporation")

    async def asyncSetUp(self):
        with _auth_attempt_lock:
            _auth_attempts.clear()
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.TestSession = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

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
                "full_name": "Test Student",
                "email": "student@example.com",
                "password": "Strong-Testing-123",
            },
        )
        self.assertEqual(signed_up.status_code, 201, signed_up.text)
        signed_in = await self.client.post(
            "/api/auth/signin",
            json={"email": "student@example.com", "password": "Strong-Testing-123"},
        )
        self.assertEqual(signed_in.status_code, 200, signed_in.text)

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    async def create_exam(self, payload=None):
        exam_payload = {
            "title": "Timed MCQ Test",
            "subject": "General Knowledge",
            "topic": "Science and mathematics",
            "question_count": 2,
            "duration_minutes": 5,
            "question_types": ["mcq"],
            "difficulty": "Mixed",
            "negative_marking": 0.25,
            "source_mode": "ai_only",
        }
        exam_payload.update(payload or {})
        generated_questions = MCQ_QUESTIONS["questions"][:exam_payload["question_count"]]
        with patch(
            "app.services.examination_service.gemini_service.generate_json",
            new=AsyncMock(return_value=json.dumps({"questions": generated_questions})),
        ):
            response = await self.client.post("/api/examinations/", json=exam_payload)
        return response

    async def test_examination_and_attempts_are_private_to_the_owner(self):
        created = await self.create_exam()
        self.assertEqual(created.status_code, 200, created.text)
        started = await self.client.post(f"/api/examinations/{created.json()['id']}/start")
        self.assertEqual(started.status_code, 200, started.text)

        unauthenticated = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        )
        second_user = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        )
        try:
            response = await unauthenticated.get("/api/examinations/")
            self.assertEqual(response.status_code, 401)

            response = await second_user.post(
                "/api/auth/signup",
                json={
                    "full_name": "Another Student",
                    "email": "another@example.com",
                    "password": "Another-Testing-123",
                },
            )
            self.assertEqual(response.status_code, 201, response.text)
            response = await second_user.post(
                "/api/auth/signin",
                json={"email": "another@example.com", "password": "Another-Testing-123"},
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual((await second_user.get("/api/examinations/")).json(), [])
            self.assertEqual(
                (await second_user.get(f"/api/examinations/detail/{created.json()['id']}")).status_code,
                404,
            )
            self.assertEqual(
                (await second_user.get(
                    f"/api/examinations/attempts/{started.json()['attempt_id']}"
                )).status_code,
                404,
            )
        finally:
            await unauthenticated.aclose()
            await second_user.aclose()

    async def test_session_can_be_signed_out_and_ai_routes_enforce_quota(self):
        current = await self.client.get("/api/auth/me")
        self.assertEqual(current.status_code, 200, current.text)

        with patch("app.security.GEMINI_DAILY_LIMIT_PER_USER", 0):
            limited = await self.client.post("/api/settings/test-gemini")
            self.assertEqual(limited.status_code, 429, limited.text)
            settings = await self.client.get("/api/settings/")
            self.assertEqual(settings.status_code, 200, settings.text)

        signed_out = await self.client.post("/api/auth/signout")
        self.assertEqual(signed_out.status_code, 200, signed_out.text)
        current = await self.client.get("/api/auth/me")
        self.assertEqual(current.status_code, 401)

    async def test_developer_ai_mode_keeps_auth_and_shared_limit(self):
        response_payload = {
            "connected": True,
            "provider": "Google Gemini",
            "model": "test-model",
            "message": "Connected.",
        }
        with (
            patch("app.security.DEV_AI_TEST_MODE", True),
            patch("app.security.GEMINI_DAILY_LIMIT_PER_USER", 0),
            patch("app.security.GEMINI_DAILY_LIMIT_GLOBAL", 1),
            patch(
                "app.routers.settings.gemini_service.test_connection",
                new=AsyncMock(return_value=response_payload),
            ),
        ):
            response = await self.client.post("/api/settings/test-gemini")
            self.assertEqual(response.status_code, 200, response.text)

            unauthenticated = httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            )
            try:
                rejected = await unauthenticated.post("/api/settings/test-gemini")
                self.assertEqual(rejected.status_code, 401, rejected.text)
            finally:
                await unauthenticated.aclose()

            db = self.TestSession()
            try:
                user = db.query(User).filter(User.email == "student@example.com").one()
                today = datetime.date.today().isoformat()
                user_usage = (
                    db.query(AIUsage)
                    .filter(
                        AIUsage.scope == f"user:{user.id}",
                        AIUsage.usage_date == today,
                    )
                    .one()
                )
                global_usage = (
                    db.query(AIUsage)
                    .filter(AIUsage.scope == "global", AIUsage.usage_date == today)
                    .one()
                )
                self.assertEqual(user_usage.request_count, 1)
                self.assertEqual(global_usage.request_count, 1)
            finally:
                db.close()

            globally_limited = await self.client.post("/api/settings/test-gemini")
            self.assertEqual(globally_limited.status_code, 429, globally_limited.text)

    async def test_mcq_attempt_autosaves_submits_read_only_and_appears_in_history(self):
        created = await self.create_exam()
        self.assertEqual(created.status_code, 200, created.text)
        exam = created.json()
        self.assertEqual(exam["question_count"], 2)

        started = await self.client.post(f"/api/examinations/{exam['id']}/start")
        self.assertEqual(started.status_code, 200, started.text)
        attempt = started.json()
        self.assertEqual(attempt["status"], "active")
        self.assertNotIn("correct_answer", attempt["questions"][0])
        first_question, second_question = attempt["questions"]

        saved = await self.client.patch(
            f"/api/examinations/attempts/{attempt['attempt_id']}/progress",
            json={
                "answers": [
                    {"question_id": first_question["id"], "answer": "Mercury"},
                    {"question_id": second_question["id"], "answer": "Five"},
                ],
                "visited_question_ids": [first_question["id"], second_question["id"]],
                "review_question_ids": [second_question["id"]],
            },
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        recovered = await self.client.get(f"/api/examinations/attempts/{attempt['attempt_id']}")
        self.assertEqual(recovered.status_code, 200, recovered.text)
        self.assertEqual(recovered.json()["answers"][0]["answer"], "Mercury")
        self.assertTrue(recovered.json()["answers"][1]["marked_for_review"])

        submitted = await self.client.post(f"/api/examinations/attempts/{attempt['attempt_id']}/submit")
        self.assertEqual(submitted.status_code, 200, submitted.text)
        result = submitted.json()["result"]
        self.assertEqual(result["correct_count"], 1)
        self.assertEqual(result["incorrect_count"], 1)
        self.assertEqual(result["reviewed_count"], 1)
        self.assertEqual(result["score"], 0.75)
        self.assertEqual(len(result["evaluations"]), 2)

        rejected_edit = await self.client.patch(
            f"/api/examinations/attempts/{attempt['attempt_id']}/progress",
            json={"answers": [{"question_id": first_question["id"], "answer": "Earth"}]},
        )
        self.assertEqual(rejected_edit.status_code, 409)

        history = await self.client.get("/api/examinations/history")
        self.assertEqual(history.status_code, 200, history.text)
        self.assertEqual(len(history.json()), 1)
        self.assertEqual(history.json()[0]["attempt_id"], attempt["attempt_id"])

        retried = await self.client.post(f"/api/examinations/attempts/{attempt['attempt_id']}/retry")
        self.assertEqual(retried.status_code, 200, retried.text)
        self.assertNotEqual(retried.json()["attempt_id"], attempt["attempt_id"])
        self.assertEqual(retried.json()["status"], "active")

    async def test_written_answer_is_ai_evaluated_and_labelled_as_estimate(self):
        generation_response = {
            "questions": [
                {
                    "question_text": "Explain why plants need sunlight.",
                    "question_type": "short_answer",
                    "correct_answer": "Sunlight provides energy for photosynthesis.",
                    "marking_guide": "Mention photosynthesis and energy.",
                    "marks": 2,
                }
            ]
        }
        evaluation_response = {
            "evaluations": [
                {
                    "question_id": 1,
                    "marks_awarded": 1.5,
                    "is_correct": True,
                    "feedback": "Good explanation.",
                    "missing_points": ["Mention chlorophyll."],
                    "answer_structure_feedback": "Clear and concise.",
                }
            ]
        }
        with patch(
            "app.services.examination_service.gemini_service.generate_json",
            new=AsyncMock(side_effect=[
                json.dumps(generation_response),
                json.dumps(evaluation_response),
            ]),
        ):
            created = await self.client.post(
                "/api/examinations/",
                json={
                    "title": "Written Response Test",
                    "subject": "Biology",
                    "question_count": 1,
                    "duration_minutes": 10,
                    "question_types": ["short_answer"],
                    "difficulty": "Medium",
                    "source_mode": "ai_only",
                },
            )
            self.assertEqual(created.status_code, 200, created.text)
            started = await self.client.post(f"/api/examinations/{created.json()['id']}/start")
            question = started.json()["questions"][0]
            submitted = await self.client.post(
                f"/api/examinations/attempts/{started.json()['attempt_id']}/submit",
                json={
                    "answers": [{"question_id": question["id"], "answer": "It supplies energy for photosynthesis."}],
                    "visited_question_ids": [question["id"]],
                    "review_question_ids": [],
                },
            )

        self.assertEqual(submitted.status_code, 200, submitted.text)
        evaluation = submitted.json()["result"]["evaluations"][0]
        self.assertEqual(evaluation["marks_awarded"], 1.5)
        self.assertTrue(evaluation["is_ai_estimate"])
        self.assertEqual(evaluation["missing_points"], ["Mention chlorophyll."])

    async def test_failed_written_evaluation_can_be_retried_after_submission(self):
        generation_response = {
            "questions": [
                {
                    "question_text": "Give one use of water.",
                    "question_type": "short_answer",
                    "correct_answer": "Water is used for drinking.",
                    "marking_guide": "Name one valid use.",
                    "marks": 1,
                }
            ]
        }
        successful_evaluation = {
            "evaluations": [
                {
                    "question_id": 1,
                    "marks_awarded": 1,
                    "is_correct": True,
                    "feedback": "Correct.",
                    "missing_points": [],
                    "answer_structure_feedback": "",
                }
            ]
        }
        with patch(
            "app.services.examination_service.gemini_service.generate_json",
            new=AsyncMock(side_effect=[
                json.dumps(generation_response),
                GeminiServiceError("Gemini is temporarily unavailable."),
                json.dumps(successful_evaluation),
            ]),
        ):
            created = await self.client.post(
                "/api/examinations/",
                json={
                    "title": "Retry Written Evaluation",
                    "subject": "Science",
                    "question_count": 1,
                    "duration_minutes": 5,
                    "question_types": ["short_answer"],
                    "difficulty": "Easy",
                    "source_mode": "ai_only",
                },
            )
            started = await self.client.post(f"/api/examinations/{created.json()['id']}/start")
            question = started.json()["questions"][0]
            submission = await self.client.post(
                f"/api/examinations/attempts/{started.json()['attempt_id']}/submit",
                json={
                    "answers": [{"question_id": question["id"], "answer": "For drinking."}],
                    "visited_question_ids": [question["id"]],
                },
            )
            self.assertEqual(submission.status_code, 200, submission.text)
            self.assertIsNotNone(submission.json()["result"]["evaluation_error"])

            retried = await self.client.post(
                f"/api/examinations/attempts/{started.json()['attempt_id']}/reevaluate"
            )

        self.assertEqual(retried.status_code, 200, retried.text)
        self.assertIsNone(retried.json()["result"]["evaluation_error"])
        self.assertEqual(retried.json()["result"]["score"], 1)

    async def test_paper_only_uses_source_questions_without_ai_generation(self):
        source_question = {
            "question_text": "What is 2 + 2?",
            "question_type": "mcq",
            "options": ["3", "4", "5", "6"],
            "correct_answer": "4",
            "answer_source": "paper",
            "marks": 2,
        }
        response = await self.create_exam({
            "title": "Past Paper",
            "question_count": 1,
            "source_mode": "paper_only",
            "source_questions": [source_question],
            "source_labels": ["previous-year.pdf"],
        })

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["questions"][0]["source_type"], "paper")
        self.assertEqual(response.json()["source_labels"], ["previous-year.pdf"])

    async def test_mixed_source_fills_missing_question_type_with_new_ai_question(self):
        source_question = {
            "question_text": "Which organ pumps blood?",
            "question_type": "mcq",
            "options": ["Heart", "Lung", "Kidney", "Liver"],
            "correct_answer": "Heart",
            "answer_source": "paper",
            "marks": 1,
        }
        generated_question = {
            "question_text": "Briefly explain why the heart is important.",
            "question_type": "short_answer",
            "correct_answer": "It pumps blood around the body.",
            "marking_guide": "Explain that the heart circulates blood.",
            "marks": 1,
        }
        with patch(
            "app.services.examination_service.gemini_service.generate_json",
            new=AsyncMock(return_value=json.dumps({"questions": [generated_question]})),
        ):
            response = await self.client.post(
                "/api/examinations/",
                json={
                    "title": "Mixed Past Paper Test",
                    "subject": "Biology",
                    "question_count": 2,
                    "duration_minutes": 10,
                    "question_types": ["mcq", "short_answer"],
                    "difficulty": "Medium",
                    "source_mode": "mix",
                    "source_questions": [source_question],
                },
            )

        self.assertEqual(response.status_code, 200, response.text)
        questions = response.json()["questions"]
        self.assertEqual([question["question_type"] for question in questions], ["mcq", "short_answer"])
        self.assertEqual([question["source_type"] for question in questions], ["paper", "ai"])

    async def test_mixed_generation_uses_four_options_to_recognize_mislabeled_mcq_and_scores_both_types(self):
        generated_questions = [
            {
                "question_text": "Which planet is closest to the Sun?",
                "question_type": "short_answer",
                "options": ["Venus", "Mercury", "Earth", "Mars"],
                "correct_answer": "Mercury",
                "explanation": "Mercury is the innermost planet.",
                "marks": 1,
            },
            {
                "question_text": "Why do plants need sunlight?",
                "question_type": "short_answer",
                "correct_answer": "Sunlight provides energy for photosynthesis.",
                "marking_guide": "Mention photosynthesis and energy.",
                "marks": 1,
            },
        ]
        evaluation_response = {
            "evaluations": [
                {
                    "question_id": 2,
                    "marks_awarded": 1,
                    "is_correct": True,
                    "feedback": "Correct.",
                    "missing_points": [],
                    "answer_structure_feedback": "",
                }
            ]
        }
        with patch(
            "app.services.examination_service.gemini_service.generate_json",
            new=AsyncMock(side_effect=[
                json.dumps({"questions": generated_questions}),
                json.dumps(evaluation_response),
            ]),
        ):
            created = await self.client.post(
                "/api/examinations/",
                json={
                    "title": "Mixed Examination",
                    "subject": "Science",
                    "question_count": 2,
                    "duration_minutes": 10,
                    "question_types": ["mcq", "short_answer"],
                    "difficulty": "Medium",
                    "source_mode": "ai_only",
                },
            )
            self.assertEqual(created.status_code, 200, created.text)
            questions = created.json()["questions"]
            self.assertEqual([question["question_type"] for question in questions], ["mcq", "short_answer"])
            self.assertEqual(len(questions[0]["options"]), 4)
            self.assertIsNone(questions[1]["options"])

            started = await self.client.post(f"/api/examinations/{created.json()['id']}/start")
            attempt = started.json()
            self.assertEqual(attempt["questions"][0]["question_type"], "mcq")
            self.assertEqual(len(attempt["questions"][0]["options"]), 4)
            self.assertIsNone(attempt["questions"][1]["options"])
            submitted = await self.client.post(
                f"/api/examinations/attempts/{attempt['attempt_id']}/submit",
                json={
                    "answers": [
                        {"question_id": attempt["questions"][0]["id"], "answer": "Mercury"},
                        {"question_id": attempt["questions"][1]["id"], "answer": "For photosynthesis."},
                    ],
                    "visited_question_ids": [question["id"] for question in attempt["questions"]],
                },
            )

        self.assertEqual(submitted.status_code, 200, submitted.text)
        result = submitted.json()["result"]
        self.assertEqual(result["correct_count"], 2)
        self.assertEqual(result["score"], 2)
        self.assertEqual([item["question_type"] for item in result["evaluations"]], ["mcq", "short_answer"])

    async def test_pdf_mixed_source_preserves_mcq_options_and_generates_selected_short_answer(self):
        generated_short_answer = {
            "question_text": "State one function of chlorophyll.",
            "question_type": "short_answer",
            "correct_answer": "It absorbs light energy for photosynthesis.",
            "marking_guide": "Mention absorption of light energy.",
            "marks": 1,
        }
        document = pymupdf.open()
        page = document.new_page()
        page.insert_text((72, 72), "Which gas do plants absorb? A) Oxygen B) Nitrogen C) Carbon dioxide D) Hydrogen")
        pdf_bytes = document.tobytes()
        document.close()

        with patch(
            "app.services.examination_service.gemini_service.generate_json",
            new=AsyncMock(return_value=json.dumps({"questions": [generated_short_answer]})),
        ):
            preview = await self.client.post(
                "/api/examinations/sources/preview",
                files={"files": ("biology-paper.pdf", pdf_bytes, "application/pdf")},
            )
            self.assertEqual(preview.status_code, 200, preview.text)
            source_questions = preview.json()["sources"][0]["questions"]
            self.assertEqual(source_questions[0]["question_type"], "mcq")
            self.assertEqual(len(source_questions[0]["options"]), 4)

            created = await self.client.post(
                "/api/examinations/",
                json={
                    "title": "PDF Mixed Examination",
                    "subject": "Biology",
                    "question_count": 2,
                    "duration_minutes": 10,
                    "question_types": ["mcq", "short_answer"],
                    "difficulty": "Medium",
                    "source_mode": "mix",
                    "source_questions": source_questions,
                    "source_labels": ["biology-paper.pdf"],
                },
            )

        self.assertEqual(created.status_code, 200, created.text)
        questions = created.json()["questions"]
        self.assertEqual([question["question_type"] for question in questions], ["mcq", "short_answer"])
        self.assertEqual([question["source_type"] for question in questions], ["paper", "ai"])

    async def test_pdf_paper_only_supports_mcq_short_answer_and_mixed_selections(self):
        document = pymupdf.open()
        page = document.new_page()
        page.insert_text(
            (72, 72),
            "1. Which gas do plants absorb?\n"
            "A) Oxygen\nB) Nitrogen\nC) Carbon dioxide\nD) Hydrogen\n"
            "2. State one function of chlorophyll.",
        )
        pdf_bytes = document.tobytes()
        document.close()

        preview = await self.client.post(
            "/api/examinations/sources/preview",
            files={"files": ("biology-paper.pdf", pdf_bytes, "application/pdf")},
        )
        self.assertEqual(preview.status_code, 200, preview.text)
        source_questions = preview.json()["sources"][0]["questions"]

        for requested_types, requested_count, expected_types in (
            (["mcq"], 1, ["mcq"]),
            (["short_answer"], 1, ["short_answer"]),
            (["mcq", "short_answer"], 2, ["mcq", "short_answer"]),
        ):
            created = await self.client.post(
                "/api/examinations/",
                json={
                    "title": "PDF Type Selection",
                    "subject": "Biology",
                    "question_count": requested_count,
                    "duration_minutes": 10,
                    "question_types": requested_types,
                    "difficulty": "Medium",
                    "source_mode": "paper_only",
                    "source_questions": source_questions,
                    "source_labels": ["biology-paper.pdf"],
                },
            )
            self.assertEqual(created.status_code, 200, created.text)
            questions = created.json()["questions"]
            self.assertEqual([question["question_type"] for question in questions], expected_types)
            for question in questions:
                if question["question_type"] == "mcq":
                    self.assertEqual(len(question["options"]), 4)
                else:
                    self.assertIsNone(question["options"])

    async def test_incomplete_mcq_is_rejected_instead_of_downgraded_to_written(self):
        incomplete_mcq = {
            "questions": [{
                "question_text": "Which planet is closest to the Sun?",
                "question_type": "short_answer",
                "options": ["Venus", "Mercury", "Earth"],
                "correct_answer": "Mercury",
            }]
        }
        with patch(
            "app.services.examination_service.gemini_service.generate_json",
            new=AsyncMock(return_value=json.dumps(incomplete_mcq)),
        ):
            response = await self.client.post(
                "/api/examinations/",
                json={
                    "title": "Incomplete MCQ",
                    "subject": "Science",
                    "question_count": 1,
                    "duration_minutes": 5,
                    "question_types": ["mcq"],
                    "difficulty": "Easy",
                    "source_mode": "ai_only",
                },
            )
        self.assertEqual(response.status_code, 422)
        self.assertIn("exactly four", response.json()["detail"])

    async def test_image_source_preview_uses_vision_and_does_not_store_upload(self):
        expected_question = {
            "question_text": "Name the process shown in the diagram.",
            "question_type": "short_answer",
            "correct_answer": "Photosynthesis",
            "answer_source": "ai_estimate",
            "marks": 1,
        }
        with patch.object(
            examination_service,
            "extract_questions_from_image",
            new=AsyncMock(return_value=[expected_question]),
        ) as extract_image:
            response = await self.client.post(
                "/api/examinations/sources/preview",
                files={"files": ("diagram.png", b"\x89PNG\r\n\x1a\nimage-content", "image/png")},
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["question_count"], 1)
        self.assertEqual(response.json()["sources"][0]["source_label"], "diagram.png")
        self.assertEqual(extract_image.await_args.args[1], "image/png")

    async def test_pdf_source_preview_extracts_text_from_memory(self):
        question = {
            "question_text": "1. Define photosynthesis.",
            "question_type": "short_answer",
            "correct_answer": "The process by which plants make food using light.",
            "answer_source": "ai_estimate",
            "marks": 2,
        }
        document = pymupdf.open()
        page = document.new_page()
        page.insert_text((72, 72), "1. Define photosynthesis.")
        pdf_bytes = document.tobytes()
        document.close()

        with patch.object(
            examination_service,
            "extract_questions_from_text",
            new=AsyncMock(return_value=[question]),
        ) as extract_text:
            response = await self.client.post(
                "/api/examinations/sources/preview",
                files={"files": ("paper.pdf", pdf_bytes, "application/pdf")},
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["question_count"], 1)
        self.assertIn("Define photosynthesis", extract_text.await_args.args[0])

    async def test_expired_attempt_is_submitted_using_server_deadline(self):
        created = await self.create_exam()
        started = await self.client.post(f"/api/examinations/{created.json()['id']}/start")
        attempt_id = started.json()["attempt_id"]
        later = datetime.datetime.utcnow() + datetime.timedelta(minutes=6)
        with patch("app.routers.examinations._now", return_value=later):
            recovered = await self.client.get(f"/api/examinations/attempts/{attempt_id}")

        self.assertEqual(recovered.status_code, 200, recovered.text)
        self.assertEqual(recovered.json()["status"], "submitted")
        self.assertEqual(recovered.json()["result"]["unanswered_count"], 2)


if __name__ == "__main__":
    unittest.main()
