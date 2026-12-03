import os
import re
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import DB_PATH

SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DB_PATH}")
connect_args = {"check_same_thread": False} if SQLALCHEMY_DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def create_database_extensions():
    if engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS vector")

def run_postgresql_migrations():
    if engine.dialect.name != "postgresql":
        return

    with engine.begin() as connection:
        connection.exec_driver_sql(
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS "
            "full_name VARCHAR(100) NOT NULL DEFAULT 'Student'"
        )
        connection.exec_driver_sql(
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS content_hash VARCHAR(64)"
        )
        connection.exec_driver_sql(
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS processing_started_at TIMESTAMP"
        )
        connection.exec_driver_sql(
            "ALTER TABLE document_chunks "
            "ADD COLUMN IF NOT EXISTS embedding vector(384)"
        )
        tenant_tables = (
            "student_settings",
            "documents",
            "document_chunks",
            "chat_conversations",
            "chat_messages",
            "quizzes",
            "quiz_questions",
            "quiz_attempts",
            "examinations",
            "examination_questions",
            "examination_attempts",
            "examination_answers",
            "study_plans",
            "study_tasks",
            "timetable_sessions",
        )
        for table in tenant_tables:
            connection.exec_driver_sql(
                f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS "
                "owner_id INTEGER REFERENCES users(id) ON DELETE CASCADE"
            )
            connection.exec_driver_sql(
                f"CREATE INDEX IF NOT EXISTS ix_{table}_owner_id ON {table} (owner_id)"
            )
        connection.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_documents_owner_content_hash "
            "ON documents (owner_id, content_hash)"
        )
        connection.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_student_settings_owner_id "
            "ON student_settings (owner_id)"
        )

def run_sqlite_migrations():
    """Add new columns to existing SQLite tables without losing current data."""
    if engine.dialect.name != "sqlite":
        return

    with engine.begin() as connection:
        def columns(table):
            rows = connection.exec_driver_sql(f"PRAGMA table_info({table})").all()
            return {row[1] for row in rows}

        migrations = {
            "users": {
                "full_name": "VARCHAR(100) NOT NULL DEFAULT 'Student'",
            },
            "student_settings": {
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
                "education_level": "TEXT DEFAULT 'School'",
                "university": "TEXT DEFAULT ''",
                "scheme": "TEXT DEFAULT ''",
                "branch": "TEXT DEFAULT 'General'",
                "academic_year": "TEXT DEFAULT ''",
                "semester": "TEXT DEFAULT ''",
                "subjects": "JSON",
            },
            "documents": {
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
                "content_hash": "VARCHAR(64)",
                "education_level": "TEXT DEFAULT 'School'",
                "university": "TEXT DEFAULT ''",
                "scheme": "TEXT DEFAULT ''",
                "branch": "TEXT DEFAULT 'General'",
                "academic_year": "TEXT DEFAULT ''",
                "semester": "TEXT DEFAULT ''",
                "document_type": "TEXT DEFAULT 'Notes'",
                "module": "TEXT DEFAULT ''",
                "processing_status": "TEXT DEFAULT 'completed'",
                "processing_started_at": "TIMESTAMP",
                "metadata_json": "JSON",
            },
            "document_chunks": {
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
                "embedding": "JSON",
            },
            "chat_conversations": {
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
                "branch": "TEXT DEFAULT 'General'",
                "semester": "TEXT DEFAULT ''",
                "education_level": "TEXT DEFAULT 'School'",
                "university": "TEXT DEFAULT ''",
                "scheme": "TEXT DEFAULT ''",
                "academic_year": "TEXT DEFAULT ''",
            },
            "quizzes": {
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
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
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
                "class_grade": "TEXT DEFAULT 'Class 10'",
                "university": "TEXT DEFAULT ''",
                "scheme": "TEXT DEFAULT ''",
                "academic_year": "TEXT DEFAULT ''",
                "document_id": "INTEGER",
            },
            "study_tasks": {
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
                "source_document_id": "INTEGER",
            },
            "chat_messages": {
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
            },
            "quiz_questions": {
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
            },
            "quiz_attempts": {
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
            },
            "examinations": {
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
            },
            "examination_questions": {
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
            },
            "examination_attempts": {
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
            },
            "examination_answers": {
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
            },
            "timetable_sessions": {
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
            },
        }

        for table, table_columns in migrations.items():
            existing = columns(table)
            for column, definition in table_columns.items():
                if column not in existing:
                    connection.exec_driver_sql(
                        f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
                    )

        tenant_tables = tuple(migrations)
        tenant_tables = tuple(
            table for table in tenant_tables if "owner_id" in migrations[table]
        )
        for table in tenant_tables:
            connection.exec_driver_sql(
                f"CREATE INDEX IF NOT EXISTS ix_{table}_owner_id ON {table} (owner_id)"
            )
        connection.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_documents_owner_content_hash "
            "ON documents (owner_id, content_hash)"
        )
        connection.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_student_settings_owner_id "
            "ON student_settings (owner_id)"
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
