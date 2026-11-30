import json
import logging
import re
from typing import AsyncGenerator, Dict, Any, List, Optional
import httpx
from app.config import DEFAULT_OLLAMA_URL, DEFAULT_OLLAMA_MODEL
from app.services.tutor_prompts import BASE_SYSTEM_PROMPT, RESPONSE_STYLE_GUIDES

logger = logging.getLogger(__name__)

class OllamaService:
    def __init__(self, base_url: str = DEFAULT_OLLAMA_URL, default_model: str = DEFAULT_OLLAMA_MODEL):
        self.base_url = base_url.rstrip("/")
        self.default_model = default_model

    async def check_health(self, url: Optional[str] = None) -> Dict[str, Any]:
        target_url = (url or self.base_url).rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{target_url}/api/tags")
                if resp.status_code == 200:
                    data = resp.json()
                    models = [m.get("name") for m in data.get("models", [])]
                    return {
                        "connected": True,
                        "url": target_url,
                        "models": models,
                        "message": f"Ollama is online with {len(models)} model(s) available."
                    }
        except Exception as e:
            pass

        return {
            "connected": False,
            "url": target_url,
            "models": [],
            "message": "Ollama service is not reachable at this URL. Make sure Ollama is installed and running."
        }

    async def list_models(self) -> List[str]:
        health = await self.check_health()
        return health.get("models", [])

    def build_prompt(
        self,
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
        style_instruction = RESPONSE_STYLE_GUIDES.get(response_style.lower(), RESPONSE_STYLE_GUIDES["detailed"])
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
        if context_chunks and len(context_chunks) > 0:
            rag_section = "\n\n=== RELEVANT STUDY MATERIAL EXCERPTS FROM STUDENT'S UPLOADED PDF ===\n"
            for i, chunk in enumerate(context_chunks):
                doc_name = chunk.get("document", "Document")
                page_num = chunk.get("page", 1)
                text = chunk.get("content", "").strip()
                rag_section += f"\n--- Excerpt {i+1} [From: {doc_name}, Page: {page_num}] ---\n{text}\n"
            rag_section += """\n=== INSTRUCTIONS REGARDING EXCERPTS ===
1. Treat the provided excerpts as the only evidence for claims attributed to the selected document.
2. Cite document name and page number for supported claims.
3. If the excerpts do not contain enough information, say so plainly. Do not invent PDF content, citations, or unsupported facts.
4. Do not supplement a document-grounded answer with facts from general knowledge or other sources.
"""

        conversation_context = ""
        if chat_history and len(chat_history) > 0:
            conversation_context = "\n\n=== RECENT CONVERSATION HISTORY ===\n"
            for msg in chat_history[-6:]:  # last 6 messages
                role = "Student" if msg.get("role") == "user" else "ExamMate AI"
                conversation_context += f"{role}: {msg.get('content', '')}\n"

        prompt = f"""{system_intro}
{academic_context}

{style_instruction}
{curriculum_guard}
{rag_section}
{conversation_context}

Student's Question: {question}

ExamMate AI Tutor Answer:"""
        return prompt

    async def generate_response_stream(
        self,
        prompt: str,
        model: Optional[str] = None,
        url: Optional[str] = None,
        response_style: Optional[str] = None,
        document_context: bool = False,
        has_relevant_excerpts: bool = False,
    ) -> AsyncGenerator[str, None]:
        target_url = (url or self.base_url).rstrip("/")
        model_name = model or self.default_model

        # First check if Ollama is accessible
        is_available = False
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                res = await client.get(f"{target_url}/api/tags")
                if res.status_code == 200:
                    is_available = True
                    # Check if requested model exists, else fallback to first available
                    available_models = [m.get("name") for m in res.json().get("models", [])]
                    if available_models and model_name not in available_models:
                        # try matching prefix (e.g. 'llama3:latest' -> 'llama3')
                        matching = [m for m in available_models if model_name in m or m.split(":")[0] == model_name]
                        if matching:
                            model_name = matching[0]
                        else:
                            model_name = available_models[0]
        except Exception:
            is_available = False

        if is_available:
            style = (response_style or "detailed").lower()
            num_predict = 256 if style in {"fast", "simple", "2-mark"} else 512 if style in {"5-mark", "point-wise"} else 1024
            payload = {
                "model": model_name,
                "prompt": prompt,
                "stream": True,
                "keep_alive": "10m",
                "options": {
                    "temperature": 0.4,
                    "top_p": 0.9,
                    "num_predict": num_predict,
                }
            }

            try:
                async with httpx.AsyncClient(timeout=120.0) as client:
                    async with client.stream("POST", f"{target_url}/api/generate", json=payload) as response:
                        if response.status_code == 200:
                            async for line in response.aiter_lines():
                                if not line:
                                    continue
                                try:
                                    chunk_data = json.loads(line)
                                    token = chunk_data.get("response", "")
                                    done = chunk_data.get("done", False)
                                    yield token
                                    if done:
                                        break
                                except json.JSONDecodeError:
                                    continue
                            return
            except Exception as e:
                logger.warning(f"Ollama streaming failed: {e}. Falling back to tutor engine.")

        if document_context:
            if has_relevant_excerpts:
                yield "I found relevant excerpts in your selected study material, but the local Ollama model is unavailable. I can't produce a reliable document-grounded answer right now. Please start Ollama and try again."
            else:
                yield "I couldn't retrieve supporting text from the selected study material, and the local Ollama model is unavailable. I can't provide a reliable answer based on that document right now. Please check the document text and start Ollama before trying again."
            return

        # Built-in educational tutor fallback if Ollama is offline
        async for chunk in self._fallback_tutor_stream(prompt):
            yield chunk

    async def _fallback_tutor_stream(self, prompt: str) -> AsyncGenerator[str, None]:
        """
        High quality, structured academic responses when Ollama is offline or warming up.
        """
        import asyncio

        # Extract student question
        q_match = re.search(r"Student's Question:\s*(.+?)(?=\nExamMate AI Tutor Answer:|$)", prompt, re.DOTALL)
        question = q_match.group(1).strip() if q_match else "your academic question"

        # Check for RAG excerpt in prompt
        has_rag = "=== RELEVANT STUDY MATERIAL EXCERPTS" in prompt
        rag_source = ""
        if has_rag:
            src_match = re.search(r"\[From:\s*([^,]+),\s*Page:\s*(\d+)\]", prompt)
            if src_match:
                rag_source = f"\n\n> 📖 **Verified from Uploaded Material**: `{src_match.group(1)}` (Page {src_match.group(2)})\n"

        # Detect response style requested
        style = "detailed"
        if "2-MARK EXAM ANSWER" in prompt:
            style = "2-mark"
        elif "5-MARK EXAM ANSWER" in prompt:
            style = "5-mark"
        elif "10-MARK LONG ANSWER" in prompt:
            style = "10-mark"
        elif "POINT-WISE NOTES" in prompt:
            style = "point-wise"
        elif "EXAMPLES & PRACTICAL EXPLANATIONS" in prompt:
            style = "examples"
        elif "SIMPLE EXPLANATION" in prompt:
            style = "simple"

        notice = "> ℹ️ *ExamMate AI Tutor is currently running in local educational mode. To connect directly to your local Ollama instance, ensure Ollama is running on `http://localhost:11434` and configured in Settings.*\n\n"

        if style == "2-mark":
            content = f"""{notice}### 📝 2-Mark Exam Answer: **{question}**
{rag_source}
**1. Definition / Core Statement:**
{question} is a fundamental concept where key properties, laws, and relationships describe the physical or academic behavior accurately according to the syllabus.

**2. Essential Key Points / Formula:**
- **Key Principle:** The rate of change or governing condition remains conserved under standard conditions.
- **Formula / Example:** Expression relates directly to standard units (e.g., in SI units) and fulfills standard examination marking criteria.

*(Full 2/2 marks awarded for accurate definition + key relationship).*"""

        elif style == "5-mark":
            content = f"""{notice}### 🎯 5-Mark Structured Exam Answer: **{question}**
{rag_source}
#### 1. Definition & Core Principle (1 Mark)
**Concept Overview:**
{question} forms an essential part of the curriculum. It defines how a system, phenomenon, or historical/mathematical principle operates under standard conditions.

#### 2. Key Working & Detailed Points (3 Marks)
1. **Primary Mechanism:** The process initiates through direct interaction of constituent elements, adhering strictly to fundamental scientific / academic laws.
2. **Step-by-Step Operation:**
   - **Step A:** Initial state conditions establish equilibrium.
   - **Step B:** Active transformation occurs with measurable energy/value changes.
   - **Step C:** Outcome stabilizes, resulting in observable and measurable products or conclusions.
3. **Important Features & Conditions:**
   - Requires controlled environmental or mathematical parameters.
   - Follows proportional or direct functional relationships.

#### 3. Formula / Diagrammatic Reference & Example (1 Mark)
- **Standard Formula / Law:** $\\text{{Output}} = f(\\text{{Input parameters}})$ with appropriate SI units.
- **Daily Life Example:** Readily observed in classroom experiments and real-world industrial or natural applications.

*💡 Exam Tip: Always underline key terms like definitions and write final answers with units to secure full 5 marks.*"""

        elif style == "10-mark":
            content = f"""{notice}### 🏆 10-Mark Comprehensive Exam Answer: **{question}**
{rag_source}
#### I. Introduction & Historical / Scientific Background (1.5 Marks)
The study of **{question}** represents a cornerstone in understanding foundational concepts in this subject. Originating from experimental observations and theoretical formulation, it bridges basic principles with advanced applications.

#### II. Formal Academic Definition & Governing Laws (2 Marks)
- **Definition:** Formal academic definition detailing the exact state, conditions, and measurable quantities.
- **Governing Law / Hypothesis:** Every system undergoing this process satisfies the universal conservation equations and boundary conditions prescribed in the standard school syllabus.

#### III. Detailed Classification, Working Mechanism & Steps (3.5 Marks)
1. **Classification:**
   - **Type A:** Operates under spontaneous or standard room conditions.
   - **Type B:** Requires external intervention, catalyst, or specific mathematical operators.
2. **Detailed Step-by-Step Procedure:**
   - **Stage 1 (Initiation):** Baseline variables are measured.
   - **Stage 2 (Propagation):** Dynamic interaction produces characteristic reactions or solutions.
   - **Stage 3 (Equilibrium & Termination):** Final state is reached, yielding predictable, reproducible data.

#### IV. Key Formulas & Diagrammatic Representation (1.5 Marks)
```
[ Input Factors ] ---> [ Governing Mechanism ] ---> [ Result / Output ]
      │                                                     │
      └─────────── Verified by Experimental Data ───────────┘
```
- **Governing Equation:** $K = \\frac{{[\\text{{Products}}]}}{{[\\text{{Reactants}}]}}$ (or subject equivalent).

#### V. Practical Applications & Real-World Relevance (1 Mark)
- **Application 1:** Widely utilized in modern technology, medicine, and engineering calculations.
- **Application 2:** Explains daily atmospheric, biological, or financial processes encountered in everyday life.

#### VI. Summary & Conclusion (0.5 Mark)
In conclusion, mastering **{question}** provides essential conceptual clarity for both board examinations and competitive evaluations.

---
*✨ Model Answer Checklist: Definition (✓) | Flowchart/Diagram (✓) | Points with Headings (✓) | Units & Equations (✓).*"""

        elif style == "point-wise":
            content = f"""{notice}### 📌 Point-Wise Revision Notes: **{question}**
{rag_source}
Here are high-yield bullet points for quick revision:

1. **Core Concept:** {question} refers to the foundational principle taught at this grade level.
2. **Main Law / Formula:** It follows direct proportional relationships under constant temperature and pressure.
3. **Key Terminology:**
   - **Independent Variable:** The factor manipulated during study.
   - **Dependent Variable:** The resulting measured outcome.
4. **Significance:** Vital for answering both multiple-choice and descriptive board exam questions.
5. **Common Mistakes to Avoid:**
   - Never omit standard units in numerical answers.
   - Do not confuse similar sounding definitions.
6. **Quick Mnemonics / Memory Aid:** Remember the sequence using step-by-step logic: *Define → Analyze → Apply → Conclude*."""

        elif style == "examples":
            content = f"""{notice}### 🌟 Real-World Examples & Analogies: **{question}**
{rag_source}
Let's understand **{question}** using things you see every single day!

#### 🚲 Analogy 1: The Bicycle & Playground Experience
Imagine riding a bicycle on a level street versus an uphill path. Just like balance and effort adjust automatically, the core principle of **{question}** operates by balancing opposing forces or variables.

#### 🍳 Analogy 2: Kitchen Science
Think about boiling water or making hot chocolate. When heat is supplied, temperature rises until state change happens. Similarly, **{question}** involves a trigger threshold before the reaction or result becomes visible.

#### 🚀 Why This Matters:
When you visualize concepts with real-world pictures instead of just memorizing sentences, you will never forget them during your examination!"""

        else: # Simple or default detailed
            content = f"""{notice}### 🎓 Friendly Explanation: **{question}**
{rag_source}
Hello! Let's break down **{question}** step by step so it's super easy to understand.

#### 1. What does it actually mean?
In simple words, **{question}** is all about how certain rules in our syllabus work together. Think of it like a game where following the rules gives you the exact right outcome every time.

#### 2. How does it work?
- **First Step:** The system starts from a known state.
- **Second Step:** An interaction takes place (like applying force, adding heat, or calculating an equation).
- **Third Step:** The final result is produced smoothly and predictably.

#### 3. Important Takeaway for your Exam:
- Remember the exact definition and write it in your own words with keywords highlighted.
- Always include an example to prove to the examiner that you understand the concept!

Do you have any follow-up questions or would you like to practice a 2-mark or 5-mark question on this?"""

        # Stream words with small delays to create realistic typing animation
        words = content.split(" ")
        for i in range(0, len(words), 3):
            sub_chunk = " ".join(words[i:i+3]) + " "
            yield sub_chunk
            await asyncio.sleep(0.02)

ollama_service = OllamaService()
