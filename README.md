# 🎓 ExamMate AI – AI-Powered School Exam Preparation Assistant

**ExamMate AI** is a full-stack, responsive educational assistant and exam preparation platform designed for school and engineering students. It uses Google's Gemini API for tutoring and quiz generation, with the API key kept on the backend.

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

### 5. ⏱️ Timed Examinations & Mock Tests
- Create separate mock exams with configurable duration, question count, question types, difficulty, marks, and MCQ negative marking.
- Generate questions with Gemini, extract questions from uploaded PDFs/images, or combine paper questions with newly generated questions.
- Take exams with a server-owned deadline, question navigation, review flags, periodic progress saving, refresh recovery, and automatic timeout submission.
- Review objective and written-answer results, including AI-estimated written marks, explanations, missing points, and a separate examination history with retry support.
- Question-paper image inputs support PNG, JPG/JPEG, and WEBP (10MB maximum); PDFs support up to 30MB. Uploaded source files are processed in memory and are not retained.

### 6. ⚙️ Student Profile & Gemini AI Settings
- **Student Profile**: Customize Student Name, Target Grade/Class, and Primary Subject.
- **Gemini Integration**: Test the backend API connection and configure the model through environment variables. API keys are never sent to the browser.

---

## 🛠️ Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, Vite, Tailwind CSS, Axios, React Router v7, Lucide Icons, React Markdown |
| **Backend** | Python 3.11, FastAPI, Uvicorn, Pydantic, SQLAlchemy ORM, SQLite |
| **PDF Extraction** | PyMuPDF (`pymupdf` / `fitz`) with page-level chunking |
| **Vector DB / RAG**| ChromaDB, Sentence Transformers (`all-MiniLM-L6-v2`), SQLite hybrid retrieval |
| **AI Inference** | Google Gemini API (`google-genai`, configurable Gemini Flash model) |

---

## 🚀 Quick Start Guide

### 1. Prerequisites
- **Python 3.11** (Installed and in PATH)
- **Node.js 18+** (For frontend development)

### 2. Configure Gemini
From the repository root in PowerShell, install backend dependencies and create the backend environment file:
```bash
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if (-not (Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
notepad backend\.env
```

Edit `backend\.env` and set `GEMINI_API_KEY` to a key from Google AI Studio. `GEMINI_MODEL` defaults to `gemini-3.5-flash-lite`. Never commit the `.env` file.

### 3. Install frontend dependencies
```bash
cd frontend
npm ci
npm run build
cd ..
```

### 4. Run examination tests
With backend dependencies installed, run the focused API tests from the repository root:
```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m unittest test_examinations -v
```

For image-based question papers, configure `GEMINI_MODEL` in `backend\.env` to a Gemini model that supports image input. Image extraction uses the existing Gemini integration; no additional AI provider or package is required.

### 5. Launch ExamMate AI

