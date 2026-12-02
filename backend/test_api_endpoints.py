import asyncio
import sys
from pathlib import Path
import httpx

# Ensure app is importable
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.main import app

async def test_full_pipeline():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", timeout=30.0) as client:
        r = await client.post(
            "/api/auth/signup",
            json={
                "full_name": "Pipeline Student",
                "email": "pipeline@example.com",
                "password": "Strong-Testing-123",
            },
        )
        assert r.status_code == 201, f"Sign-up failed: {r.text}"
        r = await client.post(
            "/api/auth/signin",
            json={"email": "pipeline@example.com", "password": "Strong-Testing-123"},
        )
        assert r.status_code == 200, f"Sign-in failed: {r.text}"

        print("=== 1. Testing Root & Health ===")
        r = await client.get("/api/health")
        assert r.status_code == 200, f"Health check failed: {r.text}"
        print(f"✓ Health check OK: {r.json()}")

        print("\n=== 2. Testing Dashboard Stats ===")
        r = await client.get("/api/dashboard/stats")
        assert r.status_code == 200, f"Stats failed: {r.text}"
        data = r.json()
        print(f"✓ Dashboard stats OK (Total docs: {data['total_documents']}, Total questions: {data['total_questions_asked']})")

        print("\n=== 3. Testing PDF Upload & PyMuPDF RAG Indexing ===")
        pdf_path = Path("sample_materials/Class10_Science_Chapter6_LifeProcesses.pdf")
        assert pdf_path.exists(), "Sample PDF not found"

        with open(pdf_path, "rb") as f:
            r = await client.post(
                "/api/documents/upload",
                files={"file": ("Class10_Science_Chapter6_LifeProcesses.pdf", f.read(), "application/pdf")},
                data={"subject": "Science", "class_grade": "Class 10"}
            )
        assert r.status_code == 200, f"Upload failed: {r.text}"
        doc_info = r.json()
        doc_id = doc_info["id"]
        print(f"✓ Document uploaded successfully: ID={doc_id}, Pages={doc_info['page_count']}, Chunks={doc_info['chunk_count']}")

        print("\n=== 4. Testing Document Details & Chunk Preview ===")
        r = await client.get(f"/api/documents/{doc_id}")
        assert r.status_code == 200
        doc_details = r.json()
        assert len(doc_details["chunks_preview"]) > 0
        print(f"✓ Document details retrieved OK: {len(doc_details['chunks_preview'])} preview chunks available")

        print("\n=== 5. Testing Chat & Grounded RAG Generation (5-mark answer) ===")
        r = await client.post(
            "/api/chat/send",
            json={
                "message": "Explain the chemical equation and steps of photosynthesis.",
                "document_id": doc_id,
                "subject": "Science",
                "class_grade": "Class 10",
                "response_style": "5-mark"
            }
        )
        assert r.status_code == 200, f"Chat send failed: {r.text}"
        chat_resp = r.json()
        print("✓ Chat response received successfully!")
        print(f"  Conversation ID: {chat_resp['conversation_id']}")
        print(f"  Sources Cited: {len(chat_resp.get('sources', []))}")
        if chat_resp.get("sources"):
            print(f"  First Citation: Document='{chat_resp['sources'][0]['document']}', Page={chat_resp['sources'][0]['page']}")
        preview_lines = chat_resp["content"][:150].replace("\n", " ")
        print(f"  Preview: \"{preview_lines}...\"")

        conversation_id = chat_resp["conversation_id"]
        r = await client.get(f"/api/chat/conversations/{conversation_id}")
        assert r.status_code == 200
        assert len(r.json()["messages"]) == 2, "The first exchange should appear in chat history."
        r = await client.post(
            "/api/chat/send",
            json={
                "message": "Give me one brief takeaway from the explanation.",
                "conversation_id": conversation_id,
                "document_id": doc_id,
                "response_style": "simple"
            }
        )
        assert r.status_code == 200, f"Follow-up chat failed: {r.text}"
        r = await client.get(f"/api/chat/conversations/{conversation_id}")
        assert r.status_code == 200
        history_messages = r.json()["messages"]
        assert [message["sender"] for message in history_messages] == ["user", "assistant", "user", "assistant"]
        print("✓ Follow-up context and persisted conversation history verified.")

        r = await client.post(
            "/api/chat/stream",
            json={
                "message": "Summarize this material in one sentence.",
                "conversation_id": conversation_id,
                "document_id": doc_id,
                "response_style": "fast"
            }
        )
        assert r.status_code == 200, f"Streaming chat failed: {r.text}"
        assert '"event": "token"' in r.text and '"event": "done"' in r.text, "The Gemini stream did not complete."
        print("✓ Gemini SSE streaming response completed.")

        print("\n=== 6. Testing Quiz Generation (Grounded in Document) ===")
        r = await client.post(
            "/api/quizzes/generate",
            json={
                "title": "Life Processes Test",
                "subject": "Science",
                "class_grade": "Class 10",
                "topic": "Photosynthesis and Respiration",
                "difficulty": "Medium",
                "question_count": 3,
                "document_id": doc_id
            }
        )
        assert r.status_code == 200, f"Quiz generation failed: {r.text}"
        quiz_data = r.json()
        quiz_id = quiz_data["id"]
        print(f"✓ Quiz generated: ID={quiz_id}, Title='{quiz_data['title']}', Questions={len(quiz_data['questions'])}")

        print("\n=== 7. Testing Quiz Submission & Instant Evaluation ===")
        answers = []
        for q in quiz_data["questions"]:
            answers.append({
                "question_id": q["id"],
                "answer": q["options"][0] if q.get("options") else "True"
            })

        r = await client.post(
            f"/api/quizzes/{quiz_id}/submit",
            json={"answers": answers}
        )
        assert r.status_code == 200, f"Quiz submission failed: {r.text}"
        result = r.json()
        print(f"✓ Quiz scored: Score={result['score']}/{result['total_marks']} ({result['percentage']}%)")
        print(f"✓ Evaluations count: {len(result['evaluations'])}")
        print(f"  Question 1 Explanation: {result['evaluations'][0]['explanation'][:80]}...")

        print("\n=== 8. Testing Quiz History ===")
        r = await client.get("/api/quizzes/history/all")
        assert r.status_code == 200
        history = r.json()
        assert len(history) > 0
        print(f"✓ Quiz history retrieved: {len(history)} attempts recorded")

        print("\n=== 9. Testing Settings API & Gemini Status ===")
        r = await client.get("/api/settings/")
        assert r.status_code == 200
        settings_data = r.json()
        print(f"✓ Settings verified: Student='{settings_data['student_name']}', Class='{settings_data['target_class']}'")
        assert settings_data["ai_provider"] == "Google Gemini"
        assert settings_data["gemini_model"]
        r = await client.post("/api/settings/test-gemini")
        assert r.status_code == 200, f"Gemini status failed: {r.text}"
        print(f"  Gemini connected={r.json()['connected']}: {r.json()['message']}")

        print("\n=======================================================")
        print("🎉 ALL END-TO-END PIPELINE TESTS PASSED SUCCESSFULLY! 🎉")
        print("=======================================================")

if __name__ == "__main__":
    asyncio.run(test_full_pipeline())
