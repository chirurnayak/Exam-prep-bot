import re
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import DB_PATH

SQLALCHEMY_DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def run_sqlite_migrations():
    """Add new columns to existing SQLite tables without losing current data."""
    with engine.begin() as connection:
        def columns(table):
            rows = connection.exec_driver_sql(f"PRAGMA table_info({table})").all()
            return {row[1] for row in rows}

        migrations = {
            "student_settings": {
                "education_level": "TEXT DEFAULT 'School'",
                "university": "TEXT DEFAULT ''",
                "scheme": "TEXT DEFAULT ''",
                "branch": "TEXT DEFAULT 'General'",
                "academic_year": "TEXT DEFAULT ''",
                "semester": "TEXT DEFAULT ''",
                "subjects": "JSON",
            },
            "documents": {
                "education_level": "TEXT DEFAULT 'School'",
                "university": "TEXT DEFAULT ''",
                "scheme": "TEXT DEFAULT ''",
                "branch": "TEXT DEFAULT 'General'",
                "academic_year": "TEXT DEFAULT ''",
                "semester": "TEXT DEFAULT ''",
                "document_type": "TEXT DEFAULT 'Notes'",
                "module": "TEXT DEFAULT ''",
                "processing_status": "TEXT DEFAULT 'completed'",
                "metadata_json": "JSON",
            },
            "chat_conversations": {
                "branch": "TEXT DEFAULT 'General'",
                "semester": "TEXT DEFAULT ''",
                "education_level": "TEXT DEFAULT 'School'",
                "university": "TEXT DEFAULT ''",
                "scheme": "TEXT DEFAULT ''",
                "academic_year": "TEXT DEFAULT ''",
            },
            "quizzes": {
                "education_level": "TEXT DEFAULT 'School'",
                "university": "TEXT DEFAULT ''",
                "scheme": "TEXT DEFAULT ''",
                "branch": "TEXT DEFAULT 'General'",
                "academic_year": "TEXT DEFAULT ''",
                "semester": "TEXT DEFAULT ''",
                "question_type": "TEXT DEFAULT 'mcq'",
                "source_verified": "INTEGER DEFAULT 0",
            },
            "study_plans": {
                "class_grade": "TEXT DEFAULT 'Class 10'",
                "university": "TEXT DEFAULT ''",
                "scheme": "TEXT DEFAULT ''",
                "academic_year": "TEXT DEFAULT ''",
                "document_id": "INTEGER",
            },
            "study_tasks": {
                "source_document_id": "INTEGER",
            },
        }

        for table, table_columns in migrations.items():
            existing = columns(table)
            for column, definition in table_columns.items():
                if column not in existing:
                    connection.exec_driver_sql(
                        f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
                    )

        for column in ("ollama_url", "selected_model"):
            if column in columns("student_settings"):
                connection.exec_driver_sql(
                    f"ALTER TABLE student_settings DROP COLUMN {column}"
                )

        for message_id, content in connection.exec_driver_sql(
            "SELECT id, content FROM chat_messages "
            "WHERE sender = 'assistant' AND content LIKE '%Ollama%'"
        ).all():
            updated_content = re.sub(
                r"> [^\r\n]*ExamMate AI Tutor is currently running in local educational mode"
                r"[^\r\n]*configured in Settings\.\*\s*",
                "",
                content,
                flags=re.IGNORECASE | re.DOTALL,
            )
            updated_content = re.sub(
                r"(?:I found relevant excerpts|I couldn't retrieve supporting text)"
                r".*?local Ollama model is unavailable\..*?(?:try again\.)",
                "This saved answer could not be generated because the AI service was unavailable at that time.",
                updated_content,
                flags=re.IGNORECASE | re.DOTALL,
            )
            updated_content = re.sub(
                r"\bOllama\b",
                "AI service",
                updated_content,
                flags=re.IGNORECASE,
            ).strip()
            connection.exec_driver_sql(
                "UPDATE chat_messages SET content = ? WHERE id = ?",
                (updated_content, message_id),
            )

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
