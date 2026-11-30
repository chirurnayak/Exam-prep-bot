import asyncio
import sys
from pathlib import Path

# Add current directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

print("1. Testing Database & Models...")
from app.database import SessionLocal, Base, engine
from app.models import Document, DocumentChunk, ChatConversation, ChatMessage, Quiz, QuizQuestion, QuizAttempt, StudentSetting

Base.metadata.create_all(bind=engine)
db = SessionLocal()

setting = db.query(StudentSetting).first()
if not setting:
    setting = StudentSetting(
        student_name="Rahul Verma",
        target_class="Class 10",
        favorite_subject="Science",
        default_response_style="5-mark"
    )
    db.add(setting)
    db.commit()
    db.refresh(setting)
print(f"   Student Profile: {setting.student_name} | {setting.target_class} | {setting.favorite_subject}")

print("2. Testing PDF Service Extraction...")
from app.services.pdf_service import PDFService
pdf_file = Path("sample_materials/Class10_Science_Chapter6_LifeProcesses.pdf")
pages, chunks, preview = PDFService.extract_text_and_chunks(pdf_file)
print(f"   Extracted {pages} pages, {len(chunks)} knowledge chunks.")

print("3. Storing Document & Knowledge Chunks in Database...")
existing_doc = db.query(Document).filter(Document.filename == pdf_file.name).first()
if not existing_doc:
    doc = Document(
        filename=pdf_file.name,
        file_path=str(pdf_file),
        file_size=pdf_file.stat().st_size,
        page_count=pages,
        chunk_count=len(chunks),
        subject="Science",
        class_grade="Class 10"
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    for c in chunks:
        chunk_obj = DocumentChunk(
            document_id=doc.id,
            chunk_index=c["chunk_index"],
            page_number=c["page_number"],
            content=c["content"]
        )
        db.add(chunk_obj)
    db.commit()
    doc_id = doc.id
else:
    doc_id = existing_doc.id
print(f"   Document registered with ID={doc_id}.")

print("4. Testing RAG Retrieval...")
from app.services.rag_service import rag_service
results = rag_service.query_relevant_chunks("photosynthesis chlorophyll equation light energy", document_id=doc_id, top_k=2)
print(f"   RAG found {len(results)} relevant chunks:")
for idx, r in enumerate(results):
    print(f"   [{idx+1}] [Page {r['page']}]: {r['content'][:100]}...")

assert len(results) > 0, "RAG should return relevant chunks from uploaded document"

print("5. Testing Tutor Prompt Formulation & Citations...")
from app.services.gemini_service import gemini_service
prompt = gemini_service.build_chat_prompt(
    question="Explain the events occurring during photosynthesis.",
    class_grade="Class 10",
    subject="Science",
    response_style="5-mark",
    context_chunks=results
)
print("   Prompt built successfully (Length:", len(prompt), "chars)")
assert "CLASS 10" in prompt or "Class 10" in prompt
assert "=== RELEVANT STUDY MATERIAL EXCERPTS" in prompt

print("6. Testing Quiz Generation Logic & Evaluation...")
from app.services.quiz_service import QuizService
quiz_questions = asyncio.run(QuizService.generate_quiz_questions(
    topic="Photosynthesis",
    subject="Science",
    class_grade="Class 10",
    difficulty="Medium",
    question_count=3,
    document_ids=[doc_id],
    source_chunks=[
        {"document": result.get("document", pdf_file.name), "page": result.get("page", 1), "content": result["content"]}
        for result in results
    ],
))
print(f"   Generated {len(quiz_questions)} quiz questions:")
for i, q in enumerate(quiz_questions):
    print(f"   Q{i+1}: {q['question_text'][:70]}...")

# Save quiz to DB
quiz = Quiz(
    title="Science Test: Photosynthesis",
    subject="Science",
    class_grade="Class 10",
    topic="Photosynthesis",
    difficulty="Medium",
    question_count=len(quiz_questions),
    document_id=doc_id
)
db.add(quiz)
db.commit()
db.refresh(quiz)

saved_qs = []
for qd in quiz_questions:
    db_q = QuizQuestion(
        quiz_id=quiz.id,
        question_text=qd["question_text"],
        question_type=qd.get("question_type", "mcq"),
        options=qd.get("options", []),
        correct_answer=qd["correct_answer"],
        explanation=qd["explanation"],
        marks=1
    )
    db.add(db_q)
    saved_qs.append(db_q)
db.commit()

# Evaluate quiz submission
user_answers = {saved_qs[0].id: saved_qs[0].correct_answer, saved_qs[1].id: "Wrong answer"}
eval_res = QuizService.evaluate_quiz_submission(saved_qs, user_answers)
print(f"   Evaluation: Score = {eval_res['score']}/{eval_res['total_marks']} ({eval_res['percentage']}%)")
print(f"   Q1 correct: {eval_res['evaluations'][0]['is_correct']} | Explanation: {eval_res['evaluations'][0]['explanation'][:60]}...")
print(f"   Q2 correct: {eval_res['evaluations'][1]['is_correct']} | Explanation: {eval_res['evaluations'][1]['explanation'][:60]}...")

# Record attempt
attempt = QuizAttempt(
    quiz_id=quiz.id,
    score=eval_res["score"],
    total_marks=eval_res["total_marks"],
    percentage=eval_res["percentage"],
    user_answers=user_answers,
    evaluations=eval_res["evaluations"]
)
db.add(attempt)
db.commit()
print(f"   Attempt recorded with ID={attempt.id}.")

print("7. Testing Dashboard Stats Summary...")
total_docs = db.query(Document).count()
total_questions = db.query(ChatMessage).filter(ChatMessage.sender == "user").count()
total_quizzes = db.query(QuizAttempt).count()
print(f"   Total Documents in DB: {total_docs}")
print(f"   Total Questions in DB: {total_questions}")
print(f"   Total Quizzes in DB: {total_quizzes}")

db.close()

print("\n=======================================================")
print("🎉 ALL CORE WORKFLOWS TESTED & VALIDATED SUCCESSFULLY! 🎉")
print("=======================================================")