#### Option A: One-Click Launch (Unified Production Mode)
Double-click `run_app.bat` or run:
```bash
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```
Open **[http://localhost:8000](http://localhost:8000)** in your browser!

#### Option B: Development Mode (Vite Hot-Reloading)
In Terminal 1 (Backend):
```bash
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000 --reload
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
│   │   ├── config.py             # System paths and Gemini environment configuration
│   │   ├── database.py           # SQLite engine & sessionmaker
│   │   ├── models.py             # SQLAlchemy models (Document, Chunks, Chat, Quiz, Settings)
│   │   ├── schemas.py            # Pydantic schemas
│   │   ├── services\
│   │   │   ├── gemini_service.py # Gemini API, prompts, and response generation
│   │   │   ├── pdf_service.py    # PyMuPDF extractor with page tracking
│   │   │   ├── rag_service.py    # ChromaDB & semantic retrieval
│   │   │   ├── quiz_service.py   # AI quiz generator & answer evaluator
│   │   │   ├── examination_service.py # Exam question generation & grading
│   │   │   └── tutor_prompts.py  # System prompts (2-mark, 5-mark, 10-mark, etc.)
│   │   └── routers\
│   │       ├── dashboard.py      # Real-time dashboard statistics
│   │       ├── chat.py           # Chat streaming & conversation history
│   │       ├── documents.py      # PDF uploads, chunk preview, delete
│   │       ├── quizzes.py        # Quiz creation, taking, and scoring
│   │       ├── examinations.py   # Timed examination lifecycle and history
│   │       └── settings.py       # Student settings & Gemini connection test
│   ├── sample_materials\         # Pre-generated sample NCERT Class 10 Science chapter
│   ├── uploads\                  # Stored user PDF files
│   ├── chromadb_data\            # Persistent ChromaDB vector store
│   └── run.py                    # FastAPI server entry point
├── frontend\
│   ├── src\
│   │   ├── api\client.js         # Axios API service client
│   │   ├── components\           # Sidebar, Header, MarkdownRenderer
│   │   ├── pages\                # Dashboard, Chatbot, StudyMaterials, Quiz, Examinations, History, Settings
│   │   ├── App.jsx               # Router & dynamic layout
│   │   └── main.jsx
│   ├── dist\                     # Compiled production frontend build
│   └── package.json
├── run_app.bat                   # Convenience runner
└── README.md
```

---

## 🔒 API Key & Data Handling

- `GEMINI_API_KEY` is read only by the backend from `backend/.env` locally or the backend service environment on Render; it is not returned by any API or stored in browser storage.
- Chat questions, selected PDF excerpts, and quiz-generation context are sent to Google's Gemini API to generate responses.
- Examination question generation, source extraction, and written-answer evaluation are sent to the configured Gemini model. Uploaded question-paper files are not retained by the examination upload flow; extracted questions and exam progress are stored in the local SQLite database.
- `.env` files and uploaded PDFs are excluded from Git.

---

## 🚀 Deploying on Render

The repository includes a root-level `render.yaml` Blueprint for two Render services:

- **API:** FastAPI/Uvicorn, with `backend` as its root directory.
- **Frontend:** React/Vite static site, with `frontend` as its root directory.

To deploy, push the project to your GitHub repository yourself, then in Render choose **New → Blueprint**, connect that repository, and apply the configuration from `render.yaml`. The API build installs `backend/requirements.txt`; the frontend build runs `npm ci && npm run build` and publishes `frontend/dist`. The API starts with Uvicorn bound to `0.0.0.0:$PORT` and exposes `/api/health` for health checks.

Set `GEMINI_API_KEY` in the **API service's Render environment settings**. Use the key from Google AI Studio; do not put it in `frontend`, a `VITE_` variable, or a committed file. `GEMINI_MODEL` defaults to `gemini-3.5-flash-lite`. The frontend receives the backend API URL in the build-time `VITE_API_BASE_URL` variable. The API's `FRONTEND_ORIGINS` setting allows only the configured Render frontend origin (local Vite origins are allowed by default for development).

The Blueprint uses a persistent disk mounted at `/var/data`, configured as `DATA_DIR`. SQLite (`exammate.db`), uploaded study PDFs, and the ChromaDB data directory are stored there so they survive service restarts and deploys. Persistent disks require a paid web-service plan and keep this app to a single backend instance; SQLite and a local disk are not suitable for horizontal scaling. Increase the disk size if the stored PDFs and indexes need more space. A new Render disk starts empty: local database rows, PDFs, and vector indexes are not automatically copied from your computer or GitHub. Migrate any existing data separately and securely if you need it in production.

Study-material text chunks are stored in SQLite and the RAG service has a SQLite keyword-search fallback if local vector embeddings are unavailable. This keeps uploads and material-grounded lookups usable on a fresh instance; semantic retrieval requires the embedding model to be available in the server's local model cache. For multiple backend instances or managed backups, migrate SQLite and local file storage to PostgreSQL and object storage before scaling.

### Render service settings

| Service | Root directory | Build command | Start command / publish directory |
| --- | --- | --- | --- |
| API web service | `backend` | `pip install -r requirements.txt` | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Frontend static site | `frontend` | `npm ci && npm run build` | Publish directory: `dist` |

| Service | Environment variable | Value |
| --- | --- | --- |
| API | `GEMINI_API_KEY` | Your Google AI Studio key; set only in the Render API service's environment |
| API | `GEMINI_MODEL` | `gemini-3.5-flash-lite` |
| API | `FRONTEND_ORIGINS` | `https://exam-prep-bot-web.onrender.com` |
| API | `DATA_DIR` | `/var/data` |
| Frontend | `VITE_API_BASE_URL` | `https://exam-prep-bot-api.onrender.com/api` |

The Blueprint sets `PYTHON_VERSION=3.11.11`, `GEMINI_MODEL=gemini-3.5-flash-lite`, `DATA_DIR=/var/data`, and the frontend/backend URLs used for CORS and API requests. Confirm the service names and their `.onrender.com` URLs match those values if you rename either service. If you use custom domains, update both `FRONTEND_ORIGINS` and `VITE_API_BASE_URL`, then redeploy the frontend so Vite rebuilds with the new API URL.
