import json
import logging
import re
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy.orm import Session

from app.security import consume_ai_usage
from app.services.gemini_service import GeminiServiceError, gemini_service

logger = logging.getLogger(__name__)

QUESTION_TYPES = {"mcq", "short_answer", "long_answer"}
QUESTION_TYPE_ALIASES = {
    "multiple choice": "mcq",
    "multiple_choice": "mcq",
    "short": "short_answer",
    "short answer": "short_answer",
    "written": "long_answer",
    "long": "long_answer",
    "long answer": "long_answer",
}


class ExaminationService:
    @staticmethod
    def _consume_usage(db: Optional[Session], owner_id: Optional[int]) -> None:
        if owner_id is None:
            return
        if db is None:
            raise RuntimeError("A database session is required to record AI usage.")
        consume_ai_usage(db, owner_id)

    @staticmethod
    def _parse_questions(response_text: str) -> List[Dict[str, Any]]:
        try:
            response = json.loads(response_text)
        except (json.JSONDecodeError, TypeError) as exc:
            logger.warning("Gemini returned invalid examination JSON (%s).", type(exc).__name__)
            raise ValueError("The AI returned an invalid question set. Please try again.") from exc

        if isinstance(response, list):
            questions = response
        elif isinstance(response, dict):
            questions = response.get("questions")
        else:
            questions = None
        if not isinstance(questions, list) or not questions:
            raise ValueError("No readable questions were found. Upload a clearer paper or add a topic.")
        return [ExaminationService._normalize_question(question) for question in questions]

    @staticmethod
    def _normalize_question(question: Any, allow_missing_answer: bool = False) -> Dict[str, Any]:
        if not isinstance(question, dict):
            raise ValueError("A question in the AI response was incomplete.")

        question_text = str(question.get("question_text") or "").strip()
        if not question_text:
            raise ValueError("A question in the AI response was missing its wording.")

        question_type = str(question.get("question_type") or "").strip().casefold()
        question_type = QUESTION_TYPE_ALIASES.get(question_type, question_type)
        raw_options = question.get("options")
        if raw_options is not None and not isinstance(raw_options, list):
            raise ValueError(f'The question "{question_text[:80]}" has invalid answer options.')
        options = [str(option).strip() for option in (raw_options or [])]
        has_options = bool(options)
        if has_options and any(not option for option in options):
            raise ValueError(f'The MCQ "{question_text[:80]}" contains an empty answer option.')

        if has_options or question_type == "mcq":
            question_type = "mcq"
            if len(options) != 4:
                raise ValueError(f'The MCQ "{question_text[:80]}" must have exactly four answer options.')
        elif question_type not in QUESTION_TYPES:
            raise ValueError(f'The question "{question_text[:80]}" has an invalid or missing question type.')
        if question_type == "mcq" and len(set(option.casefold() for option in options)) != 4:
            raise ValueError("A multiple-choice question contains duplicate options.")

        correct_answer = str(question.get("correct_answer") or "").strip()
        if question_type == "mcq":
            if correct_answer.upper() in {"A", "B", "C", "D"}:
                option_index = ord(correct_answer.upper()) - ord("A")
                if option_index < len(options):
                    correct_answer = options[option_index]
            valid_answer = correct_answer and correct_answer.casefold() in {
                option.casefold() for option in options
            }
            if not valid_answer and not allow_missing_answer:
                raise ValueError(f'The MCQ "{question_text[:80]}" has no valid answer key.')
            if not valid_answer:
                correct_answer = ""

        try:
            marks = float(question.get("marks") or 1)
        except (TypeError, ValueError) as exc:
            raise ValueError("A question has an invalid mark value.") from exc
        if marks <= 0 or marks > 100:
            raise ValueError("Question marks must be greater than zero and at most 100.")

        answer_source = question.get("answer_source")
        answer_source = "paper" if answer_source == "paper" else "ai_estimate"
        return {
            "question_text": question_text,
            "question_type": question_type,
            "options": options if question_type == "mcq" else None,
            "correct_answer": correct_answer or None,
            "explanation": str(question.get("explanation") or "").strip(),
            "marking_guide": str(question.get("marking_guide") or "").strip(),
            "marks": marks,
            "answer_source": answer_source,
        }

    @staticmethod
    def _question_extraction_prompt(source_text: str, source_label: str) -> str:
        return f"""Extract only questions that are clearly readable in the supplied exam paper.
The source is "{source_label}". Do not invent, complete, paraphrase, or add questions.
Preserve the original numbering and wording as closely as possible. Mark unclear text with [unclear] rather than guessing.
Classify each question as mcq, short_answer, or long_answer. Include options only when they are visible.
If a question has four answer choices, classify it as mcq even if another type label seems plausible.
An MCQ must have exactly four non-empty, distinct options and a correct_answer matching one option.
If an official answer key or marking guide is visible, copy it and set answer_source to "paper".
If no key is visible, solve the question or provide an expected answer/marking guide and set answer_source to "ai_estimate".
For short/long answers, include a concise expected answer and marking_guide where possible.
If the page contains no readable questions, return an empty questions array.

Readable paper text:
{source_text[:60000]}

Return only JSON with this shape:
{{"questions":[{{"question_text":"...", "question_type":"mcq|short_answer|long_answer",
"options":["..."], "correct_answer":"...", "explanation":"...", "marking_guide":"...",
"marks":1, "answer_source":"paper|ai_estimate"}}]}}"""

    @staticmethod
    async def extract_questions_from_text(
        source_text: str,
        source_label: str,
        owner_id: Optional[int] = None,
        db: Optional[Session] = None,
    ) -> List[Dict[str, Any]]:
        if len(source_text.strip()) < 20:
            raise ValueError("The selected source contains too little readable text to extract questions.")
        questions = ExaminationService.extract_questions_programmatically(source_text)
        if questions:
            return questions

        raise ValueError(
            f'"{source_label}" was readable, but no clearly numbered questions could be identified. '
            "Use a clearer PDF or image with question numbers and separated options."
        )

    @staticmethod
    async def extract_questions_from_image(
        image_data: bytes,
        mime_type: str,
        source_label: str,
        context_text: str = "",
        owner_id: Optional[int] = None,
        db: Optional[Session] = None,
    ) -> List[Dict[str, Any]]:
        import pymupdf as fitz

        try:
            document = fitz.open(stream=image_data, filetype="jpg" if "jpeg" in mime_type else mime_type.split("/")[-1])
            if document.is_encrypted:
                raise ValueError("The uploaded image is encrypted.")
            text_parts = []
            for page_number, page in enumerate(document, start=1):
                text = page.get_text("text").strip()
                if len(text) < 40:
                    text_page = page.get_textpage_ocr(language="eng", dpi=200, full=False)
                    text = page.get_text("text", textpage=text_page).strip()
                if text:
                    text_parts.append(f"[Page {page_number}] {text}")
            document.close()
        except Exception as exc:
            document = None
            if isinstance(exc, ValueError):
                raise
            raise ValueError(
                f'"{source_label}" could not be read. The image may be corrupted or Tesseract OCR may be unavailable.'
            ) from exc

        source_text = "\n".join(text_parts)
        questions = ExaminationService.extract_questions_programmatically(source_text)
        if questions:
            return questions
        raise ValueError(
            f'"{source_label}" was opened, but no clearly numbered questions could be identified by OCR.'
        )

    @staticmethod
    def _normalized_text(value: str) -> str:
        return " ".join(re.sub(r"[^a-z0-9]+", " ", value.casefold()).split())

    @staticmethod
    def extract_questions_programmatically(source_text: str) -> List[Dict[str, Any]]:
        text = re.sub(r"\r\n?", "\n", source_text)
        starts = list(re.finditer(
            r"(?m)^(?:\[[^\]]+\]\s*)?(?:Question\s*)?(?:Q\s*)?(\d{1,3})[\s.):-]+",
            text,
            flags=re.IGNORECASE,
        ))
        if not starts:
            cleaned = re.sub(r"\[Page \d+\]\s*", "", text)
            fallback_questions = []
            for paragraph in re.split(r"\n{2,}", cleaned):
                paragraph = " ".join(paragraph.split())
                option_match = re.search(
                    r"\s*A[\).:\s-]+\s*(.*?)\s+B[\).:\s-]+\s*(.*?)\s+C[\).:\s-]+\s*(.*?)\s+D[\).:\s-]+\s*(.*)$",
                    paragraph,
                    flags=re.IGNORECASE,
                )
                if option_match:
                    question_text = paragraph[:option_match.start()].strip()
                    options = [option.strip() for option in option_match.groups()]
                    if len(question_text) >= 3 and len(set(option.casefold() for option in options)) == 4:
                        fallback_questions.append({
                            "question_text": question_text,
                            "question_type": "mcq",
                            "options": options,
                            "correct_answer": None,
                            "explanation": "",
                            "marking_guide": "",
                            "marks": 1.0,
                            "answer_source": "ai_estimate",
                        })
                elif len(paragraph) >= 20:
                    word_count = len(re.findall(r"\b[\w'-]+\b", paragraph))
                    fallback_questions.append({
                        "question_text": paragraph,
                        "question_type": "long_answer" if word_count >= 70 else "short_answer",
                        "options": None,
                        "correct_answer": None,
                        "explanation": "",
                        "marking_guide": "",
                        "marks": 1.0,
                        "answer_source": "ai_estimate",
                    })
            return fallback_questions

        answer_key = {}
        answer_key_pattern = re.compile(
            r"(?:^|\n)\s*(\d{1,3})\s*(?:[:.)-]|\s)\s*([A-D])(?:\b|\s)",
            flags=re.IGNORECASE,
        )
        for match in answer_key_pattern.finditer(text):
            answer_key[match.group(1)] = match.group(2).upper()

        questions = []
        seen = set()
        for index, start in enumerate(starts):
            end = starts[index + 1].start() if index + 1 < len(starts) else len(text)
            block = text[start.end():end].strip()
            block = re.sub(r"\n+\s*(?:OR|and)\s*\n+", "\n", block, flags=re.IGNORECASE)
            lines = [line.strip() for line in block.splitlines() if line.strip()]
            if not lines:
                continue

            option_lines = []
            content_lines = []
            for line in lines:
                option_match = re.match(r"^([A-D])(?:[\).:\s-]+)\s*(.+)$", line, flags=re.IGNORECASE)
                if option_match:
                    option_lines.append(option_match.group(2).strip())
                else:
                    content_lines.append(line)

            question_text = " ".join(content_lines).strip()
            question_text = re.sub(
                r"\b(?:Answer|Ans)\s*[:=-]?\s*[A-D]\b.*$",
                "",
                question_text,
                flags=re.IGNORECASE,
            ).strip()
            if len(question_text) < 3:
                continue

            marks = 1.0
            marks_match = re.search(
                r"(?:\[|\()?(\d+(?:\.\d+)?)\s*(?:marks?|m)(?:\]|\))?",
                question_text,
                flags=re.IGNORECASE,
            )
            if marks_match:
                marks = float(marks_match.group(1))

            options = option_lines if len(option_lines) == 4 else []
            unique_options = len({option.casefold() for option in options}) == 4
            if options and unique_options:
                question_type = "mcq"
            else:
                options = []
                word_count = len(re.findall(r"\b[\w'-]+\b", question_text))
                question_type = "long_answer" if marks >= 5 or word_count >= 70 else "short_answer"

            answer_letter = answer_key.get(start.group(1).upper())
            correct_answer = None
            if question_type == "mcq" and answer_letter:
                option_index = ord(answer_letter) - ord("A")
                if 0 <= option_index < len(options):
                    correct_answer = options[option_index]

            normalized = ExaminationService._normalized_text(question_text)
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            questions.append({
                "question_text": question_text,
                "question_type": question_type,
                "options": options if question_type == "mcq" else None,
                "correct_answer": correct_answer,
                "explanation": "",
                "marking_guide": "",
                "marks": marks,
                "answer_source": "paper" if correct_answer else "ai_estimate",
            })
        return questions

    @staticmethod
    def _question_type_distribution(
        question_count: int,
        question_types: Sequence[str],
        existing_type_counts: Optional[Dict[str, int]] = None,
    ) -> Dict[str, int]:
        existing_type_counts = existing_type_counts or {}
        current_counts = {
            question_type: existing_type_counts.get(question_type, 0)
            for question_type in question_types
        }
        distribution = {question_type: 0 for question_type in question_types}
        for _ in range(question_count):
            question_type = min(
                question_types,
                key=lambda candidate: current_counts[candidate],
            )
            current_counts[question_type] += 1
            distribution[question_type] += 1
        return {
            question_type: count
            for question_type, count in distribution.items()
            if count > 0
        }

    @staticmethod
    def _select_source_questions(
        questions: Sequence[Dict[str, Any]],
        distribution: Dict[str, int],
    ) -> tuple[List[Dict[str, Any]], Dict[str, int]]:
        selected: List[Dict[str, Any]] = []
        selected_counts = {question_type: 0 for question_type in distribution}
        for question in questions:
            question_type = question["question_type"]
            if selected_counts[question_type] < distribution[question_type]:
                selected.append(question)
                selected_counts[question_type] += 1
        return selected, selected_counts

    @staticmethod
    async def _generate_ai_questions(
        question_count: int,
        question_types: Sequence[str],
        difficulty: str,
        subject: str,
        topic: str,
        source_questions: Sequence[Dict[str, Any]],
        context_text: str,
        similar_only: bool,
        existing_type_counts: Optional[Dict[str, int]] = None,
    ) -> List[Dict[str, Any]]:
        distribution = ExaminationService._question_type_distribution(
            question_count,
            question_types,
            existing_type_counts,
        )
        source_context = json.dumps(
            [
                {
                    "question_text": question.get("question_text"),
                    "question_type": question.get("question_type"),
                }
                for question in source_questions
            ],
            ensure_ascii=False,
        )
        prompt = f"""Create exactly {question_count} new examination questions for {subject}.
Requested difficulty: {difficulty}. Topic or units: {topic or "the supplied source material"}.
Question-type distribution: {json.dumps(distribution)}.
Use only the supplied study-material context when it is present; otherwise use standard curriculum knowledge for the named subject and topic.
Do not duplicate or lightly reword any question in the source-question list. Preserve factual accuracy.
For every MCQ, provide exactly four distinct options, one correct_answer copied verbatim from an option, and an explanation.
Always set question_type accurately; never represent a question with four options as short_answer or long_answer.
For short_answer and long_answer questions, provide a model correct_answer and a marking_guide with key points.
Use one consistent marks value of 1 unless a marks override is provided later.
{("These should be similar new practice questions only; do not include the source questions themselves." if similar_only else "")}

Source questions to avoid duplicating:
{source_context}

Study-material context:
{context_text[:60000] or "No uploaded document extracts were selected."}

Return only JSON:
{{"questions":[{{"question_text":"...", "question_type":"mcq|short_answer|long_answer",
"options":["A","B","C","D"], "correct_answer":"...", "explanation":"...",
"marking_guide":"...", "marks":1}}]}}"""
        response_text = await gemini_service.generate_json(prompt, temperature=0.2)
        questions = ExaminationService._parse_questions(response_text)
        if len(questions) != question_count:
            raise ValueError(f"The AI generated {len(questions)} questions instead of {question_count}. Please try again.")
        if any(
            question["question_type"] == "mcq" and len(question["options"] or []) != 4
            for question in questions
        ):
            raise ValueError("The AI returned an MCQ without exactly four answer options. Please try again.")

        counts = {question_type: 0 for question_type in distribution}
        for question in questions:
            if question["question_type"] not in counts:
                raise ValueError("The AI returned a question type that was not selected.")
            counts[question["question_type"]] += 1
        if counts != distribution:
            raise ValueError("The AI returned the wrong mix of question types. Please try again.")

        for question in questions:
            question["answer_source"] = "ai_estimate"
        return questions

    @staticmethod
    async def build_exam_questions(
        *,
        source_mode: str,
        owner_id: Optional[int] = None,
        db: Optional[Session] = None,
        question_count: int,
        question_types: Sequence[str],
        difficulty: str,
        subject: str,
        topic: str,
        marks_per_question: Optional[float],
        source_questions: Sequence[Dict[str, Any]],
        context_text: str,
    ) -> List[Dict[str, Any]]:
        paper_questions = [
            {**ExaminationService._normalize_question(question, allow_missing_answer=True), "source_type": "paper"}
            for question in source_questions
        ]
        paper_questions = [
            question for question in paper_questions
            if question["question_type"] in question_types
        ]
        target_distribution = ExaminationService._question_type_distribution(
            question_count,
            question_types,
        )
        if source_mode == "paper_only":
            selected_questions, selected_counts = ExaminationService._select_source_questions(
                paper_questions,
                target_distribution,
            )
            if not paper_questions:
                raise ValueError("Upload or select a readable question paper for paper-only mode.")
            if len(selected_questions) < question_count:
                raise ValueError(
                    "The source does not contain enough questions in the selected type distribution. "
                    "Reduce the question count or choose a mode that generates additional questions."
                )
        else:
            selected_paper_questions, selected_counts = (
                ExaminationService._select_source_questions(paper_questions, target_distribution)
                if source_mode == "mix"
                else ([], {question_type: 0 for question_type in question_types})
            )
            generated_count = question_count - len(selected_paper_questions)
            generated_questions = []
            if generated_count:
                ExaminationService._consume_usage(db, owner_id)
                generated_questions = await ExaminationService._generate_ai_questions(
                    question_count=generated_count,
                    question_types=question_types,
                    difficulty=difficulty,
                    subject=subject,
                    topic=topic,
                    source_questions=paper_questions,
                    context_text=context_text,
                    similar_only=source_mode == "similar",
                    existing_type_counts=selected_counts if source_mode == "mix" else None,
                )
            selected_questions = selected_paper_questions + [
                {**question, "source_type": "ai"} for question in generated_questions
            ]

        seen_questions = {
            ExaminationService._normalized_text(question["question_text"])
            for question in paper_questions
        } if source_mode == "similar" else set()
        for question in selected_questions:
            normalized = ExaminationService._normalized_text(question["question_text"])
            if not normalized or normalized in seen_questions:
                raise ValueError("The question set contains duplicate or empty questions. Please change the source or try again.")
            seen_questions.add(normalized)
            if marks_per_question is not None:
                question["marks"] = marks_per_question
        actual_distribution = {
            question_type: sum(question["question_type"] == question_type for question in selected_questions)
            for question_type in question_types
        }
        if len(selected_questions) != question_count or actual_distribution != target_distribution:
            raise ValueError("The available questions do not match the selected question-type distribution.")
        return selected_questions

    @staticmethod
    async def evaluate_written_answers(
        questions: Sequence[Any],
        answers_by_question: Dict[int, Any],
        owner_id: Optional[int] = None,
        db: Optional[Session] = None,
    ) -> Dict[int, Dict[str, Any]]:
        items = []
        for question in questions:
            if question.question_type == "mcq":
                continue
            answer = answers_by_question.get(question.id)
            response = (answer.answer if answer else "").strip()
            if not response:
                continue
            items.append({
                "question_id": question.id,
                "question_text": question.question_text,
                "student_answer": response,
                "marking_guide": question.marking_guide or question.correct_answer or "",
                "maximum_marks": question.marks,
            })
        if not items:
            return {}

        ExaminationService._consume_usage(db, owner_id)
        prompt = f"""Evaluate the student's written responses for an examination.
Score fairly against each question's marking guide, awarding partial marks for correct reasoning.
Do not assume facts that are not in the question or guide. Treat the marking guide as guidance, not an inflexible exact-match string.
Return a distinct evaluation for every question_id. Include marks_awarded from 0 to maximum_marks, is_correct only when substantially correct,
feedback, missing_points as a list, and answer_structure_feedback.
This is an AI-generated estimate, not an official score.

Responses:
{json.dumps(items, ensure_ascii=False)}

Return only JSON:
{{"evaluations":[{{"question_id":1,"marks_awarded":0,"is_correct":false,
"feedback":"...", "missing_points":["..."], "answer_structure_feedback":"..."}}]}}"""
        response_text = await gemini_service.generate_json(prompt, temperature=0.1)
        try:
            response = json.loads(response_text)
        except (json.JSONDecodeError, TypeError) as exc:
            logger.warning("Gemini returned invalid written-answer evaluation JSON (%s).", type(exc).__name__)
            raise GeminiServiceError("Gemini returned an invalid written-answer evaluation. The exam was submitted; try evaluation again.") from exc

        evaluations = response.get("evaluations") if isinstance(response, dict) else None
        if not isinstance(evaluations, list):
            raise GeminiServiceError("Gemini did not return written-answer evaluations. The exam was submitted; try evaluation again.")

        maximum_by_id = {item["question_id"]: item["maximum_marks"] for item in items}
        result = {}
        for evaluation in evaluations:
            if not isinstance(evaluation, dict):
                continue
            try:
                question_id = int(evaluation.get("question_id"))
                if question_id not in maximum_by_id:
                    continue
                marks_awarded = float(evaluation.get("marks_awarded", 0))
            except (TypeError, ValueError):
                continue
            if not 0 <= marks_awarded <= maximum_by_id[question_id]:
                raise GeminiServiceError("Gemini returned an invalid written-answer score. The exam was submitted; try evaluation again.")
            missing_points = evaluation.get("missing_points", [])
            if not isinstance(missing_points, list):
                missing_points = []
            result[question_id] = {
                "marks_awarded": marks_awarded,
                "is_correct": bool(evaluation.get("is_correct")),
                "feedback": str(evaluation.get("feedback") or ""),
                "missing_points": [str(point) for point in missing_points],
                "answer_structure_feedback": str(evaluation.get("answer_structure_feedback") or ""),
            }

        if len(result) != len(items):
            raise GeminiServiceError("Gemini did not evaluate every written answer. The exam was submitted; try evaluation again.")
        return result

    @staticmethod
    async def evaluate_submission(
        questions: Sequence[Any],
        answers_by_question: Dict[int, Any],
        negative_marking: float,
        owner_id: Optional[int] = None,
        db: Optional[Session] = None,
    ) -> Dict[str, Any]:
        evaluation_error = None
        try:
            written_evaluations = await ExaminationService.evaluate_written_answers(
                questions,
                answers_by_question,
                owner_id=owner_id,
                db=db,
            )
        except GeminiServiceError as exc:
            written_evaluations = {}
            evaluation_error = str(exc)
        evaluations = []
        score = 0.0
        total_marks = sum(float(question.marks) for question in questions)
        correct_count = 0
        incorrect_count = 0
        unanswered_count = 0
        reviewed_count = 0

        for question in questions:
            answer_row = answers_by_question.get(question.id)
            student_answer = (answer_row.answer if answer_row else "").strip()
            marked_for_review = bool(answer_row and answer_row.marked_for_review)
            if marked_for_review:
                reviewed_count += 1
            if not student_answer:
                unanswered_count += 1
                evaluations.append({
                    "question_id": question.id,
                    "question_text": question.question_text,
                    "question_type": question.question_type,
                    "user_answer": "",
                    "correct_answer": question.correct_answer or "",
                    "explanation": question.explanation or "",
                    "marking_guide": question.marking_guide or "",
                    "marks_awarded": 0.0,
                    "total_marks": float(question.marks),
                    "is_correct": False,
                    "is_unanswered": True,
                    "marked_for_review": marked_for_review,
                    "answer_source": question.answer_source,
                    "is_ai_estimate": question.answer_source != "paper",
                    "feedback": "No answer was provided.",
                    "missing_points": [],
                    "answer_structure_feedback": "",
                    "evaluation_status": "not_answered",
                })
                continue

            if question.question_type == "mcq":
                normalized_answer = student_answer.casefold()
                if normalized_answer in {"a", "b", "c", "d", "e", "f", "g", "h"}:
                    option_index = ord(normalized_answer.upper()) - ord("A")
                    if option_index < len(question.options or []):
                        normalized_answer = question.options[option_index].casefold()
                is_correct = normalized_answer == (question.correct_answer or "").strip().casefold()
                marks_awarded = float(question.marks) if is_correct else -min(
                    float(negative_marking),
                    float(question.marks),
                )
                feedback = "Correct." if is_correct else "Incorrect."
                missing_points = []
                answer_structure_feedback = ""
                evaluation_status = "graded"
            else:
                written = written_evaluations.get(question.id)
                is_correct = bool(written and written["is_correct"])
                marks_awarded = float(written["marks_awarded"]) if written else 0.0
                feedback = written["feedback"] if written else (
                    "AI written-answer evaluation is unavailable for this submission."
                )
                missing_points = written["missing_points"] if written else []
                answer_structure_feedback = written["answer_structure_feedback"] if written else ""
                evaluation_status = "ai_estimate" if written else "unavailable"

            if is_correct:
                correct_count += 1
            else:
                incorrect_count += 1
            score += marks_awarded
            evaluations.append({
                "question_id": question.id,
                "question_text": question.question_text,
                "question_type": question.question_type,
                "user_answer": student_answer,
                "correct_answer": question.correct_answer or "",
                "explanation": question.explanation or "",
                "marking_guide": question.marking_guide or "",
                "marks_awarded": marks_awarded,
                "total_marks": float(question.marks),
                "is_correct": is_correct,
                "is_unanswered": False,
                "marked_for_review": marked_for_review,
                "answer_source": question.answer_source,
                "is_ai_estimate": question.answer_source != "paper" or question.question_type != "mcq",
                "feedback": feedback,
                "missing_points": missing_points,
                "answer_structure_feedback": answer_structure_feedback,
                "evaluation_status": evaluation_status,
            })

        score = max(0.0, score)
        answered_count = correct_count + incorrect_count
        accuracy = round(correct_count / answered_count * 100, 1) if answered_count else 0.0
        return {
            "score": round(score, 2),
            "total_marks": round(total_marks, 2),
            "correct_count": correct_count,
            "incorrect_count": incorrect_count,
            "unanswered_count": unanswered_count,
            "reviewed_count": reviewed_count,
            "accuracy": accuracy,
            "evaluation_error": evaluation_error,
            "evaluations": evaluations,
        }


examination_service = ExaminationService()
