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

### 2. 📚 Study Materials & RAG Knowledge Retrieval
- **Textbook & Notes Ingestion**: Upload PDF, DOCX, and UTF-8 TXT study materials (up to 30MB each).
- **Responsive Processing**: Files are staged in bounded chunks, deduplicated by content, and processed in the background with per-file status and retry support. A retry requeues failed or processing jobs stalled for over 15 minutes.
- **Safe Schema Updates**: Existing SQLite and PostgreSQL databases add nullable content-hash and processing-lease columns automatically; no manual migration is required.
- **Page-aware extraction**: PDFs are extracted with **PyMuPDF (`pymupdf`)**; DOCX and TXT are streamed into structured knowledge chunks.
- **Scanned PDF support**: image-only pages use PyMuPDF OCR when Tesseract and its English language data are installed on the backend host. Without them, the document is marked for review with an actionable message instead of being indexed as empty.
- **Semantic Vector Storage**: Indexes chunks into **ChromaDB** using **Sentence Transformers (`all-MiniLM-L6-v2`)**, in small batches to limit memory use.
- **Grounded Answers & Citations**: Answers are grounded directly in the student's uploaded material with clickable verification citations: `[Source: Science_Ch6.pdf, Page 2]`.
- **Zero Fabrication**: If the textbook does not contain sufficient details, the tutor explicitly tells the student instead of inventing unsupported claims.

### 3. 🎯 AI Quiz Generator & Practice Testing
- **Custom Practice Quizzes**: Generate tests on any syllabus topic or directly from uploaded study materials.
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

