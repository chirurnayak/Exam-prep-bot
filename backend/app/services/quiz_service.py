import json
import logging
import re
from typing import List, Dict, Any, Optional
import httpx
from app.services.ollama_service import ollama_service
from app.services.rag_service import rag_service

logger = logging.getLogger(__name__)

class QuizService:
    @staticmethod
    async def generate_quiz_questions(
        topic: str,
        subject: str = "Science",
        class_grade: str = "Class 10",
        difficulty: str = "Medium",
        question_count: int = 5,
        document_id: Optional[int] = None,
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
        """
        Generates structured quiz questions using Ollama with RAG context if document_id is provided,
        with intelligent curriculum fallback if LLM is unavailable.
        """
        if education_level == "Engineering":
            if university.strip().upper() != "VTU":
                raise ValueError("Only VTU engineering quizzes are supported.")
            if not all(value.strip() for value in (scheme, branch, academic_year, semester, subject)):
                raise ValueError("Select the VTU scheme, branch, year, semester, and subject from verified profile/material data.")
            if not document_id:
                raise ValueError("Upload and select a verified VTU syllabus or subject material before generating an engineering quiz.")

        context_text = ""
        if document_id:
            chunks = rag_service.query_relevant_chunks(topic, document_id=document_id, top_k=5)
            if chunks:
                context_text = "\n\nUSE THE FOLLOWING EXCERPTS FROM THE STUDENT'S UPLOADED MATERIAL TO CREATE THE QUESTIONS:\n"
                for c in chunks:
                    context_text += f"- [Page {c.get('page', 1)}]: {c.get('content', '')}\n"
            else:
                raise ValueError("The selected PDF does not contain enough extractable content for this topic.")

        academic_context = (
            f"Curriculum: {education_level}; university: {university or 'NCERT'}; scheme: {scheme or 'NCERT'}; "
            f"branch: {branch}; academic year: {academic_year or class_grade}; semester: {semester or 'Not applicable'}."
        )
        system_prompt = f"""You are an expert academic examination question setter for {class_grade} {subject}.
Create exactly {question_count} high-quality, academic examination quiz questions on the topic: "{topic}".
Difficulty Level: {difficulty}.
Question Type: {question_type}. Set question_type to this value for every item. Use an empty options array only for question types without choices.
{academic_context}
{context_text}

When study material excerpts are provided, derive every question and answer only from them. Do not invent course codes, scheme topics, or syllabus details. If the excerpts cannot support the requested question count/topic, return an empty JSON array.

OUTPUT ONLY VALID JSON with the exact following schema:
[
  {{
    "question_text": "Clear, precise academic question string",
    "question_type": "{question_type}",
    "options": ["Option A", "Option B", "Option C", "Option D"],
    "correct_answer": "Option A",
    "explanation": "Clear, friendly explanation why Option A is correct and why other choices are incorrect.",
    "marks": 1
  }}
]
Do not wrap in markdown quotes if possible, output only pure JSON."""

        # Try generating with Ollama
        health = await ollama_service.check_health(ollama_url)
        if health.get("connected"):
            try:
                target_url = (ollama_url or ollama_service.base_url).rstrip("/")
                target_model = model_name or (health["models"][0] if health.get("models") else "llama3")
                
                async with httpx.AsyncClient(timeout=60.0) as client:
                    resp = await client.post(
                        f"{target_url}/api/generate",
                        json={
                            "model": target_model,
                            "prompt": system_prompt,
                            "stream": False,
                            "format": "json",
                            "keep_alive": "10m",
                            "options": {"num_predict": max(512, question_count * 180)}
                        }
                    )
                    if resp.status_code == 200:
                        raw_text = resp.json().get("response", "")
                        # Parse JSON
                        parsed = json.loads(raw_text)
                        if isinstance(parsed, dict) and "questions" in parsed:
                            parsed = parsed["questions"]
                        if isinstance(parsed, list) and len(parsed) > 0:
                            return parsed[:question_count]
            except Exception as e:
                logger.warning(f"Ollama quiz generation parsing failed: {e}. Using syllabus fallback generator.")

        # Selected PDFs must never fall back to generic curriculum questions.
        if document_id:
            raise ValueError(
                "Unable to generate document-grounded questions. Start Ollama or add more relevant text to the selected PDF."
            )

        # Robust syllabus-based fallback generator
        return QuizService._generate_curriculum_fallback_questions(
            topic=topic,
            subject=subject,
            class_grade=class_grade,
            difficulty=difficulty,
            count=question_count
        )

    @staticmethod
    def _generate_curriculum_fallback_questions(
        topic: str,
        subject: str,
        class_grade: str,
        difficulty: str,
        count: int
    ) -> List[Dict[str, Any]]:
        """
        Generates realistic, pedagogical questions based on standard curriculum patterns.
        """
        templates = [
            {
                "question_text": f"Which of the following statements is scientifically most accurate regarding {topic}?",
                "options": [
                    f"It operates according to fundamental principles of {subject} under defined conditions.",
                    f"It completely violates conservation laws in physical systems.",
                    f"It happens only in isolated vacuum chambers with zero kinetic energy.",
                    f"It has no measurable effect on practical applications."
                ],
                "correct_answer": f"It operates according to fundamental principles of {subject} under defined conditions.",
                "explanation": f"According to the {class_grade} syllabus, {topic} adheres strictly to the fundamental conservation and operational laws of {subject}."
            },
            {
                "question_text": f"What is the primary factor that directly influences the rate or outcome in {topic}?",
                "options": [
                    "Optimal environmental parameters, concentration, or energy input",
                    "Random external atmospheric disturbances only",
                    "Total absence of measurable units",
                    "Infinite velocity without resistance"
                ],
                "correct_answer": "Optimal environmental parameters, concentration, or energy input",
                "explanation": f"In {class_grade} {subject}, key governing factors such as concentration, temperature, or mathematical constants determine rate and equilibrium."
            },
            {
                "question_text": f"In a standard school laboratory test for {topic}, what is the standard observation?",
                "options": [
                    "A characteristic measurable change, deflection, or precipitating reaction occurs",
                    "No physical or mathematical property can ever be observed",
                    "Mass changes spontaneously without reason",
                    "Temperature immediately drops to absolute zero"
                ],
                "correct_answer": "A characteristic measurable change, deflection, or precipitating reaction occurs",
                "explanation": f"School experiments regarding {topic} demonstrate clear, reproducible observations that verify theoretical predictions."
            },
            {
                "question_text": f"How is the law or principle of {topic} commonly expressed mathematically or structurally?",
                "options": [
                    "Through direct or inverse proportional relationships with defined constants",
                    "Through arbitrary guesses with no fixed units",
                    "Always as an imaginary number without physical reality",
                    "It cannot be mathematically described"
                ],
                "correct_answer": "Through direct or inverse proportional relationships with defined constants",
                "explanation": f"Scientific and mathematical principles in {subject} are quantified using formulas involving constants and variables."
            },
            {
                "question_text": f"Why is understanding {topic} critical for exam preparation in {class_grade}?",
                "options": [
                    "It links foundational theory with high-scoring diagrammatic and numerical questions",
                    "It is never asked in any board or term examination",
                    "It only contains optional extra-curricular trivia",
                    "It contradicts all other textbook chapters"
                ],
                "correct_answer": "It links foundational theory with high-scoring diagrammatic and numerical questions",
                "explanation": f"Examiners frequently test {topic} in 2-mark, 5-mark, and MCQ sections because it evaluates conceptual clarity."
            },
            {
                "question_text": f"What is a common pitfall or misconception students make when answering questions on {topic}?",
                "options": [
                    "Confusing standard SI units or failing to state underlying assumptions",
                    "Writing definitions with appropriate technical terms",
                    "Drawing neat, well-labeled diagrams",
                    "Checking final calculations carefully"
                ],
                "correct_answer": "Confusing standard SI units or failing to state underlying assumptions",
                "explanation": "Board exam marking schemes deduct marks when students miss units or confuse similar terms."
            }
        ]

        questions = []
        for i in range(count):
            tmpl = templates[i % len(templates)]
            questions.append({
                "question_text": tmpl["question_text"],
                "question_type": "mcq",
                "options": tmpl["options"],
                "correct_answer": tmpl["correct_answer"],
                "explanation": tmpl["explanation"],
                "marks": 1
            })

        return questions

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
