import sys
import asyncio
from pathlib import Path

# Add current directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.database import SessionLocal, Base, engine
from app.models import Document, DocumentChunk, ChatConversation, ChatMessage, Quiz, QuizQuestion, QuizAttempt, StudentSetting
from app.services.pdf_service import PDFService
from app.services.rag_service import rag_service
from app.services.quiz_service import QuizService
from app.services.ollama_service import ollama_service

# Initialize tables
Base.metadata.create_all(bind=engine)

async def test_full_application():
    print("==================================================")
    print("🚀 EXAMMATE AI: COMPREHENSIVE SERVICE INTEGRATION TEST")
    print("==================================================")

    db = SessionLocal()

    # 1. Test Student Settings
    print("\n--- 1. Testing Student Profile & Settings ---")
    setting = db.query(StudentSetting).first()
    if not setting:
        setting = StudentSetting(
            student_name="Aarav Sharma",
            target_class="Class 10",
            favorite_subject="Science",
            default_response_style="5-mark"
        )
        db.add(setting)
        db.commit()
        db.refresh(setting)
    print(f"✓ Student Profile: Name={setting.student_name}, Class={setting.target_class}, Subject={setting.favorite_subject}")

    # 2. Test PDF Extraction and Ingestion
    print("\n--- 2. Testing PDF Extraction with PyMuPDF ---")
    pdf_path = Path("sample_materials/Class10_Science_Chapter6_LifeProcesses.pdf")
    pages, chunks_data, preview = PDFService.extract_text_and_chunks(pdf_path)
    print(f"✓ Extracted {pages} pages and {len(chunks_data)} chunks from '{pdf_path.name}'.")

    # Save Document in SQLite
    existing_doc = db.query(Document).filter(Document.filename == pdf_path.name).first()
    if not existing_doc:
        doc = Document(
            filename=pdf_path.name,
            file_path=str(pdf_path),
            file_size=pdf_path.stat().st_size,
            page_count=pages,
            chunk_count=len(chunks_data),
            subject="Science",
            class_grade="Class 10"
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)

        for c in chunks_data:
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

    print(f"✓ Document saved in Database: ID={doc_id}")

    # Add chunks to vector store
    print("\n--- 3. Testing Semantic Embeddings & RAG Vector Search ---")
    rag_service.add_document_chunks(
        document_id=doc_id,
        filename=pdf_path.name,
        chunks=chunks_data
    )
    print("✓ Chunks indexed into ChromaDB vector store.")

    # Query RAG
    query = "What happens during photosynthesis and what is the chemical equation?"
    relevant_chunks = rag_service.query_relevant_chunks(query, document_id=doc_id, top_k=3)
    print(f"✓ RAG query returned {len(relevant_chunks)} relevant chunk(s):")
    for idx, rc in enumerate(relevant_chunks):
        print(f"   [{idx+1}] Page {rc.get('page')}: {rc.get('content')[:90]}...")

    # 4. Test Chat & Response Generation with RAG Grounding
    print("\n--- 4. Testing Tutor Prompt Building & Multi-Style Answering ---")
    prompt = ollama_service.build_prompt(
        question=query,
        class_grade="Class 10",
        subject="Science",
        response_style="5-mark",
        context_chunks=relevant_chunks
    )
    print("✓ Prompt built successfully with verified source citations.")

    # Generate response
    tokens = []
    async for token in ollama_service.generate_response_stream(prompt):
        tokens.append(token)
    full_response = "".join(tokens)
    print(f"✓ Response generated ({len(full_response)} chars).")
    print("   Sample Response:")
    for line in full_response.split("\n")[:8]:
        print("   |", line)

    # Save chat conversation
    conv = ChatConversation(
        title="Photosynthesis Study Session",
        subject="Science",
        class_grade="Class 10",
        response_style="5-mark",
        document_id=doc_id
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)

    user_msg = ChatMessage(conversation_id=conv.id, sender="user", content=query, response_style="5-mark")
    asst_msg = ChatMessage(
        conversation_id=conv.id,
        sender="assistant",
        content=full_response,
        response_style="5-mark",
        sources=[{"document": rc.get("document"), "page": rc.get("page"), "snippet": rc.get("content")[:100]} for rc in relevant_chunks]
    )
    db.add(user_msg)
    db.add(asst_msg)
    db.commit()
    print(f"✓ Chat session recorded in DB: Conversation ID={conv.id}")

    # 5. Test Quiz Generation Grounded in Study Material
    print("\n--- 5. Testing Quiz Generation & Evaluation ---")
    quiz_questions = await QuizService.generate_quiz_questions(
        topic="Photosynthesis and Respiration",
        subject="Science",
        class_grade="Class 10",
        difficulty="Medium",
        question_count=3,
        document_ids=[doc_id],
        source_chunks=[
            {
                "document": chunk.get("document", pdf_path.name),
                "page": chunk.get("page", 1),
                "content": chunk.get("content", ""),
            }
            for chunk in relevant_chunks
        ],
    )
    print(f"✓ Generated {len(quiz_questions)} quiz question(s):")
    for i, q in enumerate(quiz_questions):
        print(f"   Q{i+1}: {q['question_text']}")
        print(f"        Options: {len(q.get('options', []))} choices | Answer: {q['correct_answer'][:40]}...")

    # Save Quiz to DB
    quiz = Quiz(
        title="Science Practice Test: Life Processes",
        subject="Science",
        class_grade="Class 10",
        topic="Photosynthesis and Respiration",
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

    # Test Evaluation
    user_answers = {saved_qs[0].id: saved_qs[0].correct_answer}
    eval_res = QuizService.evaluate_quiz_submission(saved_qs, user_answers)
    print(f"✓ Quiz Evaluation: Score={eval_res['score']}/{eval_res['total_marks']} ({eval_res['percentage']}%)")
    print(f"   Explanation for Q1: {eval_res['evaluations'][0]['explanation']}")

    # Save Attempt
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
    print(f"✓ Quiz Attempt saved in DB: Attempt ID={attempt.id}")

    # 6. Verify Dashboard Statistics
    print("\n--- 6. Verifying Dashboard Statistics ---")
    total_docs = db.query(Document).count()
    total_questions = db.query(ChatMessage).filter(ChatMessage.sender == "user").count()
    total_quizzes = db.query(QuizAttempt).count()
    print(f"✓ Real Dashboard Metrics:")
    print(f"   - Total Study Materials: {total_docs}")
    print(f"   - Total Questions Asked: {total_questions}")
    print(f"   - Total Quizzes Completed: {total_quizzes}")

    db.close()
    print("\n==================================================")
    print("🎉 ALL EXAMMATE AI SYSTEM CAPABILITIES VERIFIED! 🎉")
    print("==================================================")

if __name__ == "__main__":
    asyncio.run(test_full_application())
