# 🎓 ExamMate AI – AI-Powered School Exam Preparation Assistant

**ExamMate AI** is a full-stack, responsive educational assistant and exam preparation platform designed specifically for school students. It runs **100% locally and privately** using open-source models through **Ollama**, ensuring complete data privacy with **zero paid APIs or external data transfers**.

---

## 🌟 Key Features

### 1. 🤖 Friendly AI Academic Tutor
- **Curriculum-Aligned Learning**: Explains concepts for school classes (**Class 6 through Class 12**) across core subjects (**Science, Mathematics, Social Science, English, Physics, Chemistry, Biology**).
- **Exam-Oriented Response Styles**:
  1. **Simple Explanation**: Friendly analogies and intuitive language.
  2. **Detailed Explanation**: Comprehensive syllabus breakdown.
  3. **2-Mark Answer**: Crisp, high-scoring definition + 2 key points.
  4. **5-Mark Answer**: Structured with working, numbered points, and diagram/formula reference.
  5. **10-Mark Answer**: Complete essay-style structure (Introduction, Core Theory, Working Steps, Formulas, Applications, Conclusion).
  6. **Point-Wise Notes**: Bulleted key revision points for quick recall.
  7. **Examples & Analogies**: Real-world scenarios and kitchen/playground experiments.
- **Conversational Context & Real-Time Streaming**: Real-time response generation with typing animation, markdown rendering, and instant code/formula formatting.
- **Answer Copying**: One-click clipboard copy for study notes.
- **Academic Question Suggestions**: Pre-loaded subject-specific questions.

### 2. 📚 PDF Study Materials & RAG Knowledge Retrieval
- **Textbook & Notes Ingestion**: Upload chapter PDFs, class handouts, or revision guides (up to 30MB).
- **Intelligent Processing**: Extracts clean text page-by-page using **PyMuPDF (`pymupdf`)** and divides text into structured knowledge chunks with page numbers.
- **Semantic Vector Storage**: Indexes chunks into **ChromaDB** using **Sentence Transformers (`all-MiniLM-L6-v2`)**.
- **Grounded Answers & Citations**: Answers are grounded directly in the student's uploaded material with clickable verification citations: `[Source: Science_Ch6.pdf, Page 2]`.
- **Zero Fabrication**: If the textbook does not contain sufficient details, the tutor explicitly tells the student instead of inventing unsupported claims.

### 3. 🎯 AI Quiz Generator & Practice Testing
- **Custom Practice Quizzes**: Generate tests on any syllabus topic or directly from uploaded PDF chapters.
- **Configurable Difficulty & Length**: Choose Easy, Medium, or Hard difficulty, and 3, 5, or 10 questions.
- **Interactive Quiz Interface**: Clean card layout, progress tracker, and intuitive option selection.
- **Instant Scoring & Celebratory Feedback**: Real-time scoring, percentage calculation, and confetti celebration for high performers.
- **Pedagogical Explanations for Incorrect Answers**: Detailed question-by-question explanations detailing why the correct answer is right and why other options are incorrect.

### 4. 📊 Quiz Performance & History
- Track past quiz attempts with subject badges, dates, scores, and percentages.
- Full question-by-question review mode to revise mistakes before exams.

### 5. ⚙️ System Settings & Local Ollama AI Controls
- **Student Profile**: Customize Student Name, Target Grade/Class, and Primary Subject.
- **Ollama Integration**:
  - Live connection test to `http://localhost:11434`.
  - Automatic detection of downloaded local models (`llama3`, `mistral`, `phi3`, `qwen2.5`, etc.).
  - Built-in pedagogical fallback tutor engine that guarantees 100% functionality out-of-the-box even while Ollama is warming up.

---

