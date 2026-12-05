import asyncio
import os
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import (
    engine,
    Base,
    create_database_extensions,
    run_postgresql_migrations,
    run_sqlite_migrations,
)
from app.config import MAX_FILE_SIZE_MB
from app.routers import auth, dashboard, chat, documents, quizzes, examinations, settings, study_planner, timetable

# Create all database tables
create_database_extensions()
Base.metadata.create_all(bind=engine)
run_postgresql_migrations()
run_sqlite_migrations()


@asynccontextmanager
async def lifespan(_app):
    await documents.recover_pending_document_processing()
    recovery_task = asyncio.create_task(documents.monitor_pending_document_processing())
    try:
        yield
    finally:
        recovery_task.cancel()
        with suppress(asyncio.CancelledError):
            await recovery_task


app = FastAPI(
    title="ExamMate AI Backend",
    description="Intelligent Academic Assistant & Exam Preparation API for School Students",
    version="1.0.0",
    lifespan=lifespan,
)

configured_frontend_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
frontend_origins = list(dict.fromkeys([
    "https://exam-prep-bot-rho.vercel.app",
    *configured_frontend_origins,
]))


@app.middleware("http")
async def validate_browser_origin(request, call_next):
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") not in frontend_origins:
            return JSONResponse(status_code=403, content={"detail": "Request origin is not allowed."})
    if request.method == "POST" and request.url.path == "/api/documents/upload":
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                request_size = int(content_length)
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid upload content length."})
            request_limit = MAX_FILE_SIZE_MB * 1024 * 1024 + 1024 * 1024
            if request_size > request_limit:
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Upload request exceeds the {MAX_FILE_SIZE_MB}MB file limit."},
                )
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Accept", "Authorization", "Content-Type"],
)

from fastapi.staticfiles import StaticFiles
from pathlib import Path
from starlette.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

# Include routers
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(chat.router)
app.include_router(documents.router)
app.include_router(quizzes.router)
app.include_router(examinations.router)
app.include_router(settings.router)
app.include_router(study_planner.router)
app.include_router(timetable.router)

@app.get("/api/health")
def health_check():
    return {"status": "ok"}

# Mount frontend production build if available
frontend_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    class SPAStaticFiles(StaticFiles):
        async def get_response(self, path, scope):
            clean_path = path.replace("\\", "/").lstrip("/")
            if clean_path == "api" or clean_path.startswith("api/"):
                return JSONResponse(status_code=404, content={"detail": "Not Found"})
            try:
                return await super().get_response(path, scope)
            except StarletteHTTPException as exc:
                if exc.status_code == 404 and "." not in Path(path).name:
                    return await super().get_response("index.html", scope)
                raise

    app.mount("/", SPAStaticFiles(directory=str(frontend_dist), html=True), name="frontend")
else:
    @app.get("/")
    def root():
        return {
            "app": "ExamMate AI",
            "description": "AI-Powered School Exam Preparation Backend",
            "version": "1.0.0",
            "status": "online"
        }
