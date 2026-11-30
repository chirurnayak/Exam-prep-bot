import json
import logging
from typing import List, Dict, Any, Optional
import httpx
from app.services.ollama_service import ollama_service

logger = logging.getLogger(__name__)

class QuizService:
    @staticmethod
    async def generate_quiz_questions(
        topic: str = "",
        subject: str = "Study Material",
        class_grade: str = "Any Level",
        difficulty: str = "Medium",
        question_count: int = 5,
        document_id: Optional[int] = None,
        document_ids: Optional[List[int]] = None,
        source_chunks: Optional[List[Dict[str, Any]]] = None,
        question_type: str = "mcq",
        education_level: str = "School",
        university: str = "",
        scheme: str = "",
        branch: str = "General",
        academic_year: str = "",
        semester: str = "",
        ollama_url: Optional[str] = None,
        model_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Create a strictly document-grounded multiple-choice quiz with Ollama."""
        selected_ids = list(dict.fromkeys((document_ids or []) + ([document_id] if document_id else [])))
        if not selected_ids:
            raise ValueError("Upload at least one PDF study material before generating a quiz.")
        if difficulty not in {"Medium", "Hard"}:
            raise ValueError("Difficulty must be Medium or Hard.")
        if not source_chunks:
            raise ValueError("The selected PDFs contain no extractable text. Upload text-based PDFs and try again.")

        context_text = "\n\n=== EXTRACTS FROM THE SELECTED PDF MATERIALS ===\n"
        for index, chunk in enumerate(source_chunks, start=1):
            context_text += (
                f"\n--- Source {index}: {chunk.get('document', 'Study material')}, "
                f"page {chunk.get('page', 1)} ---\n{chunk.get('content', '').strip()}\n"
            )

        topic_instruction = (
            f'Generate questions only about these requested topics: "{topic}".'
            if topic.strip()
            else "Generate questions across the assessable concepts in all provided material."
        )
        difficulty_instruction = (
            "Medium: assess conceptual understanding, comprehension, and application."
            if difficulty == "Medium"
            else "Hard: assess deeper understanding, analysis, problem-solving, and application."
        )
        system_prompt = f"""You create rigorous academic multiple-choice questions using only the supplied PDF extracts.
Generate exactly {question_count} distinct questions. {topic_instruction}
Selected difficulty: {difficulty}. {difficulty_instruction}

Source-use rules:
- The extracts are the only authority. Do not use outside knowledge or invent facts.
- If any requested topic is not covered by the extracts, return topic_not_found=true and an empty questions array.
- If there is not enough distinct evidence for the requested number, return fewer supported questions. Never pad with unrelated or repeated questions.
- Every question must have exactly four distinct options (A-D), exactly one correct answer selected verbatim from those options, and an explanation supported by the extracts.
- Avoid duplicate questions and duplicate options.
{context_text}

Return only valid JSON in this shape:
{{"topic_not_found": false, "questions": [
  {{"question_text":"...", "options":["...","...","...","..."], "correct_answer":"...", "explanation":"...", "marks":1}}
]}}"""

        health = await ollama_service.check_health(ollama_url)
        if not health.get("connected"):
            raise ValueError("Ollama is unavailable. Start the configured local Ollama engine and try again.")

        target_url = (ollama_url or ollama_service.base_url).rstrip("/")
        target_model = model_name or (health["models"][0] if health.get("models") else ollama_service.default_model)
        try:
            async with httpx.AsyncClient(timeout=180.0) as client:
                response = await client.post(
                    f"{target_url}/api/generate",
                    json={
                        "model": target_model,
                        "prompt": system_prompt,
                        "stream": False,
                        "format": "json",
                        "keep_alive": "10m",
                        "options": {"temperature": 0.3, "num_predict": max(1024, question_count * 220)},
                    },
                )
                response.raise_for_status()
                response_payload = response.json()
                if not isinstance(response_payload, dict):
                    raise ValueError("Invalid response shape")
                parsed = json.loads(response_payload.get("response", ""))
        except (httpx.HTTPError, json.JSONDecodeError, KeyError, ValueError) as exc:
            logger.warning("Ollama quiz generation failed: %s", exc)
            raise ValueError("Ollama could not generate a valid quiz from these materials. Please try again.") from exc

        if not isinstance(parsed, dict):
            raise ValueError("Ollama returned an invalid quiz response. Please try again.")
        if parsed.get("topic_not_found"):
            raise ValueError("The requested topic was not found in the selected PDFs. No unrelated questions were generated.")
        questions = parsed.get("questions")
        if not isinstance(questions, list):
            raise ValueError("Ollama returned an invalid quiz response. Please try again.")
        if len(questions) < question_count:
            raise ValueError(
                f"The selected PDFs support only {len(questions)} distinct questions, not {question_count}. "
                "Please generate fewer questions or upload more relevant material."
            )

        validated = []
        seen_questions = set()
        for question in questions[:question_count]:
            if not isinstance(question, dict):
                raise ValueError("Ollama returned incomplete questions. Please try again.")
            question_text = str(question.get("question_text", "")).strip()
            options = question.get("options")
            explanation = str(question.get("explanation", "")).strip()
            if not question_text or not isinstance(options, list) or len(options) != 4 or not explanation:
                raise ValueError("Ollama returned incomplete questions. Please try again.")
            options = [str(option).strip() for option in options]
            normalized_options = [option.casefold() for option in options]
            if any(not option for option in options) or len(set(normalized_options)) != 4:
                raise ValueError("Ollama returned duplicate or empty answer options. Please try again.")
            answer = str(question.get("correct_answer", "")).strip()
            if answer.upper() in {"A", "B", "C", "D"}:
                answer = options[ord(answer.upper()) - ord("A")]
            if answer.casefold() not in set(normalized_options):
                raise ValueError("Ollama returned a correct answer that does not match the options. Please try again.")
            normalized_question = " ".join(question_text.casefold().split())
            if normalized_question in seen_questions:
                raise ValueError("Ollama returned duplicate questions. Please try again.")
            seen_questions.add(normalized_question)
            validated.append({
                "question_text": question_text,
                "question_type": "mcq",
                "options": options,
                "correct_answer": answer,
                "explanation": explanation,
                "marks": 1,
            })
        return validated

    @staticmethod
    def evaluate_quiz_submission(
        questions: List[Any],
        user_answers: Dict[int, str]
    ) -> Dict[str, Any]:
        """
        Evaluates student responses, calculates score, generates detailed explanations.
        """
        total_marks = 0
        score = 0.0
        evaluations = []

        for q in questions:
            q_id = q.id
            q_text = q.question_text
            correct_ans = q.correct_answer.strip()
            marks = q.marks or 1
            total_marks += marks

            user_ans = user_answers.get(q_id, "").strip()

            # Normalization for evaluation
            is_correct = False
            if user_ans:
                if user_ans.lower() == correct_ans.lower():
                    is_correct = True
                elif user_ans.startswith(correct_ans[:10]) or correct_ans.startswith(user_ans[:10]):
                    is_correct = True

            marks_awarded = float(marks) if is_correct else 0.0
            score += marks_awarded

            evaluations.append({
                "question_id": q_id,
                "question_text": q_text,
                "user_answer": user_ans if user_ans else "(Unanswered)",
                "correct_answer": correct_ans,
                "is_correct": is_correct,
                "explanation": q.explanation,
                "marks_awarded": marks_awarded,
                "total_marks": float(marks)
            })

        percentage = round((score / total_marks * 100), 1) if total_marks > 0 else 0.0

        return {
            "score": score,
            "total_marks": total_marks,
            "percentage": percentage,
            "evaluations": evaluations
        }