## 🛠️ Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, Vite, Tailwind CSS, Axios, React Router v7, Lucide Icons, React Markdown |
| **Backend** | Python 3.11, FastAPI, Uvicorn, Pydantic, SQLAlchemy ORM, SQLite |
| **PDF Extraction** | PyMuPDF (`pymupdf` / `fitz`) with page-level chunking |
| **Vector DB / RAG**| ChromaDB, Sentence Transformers (`all-MiniLM-L6-v2`), SQLite hybrid retrieval |
| **AI Inference** | Ollama (Local open-source LLMs: `llama3`, `mistral`, `phi3`) + Built-in Educational Tutor Engine |

---

## 🚀 Quick Start Guide

### 1. Prerequisites
- **Python 3.11** (Installed and in PATH)
- **Node.js 18+** (For frontend development)
- **Ollama** (Optional for local LLM inference; download from [ollama.com](https://ollama.com))

### 2. Start Ollama (Recommended)
Install Ollama for Windows from [ollama.com/download](https://ollama.com/download), then open a terminal and download/start the recommended local model:
```bash
ollama run qwen2.5:3b
```
The first run downloads the model (about 2 GB). Ollama keeps the model loaded between requests to improve response speed.

### 3. Launch ExamMate AI

#### Option A: One-Click Launch (Unified Production Mode)
Double-click `run_app.bat` or run:
```bash
cd backend
.\venv\Scripts\activate
python run.py
```
Open **[http://localhost:8000](http://localhost:8000)** in your browser!

#### Option B: Development Mode (Vite Hot-Reloading)
In Terminal 1 (Backend):
```bash
cd backend
.\venv\Scripts\activate
python -m uvicorn app.main:app --port 8000 --reload
```

In Terminal 2 (Frontend):
```bash
cd frontend
npm run dev
```
Open **[http://localhost:5173](http://localhost:5173)** in your browser.

---

## 📂 Project Structure

```
d:\AI\chatbot\
├── backend\
│   ├── app\
│   │   ├── config.py             # System paths, upload limits, offline flags
│   │   ├── database.py           # SQLite engine & sessionmaker
│   │   ├── models.py             # SQLAlchemy models (Document, Chunks, Chat, Quiz, Settings)
│   │   ├── schemas.py            # Pydantic schemas
│   │   ├── services\
│   │   │   ├── ollama_service.py # Ollama API streaming & fallback tutor
│   │   │   ├── pdf_service.py    # PyMuPDF extractor with page tracking
│   │   │   ├── rag_service.py    # ChromaDB & semantic retrieval
│   │   │   ├── quiz_service.py   # AI quiz generator & answer evaluator
│   │   │   └── tutor_prompts.py  # System prompts (2-mark, 5-mark, 10-mark, etc.)
│   │   └── routers\
│   │       ├── dashboard.py      # Real-time dashboard statistics
│   │       ├── chat.py           # Chat streaming & conversation history
│   │       ├── documents.py      # PDF uploads, chunk preview, delete
│   │       ├── quizzes.py        # Quiz creation, taking, and scoring
│   │       └── settings.py       # Ollama health test & model selection
│   ├── sample_materials\         # Pre-generated sample NCERT Class 10 Science chapter
│   ├── uploads\                  # Stored user PDF files
│   ├── chromadb_data\            # Persistent ChromaDB vector store
│   └── run.py                    # FastAPI server entry point
├── frontend\
│   ├── src\
│   │   ├── api\client.js         # Axios API service client
│   │   ├── components\           # Sidebar, Header, MarkdownRenderer
│   │   ├── pages\                # Dashboard, Chatbot, StudyMaterials, Quiz, History, Settings
│   │   ├── App.jsx               # Router & dynamic layout
│   │   └── main.jsx
│   ├── dist\                     # Compiled production frontend build
│   └── package.json
├── run_app.bat                   # Convenience runner
└── README.md
```

---

## 🔒 Privacy & Safety Guarantee

- **100% Offline & Local**: No textbook data, student questions, or quiz responses ever leave your machine.
- **Zero Paid Subscriptions**: Powered completely by open-source libraries and local Ollama inference.