### 7. 🔐 Accounts & Private Study Workspaces
- Register with a name, email, and 12+ character password; passwords are stored as Argon2 hashes.
- Sign in uses an HTTP-only, same-site session cookie. “Remember me” controls whether the browser keeps the cookie; sessions are revoked on sign-out and password reset.
- Chatbot, study materials, settings, quizzes, exams, and progress APIs require an authenticated session and scope data to its owner.
- Password recovery is enabled by configuring `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, and the public frontend `FRONTEND_URL`. Without these settings, the recovery page reports that email delivery is not configured and does not claim to send a link.
- On startup, the existing database is migrated in place to add the user's display name; no database replacement is needed. Older records without an owner remain unassigned rather than being exposed to an arbitrary account.

---

## 🛠️ Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, Vite, Tailwind CSS, Axios, React Router v7, Lucide Icons, React Markdown |
| **Backend** | Python 3.11, FastAPI, Uvicorn, Pydantic, SQLAlchemy ORM, SQLite (local) / PostgreSQL (Cloud Run) |
| **Document Extraction** | PyMuPDF (`pymupdf` / `fitz`) for PDFs, streaming UTF-8 and DOCX XML extraction |
| **Vector DB / RAG**| ChromaDB + SQLite retrieval (local), pgvector + PostgreSQL retrieval (Cloud Run), Sentence Transformers (`all-MiniLM-L6-v2`) |
| **AI Inference** | Google Gemini API (`google-genai`, configurable Gemini Flash model) |

---

## 🚀 Quick Start Guide

### 1. Prerequisites
- **Python 3.11** (Installed and in PATH)
- **Node.js 18+** (For frontend development)
- **Tesseract OCR** (Optional; needed to extract text from scanned/image-only PDF pages)

### 2. Configure Gemini
From the repository root in PowerShell, install backend dependencies and create the backend environment file:
```bash
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if (-not (Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
notepad backend\.env
```

Edit `backend\.env` and set `GEMINI_API_KEY` to a key from Google AI Studio. `GEMINI_MODEL` defaults to `gemini-3.5-flash-lite`. Never commit the `.env` file.

To enable password-reset email, set `FRONTEND_URL` to the browser-facing app URL and provide the SMTP settings listed above in `backend\.env`. Keep SMTP credentials server-side and out of frontend environment files.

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

Study-material uploads are stored before processing and return while extraction/indexing continues in a bounded background worker pool. The chatbot enables a material only after indexing completes. Waiting jobs and jobs stale for more than 15 minutes are recovered on backend startup.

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

- `GEMINI_API_KEY` is read only by the backend from `backend/.env` locally or the backend service environment/Secret Manager in production; it is not returned by any API or stored in browser storage.
- Chat questions, selected PDF excerpts, and quiz-generation context are sent to Google's Gemini API to generate responses.
- Examination question generation, source extraction, and written-answer evaluation are sent to the configured Gemini model. Uploaded question-paper files are not retained by the examination upload flow; extracted questions and exam progress are stored in the local SQLite database.
- `.env` files and uploaded PDFs are excluded from Git.

---

## 🚀 Deploying on Vercel + Render (free demo)

The root `render.yaml` defines a free Render web service for FastAPI. `frontend/vercel.json` sends `/api/*` requests through Vercel to `https://exam-prep-bot-tbph.onrender.com/api/*` and routes other requests to the React app. If Render assigns a different service URL, update the API rewrite target before deploying the frontend.

1. Import the GitHub repository into Vercel, set the root directory to `frontend`, and deploy with the Vite preset, `npm ci`, `npm run build`, and `dist` output.
2. Connect the same repository to Render and create a Blueprint from `render.yaml`. Set `GEMINI_API_KEY` in the Render API service's environment using the Google AI Studio key. Set `FRONTEND_ORIGINS` to the exact deployed Vercel site origin (scheme and hostname only, no path or trailing slash).
3. If Render assigns a different service URL than the configured rewrite target, update `frontend/vercel.json` and redeploy Vercel. Leaving `VITE_API_BASE_URL` empty uses this same-origin proxy. If setting it to the Render service origin, the frontend appends `/api` when needed and sends credentialed cross-origin requests; the backend must allow the exact Vercel origin.
4. Verify the API at `https://YOUR_RENDER_SERVICE.onrender.com/api/health`, then open the Vercel site and create an account. Passwords must be at least 12 characters.

The Render Blueprint sets `APP_ENV=production` so cross-origin session cookies are Secure, HttpOnly, and SameSite=None. Only the API reads `GEMINI_API_KEY`; never put it in frontend code, a `VITE_` variable, or GitHub. The API applies default quotas of 20 AI operations per account per day and 100 total per day.

For local chatbot testing, `DEV_AI_TEST_MODE=true` may be set in `backend/.env` only while `APP_ENV=development`. This skips only the per-account daily cap; requests still require an authenticated account, are recorded, and remain subject to the shared daily cap. The backend refuses to start if this mode is enabled with `APP_ENV=production`.

AI usage is stored in the `ai_usage` table as separate per-user (`user:<id>`) and shared (`global`) rows, each keyed by an ISO date. The daily limits use the server's local date; a new date starts a new counter row, while prior rows are retained.

This is a temporary demo configuration: Render's free filesystem is ephemeral and the free service may sleep when idle. SQLite users/sessions, uploaded PDFs, Chroma indexes, and usage counters can be lost when the service restarts or redeploys; local data is not imported. Do not use this setup for sensitive or irreplaceable records. PDF text remains in SQLite and the app can fall back to keyword retrieval if local vector embeddings are unavailable; semantic retrieval depends on the embedding model fitting the free instance's resources. Persistent storage, reliable backups, and scaling require a separate paid or managed database/object-storage setup, which this configuration does not create.

## ☁️ Deploying the API on Cloud Run and the frontend on Vercel

The Cloud Run backend uses the root [`Dockerfile`](./Dockerfile) and the Vercel frontend uses the existing Vite app in `frontend`. This deployment keeps Gemini credentials on the server and uses managed storage for data that must survive Cloud Run instance restarts:

- **Cloud SQL for PostgreSQL + pgvector:** application records, study-material chunks, and semantic embeddings.
- **Cloud Storage:** uploaded study-material PDFs.
- **Secret Manager:** the Gemini API key.
- **Cloud Run:** FastAPI API container; the app listens on `0.0.0.0:$PORT`.
- **Vercel:** React/Vite static site; SPA routes fall back to `index.html`.

The container build downloads the default `all-MiniLM-L6-v2` embedding model into the image so semantic retrieval can work without a writable local model cache. Cloud Run's local filesystem is otherwise treated as temporary. Keep `GCS_BUCKET` set in production; leaving it empty selects local file storage, which is not durable on Cloud Run.

### Deployment settings

| Service | Root / source | Build | Start / output |
| --- | --- | --- | --- |
| Cloud Run API | Repository root (`.`) | `gcloud builds submit --tag REGION-docker.pkg.dev/PROJECT_ID/exammate/exammate-api .` | Dockerfile starts `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}`; health endpoint `/api/health` |
| Vercel frontend | `frontend` | `npm ci` then `npm run build` | Publish directory: `dist` |

Set these Cloud Run environment values: `GCS_BUCKET`, `GEMINI_MODEL`, and `FRONTEND_ORIGINS`. Map `DATABASE_URL` and `GEMINI_API_KEY` from Secret Manager. For same-origin session cookies, keep the frontend API base as `/api` and change the API rewrite in `frontend/vercel.json` to target the Cloud Run URL. Cloud Run provides `PORT`; do not hardcode a localhost port.

### One-time Google Cloud setup

1. Select a Google Cloud project, enable billing, and enable the **Cloud Run**, **Cloud Build**, **Artifact Registry**, **Cloud SQL Admin**, **Secret Manager**, and **Cloud Storage** APIs.
2. Create a Cloud SQL **PostgreSQL** instance and database, and create a database user. Give the Cloud Run runtime service account the **Cloud SQL Client** role. The app enables the `vector` extension on startup and creates its tables; the database user must be allowed to create that extension. The SQL instance should be in the same region as Cloud Run.
3. Create a private Cloud Storage bucket in the same region and give the Cloud Run runtime service account **Storage Object User** on that bucket.
4. Create a Secret Manager secret named `gemini-api-key` containing the Google AI Studio key. Grant the Cloud Run runtime service account **Secret Manager Secret Accessor** for that secret. Do not put the key in Vercel or a `VITE_` variable.
5. Create an Artifact Registry Docker repository (for example `exammate`) in the target region.

Create the runtime identity and grant it access to the database, private bucket, and both secrets. Create `gemini-api-key` and `cloudsql-database-url` in Secret Manager and add their secret values through the Google Cloud Console; the latter's value is the `DATABASE_URL` format shown below.

```powershell
gcloud iam service-accounts create exammate-runtime --project=PROJECT_ID
gcloud projects add-iam-policy-binding PROJECT_ID `
  --member=serviceAccount:exammate-runtime@PROJECT_ID.iam.gserviceaccount.com `
  --role=roles/cloudsql.client
gcloud storage buckets add-iam-policy-binding gs://YOUR_BUCKET_NAME `
  --member=serviceAccount:exammate-runtime@PROJECT_ID.iam.gserviceaccount.com `
  --role=roles/storage.objectUser
gcloud secrets add-iam-policy-binding gemini-api-key `
  --member=serviceAccount:exammate-runtime@PROJECT_ID.iam.gserviceaccount.com `
  --role=roles/secretmanager.secretAccessor
gcloud secrets add-iam-policy-binding cloudsql-database-url `
  --member=serviceAccount:exammate-runtime@PROJECT_ID.iam.gserviceaccount.com `
  --role=roles/secretmanager.secretAccessor
```

The database URL uses the Cloud SQL Unix socket. Copy [`backend/.env.cloudrun.example`](./backend/.env.cloudrun.example) as a reference, not as a file to commit with credentials. URL-encode special characters in the database password:

```text
postgresql+psycopg://DB_USER:URL_ENCODED_PASSWORD@/DB_NAME?host=/cloudsql/PROJECT_ID:REGION:INSTANCE_NAME
```

Attach the Cloud SQL instance to the Cloud Run service using the same `PROJECT_ID:REGION:INSTANCE_NAME` connection name. For existing local data, do not point Cloud Run at a copy of the SQLite file: export/migrate the SQLite records, copy existing PDFs to the bucket, update their `file_path` values to `gs://BUCKET/OBJECT`, and import the document chunks before switching users over. `create_all` is not a data migration. Existing Chroma indexes are not imported; embeddings are rebuilt from stored chunks when documents are uploaded again, or can be backfilled separately.

### Build and deploy the API

Run these commands from the repository root after substituting your project and region values. The commands create/build/deploy resources only when you choose to run them; no deployment has been performed as part of this preparation.

```powershell
gcloud config set project PROJECT_ID
gcloud artifacts repositories create exammate --repository-format=docker --location=REGION
gcloud builds submit --tag REGION-docker.pkg.dev/PROJECT_ID/exammate/exammate-api .
gcloud run deploy exammate-api `
  --image REGION-docker.pkg.dev/PROJECT_ID/exammate/exammate-api `
  --region REGION `
  --allow-unauthenticated `
  --add-cloudsql-instances PROJECT_ID:REGION:INSTANCE_NAME `
  --service-account exammate-runtime@PROJECT_ID.iam.gserviceaccount.com `
  --set-env-vars "GCS_BUCKET=YOUR_BUCKET_NAME,GEMINI_MODEL=gemini-3.5-flash-lite,FRONTEND_ORIGINS=https://YOUR_VERCEL_DOMAIN" `
  --set-secrets "DATABASE_URL=cloudsql-database-url:latest,GEMINI_API_KEY=gemini-api-key:latest" `
  --memory 2Gi `
  --cpu 2 `
  --concurrency 2 `
  --timeout 900
```

The Cloud Run service is network-public, while application APIs require a signed-in account (except health and account-creation/sign-out routes). After deployment, copy the service URL (for example `https://exammate-api-....run.app`) and verify `https://YOUR_CLOUD_RUN_URL/api/health` returns `{"status":"ok"}`. Adjust CPU, memory, concurrency, and request timeout for your workload.

### Deploy the frontend on Vercel

Import the same GitHub repository into Vercel and set:

| Setting | Value |
| --- | --- |
| Framework preset | Vite |
| Root directory | `frontend` |
| Install command | `npm ci` |
| Build command | `npm run build` |
| Output directory | `dist` |
| API base | `/api` (proxied by the Vercel rewrite to Cloud Run) |

Set Cloud Run's `FRONTEND_ORIGINS` to the exact deployed Vercel origin (scheme and hostname only, no `/api` or trailing slash), for example `https://your-project.vercel.app`, and redeploy Cloud Run. Vercel preview deployments use different origins; add only the preview origins you intend to support to the comma-separated `FRONTEND_ORIGINS` value and allow them in the Vercel rewrite configuration.

Cloud SQL and Cloud Storage are required for persistent production records and PDFs. If you deploy without them, the current SQLite database, Chroma data, and local uploads remain local-development-only and can be lost when a Cloud Run instance is replaced. Do not scale multiple instances against a local SQLite database or local files.
