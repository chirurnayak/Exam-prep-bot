import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import engine, Base, run_sqlite_migrations
from app.routers import dashboard, chat, documents, quizzes, settings, study_planner, timetable

# Create all database tables
Base.metadata.create_all(bind=engine)
run_sqlite_migrations()

app = FastAPI(
    title="ExamMate AI Backend",
    description="Intelligent Academic Assistant & Exam Preparation API for School Students",
    version="1.0.0"
)

# CORS middleware for local frontend development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from fastapi.staticfiles import StaticFiles
from pathlib import Path

# Include routers
app.include_router(dashboard.router)
app.include_router(chat.router)
app.include_router(documents.router)
app.include_router(quizzes.router)
app.include_router(settings.router)
app.include_router(study_planner.router)
app.include_router(timetable.router)

@app.get("/api/health")
def health_check():
    return {"status": "ok"}

# Mount frontend production build if available
frontend_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
else:
    @app.get("/")
    def root():
        return {
            "app": "ExamMate AI",
            "description": "AI-Powered School Exam Preparation Backend",
            "version": "1.0.0",
            "status": "online"
        }
