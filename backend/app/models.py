import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Float, Boolean, JSON, Table, UniqueConstraint, Index
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector
from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(100), nullable=False, default="Student")
    email = Column(String(254), nullable=False, unique=True, index=True)
    password_hash = Column(String(512), nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime, nullable=False, index=True)
    used_at = Column(DateTime, nullable=True)


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)


class AIUsage(Base):
    __tablename__ = "ai_usage"
    __table_args__ = (
        UniqueConstraint("scope", "usage_date", name="uq_ai_usage_scope_date"),
    )

    id = Column(Integer, primary_key=True, index=True)
    scope = Column(String(32), nullable=False)
    usage_date = Column(String(10), nullable=False)
    request_count = Column(Integer, nullable=False, default=0)


chat_conversation_documents = Table(
    "chat_conversation_documents",
    Base.metadata,
    Column("conversation_id", Integer, ForeignKey("chat_conversations.id", ondelete="CASCADE"), primary_key=True),
    Column("document_id", Integer, ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True),
)

quiz_documents = Table(
    "quiz_documents",
    Base.metadata,
    Column("quiz_id", Integer, ForeignKey("quizzes.id", ondelete="CASCADE"), primary_key=True),
    Column("document_id", Integer, ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True),
)

class StudentSetting(Base):
    __tablename__ = "student_settings"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, unique=True, index=True)
    student_name = Column(String(100), default="Student")
    target_class = Column(String(50), default="Class 10")
    favorite_subject = Column(String(50), default="Science")
    default_response_style = Column(String(50), default="detailed")
    education_level = Column(String(50), default="School")
    university = Column(String(200), default="")
    scheme = Column(String(100), default="")
    branch = Column(String(100), default="General")
    academic_year = Column(String(50), default="")
    semester = Column(String(50), default="")
    subjects = Column(JSON, default=list)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        Index("uq_documents_owner_content_hash", "owner_id", "content_hash", unique=True),
    )

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_size = Column(Integer, nullable=False)
    content_hash = Column(String(64), nullable=True)
    page_count = Column(Integer, default=0)
    chunk_count = Column(Integer, default=0)
    subject = Column(String(100), default="General")
    class_grade = Column(String(50), default="Class 10")
    education_level = Column(String(50), default="School")
    university = Column(String(200), default="")
    scheme = Column(String(100), default="")
    branch = Column(String(100), default="General")
    academic_year = Column(String(50), default="")
    semester = Column(String(50), default="")
    document_type = Column(String(50), default="Notes")
    module = Column(String(100), default="")
    processing_status = Column(String(30), default="completed")
    processing_started_at = Column(DateTime, nullable=True)
    metadata_json = Column(JSON, default=dict)
    uploaded_at = Column(DateTime, default=datetime.datetime.utcnow)

    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")
    conversations = relationship("ChatConversation", secondary=chat_conversation_documents, back_populates="documents")
    quizzes = relationship("Quiz", secondary=quiz_documents, back_populates="documents")

class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    chunk_index = Column(Integer, nullable=False)
    page_number = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    vector_id = Column(String(100), nullable=True)
    embedding = Column(Vector(384).with_variant(JSON(), "sqlite"), nullable=True)

    document = relationship("Document", back_populates="chunks")

class ChatConversation(Base):
    __tablename__ = "chat_conversations"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    title = Column(String(200), default="New Study Session")
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    subject = Column(String(100), default="General")
    class_grade = Column(String(50), default="Class 10")
    response_style = Column(String(50), default="detailed")
    education_level = Column(String(50), default="School")
    university = Column(String(200), default="")
    scheme = Column(String(100), default="")
    branch = Column(String(100), default="General")
    academic_year = Column(String(50), default="")
    semester = Column(String(50), default="")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    messages = relationship("ChatMessage", back_populates="conversation", cascade="all, delete-orphan")
    document = relationship("Document", foreign_keys=[document_id])
    documents = relationship("Document", secondary=chat_conversation_documents, back_populates="conversations")

class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    conversation_id = Column(Integer, ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=False)
    sender = Column(String(20), nullable=False)  # 'user' or 'assistant'
    content = Column(Text, nullable=False)
    response_style = Column(String(50), nullable=True)
    sources = Column(JSON, nullable=True)  # list of {document: str, page: int, snippet: str}
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    conversation = relationship("ChatConversation", back_populates="messages")

class Quiz(Base):
    __tablename__ = "quizzes"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    subject = Column(String(100), default="General")
    class_grade = Column(String(50), default="Class 10")
    topic = Column(String(255), nullable=False)
    difficulty = Column(String(50), default="Medium")
    question_count = Column(Integer, default=5)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    education_level = Column(String(50), default="School")
    university = Column(String(200), default="")
    scheme = Column(String(100), default="")
    branch = Column(String(100), default="General")
    academic_year = Column(String(50), default="")
    semester = Column(String(50), default="")
    question_type = Column(String(50), default="mcq")
    source_verified = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    questions = relationship("QuizQuestion", back_populates="quiz", cascade="all, delete-orphan")
    attempts = relationship("QuizAttempt", back_populates="quiz", cascade="all, delete-orphan")
    document = relationship("Document", foreign_keys=[document_id])
    documents = relationship("Document", secondary=quiz_documents, back_populates="quizzes")

class QuizQuestion(Base):
    __tablename__ = "quiz_questions"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    quiz_id = Column(Integer, ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False)
    question_text = Column(Text, nullable=False)
    question_type = Column(String(50), default="mcq")  # mcq, true_false, short_answer
    options = Column(JSON, nullable=True)  # List of strings e.g. ["A", "B", "C", "D"]
    correct_answer = Column(Text, nullable=False)
    explanation = Column(Text, nullable=False)
    marks = Column(Integer, default=1)

    quiz = relationship("Quiz", back_populates="questions")

class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    quiz_id = Column(Integer, ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False)
    score = Column(Float, nullable=False)
    total_marks = Column(Integer, nullable=False)
    percentage = Column(Float, nullable=False)
    user_answers = Column(JSON, nullable=False)  # mapping of {question_id: user_answer}
    evaluations = Column(JSON, nullable=False)   # list of evaluations with details
    completed_at = Column(DateTime, default=datetime.datetime.utcnow)

    quiz = relationship("Quiz", back_populates="attempts")


class Examination(Base):
    __tablename__ = "examinations"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    title = Column(String(200), nullable=False)
    subject = Column(String(100), nullable=False)
    topic = Column(String(500), default="")
    difficulty = Column(String(20), nullable=False)
    requested_question_count = Column(Integer, nullable=False)
    duration_minutes = Column(Integer, nullable=False)
    question_types = Column(JSON, nullable=False)
    marks_per_question = Column(Float, nullable=True)
    negative_marking = Column(Float, default=0.0)
    source_mode = Column(String(20), nullable=False)
    source_document_ids = Column(JSON, default=list)
    source_labels = Column(JSON, default=list)
    practice_mode = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    questions = relationship(
        "ExaminationQuestion",
        back_populates="examination",
        cascade="all, delete-orphan",
        order_by="ExaminationQuestion.order_index",
    )
    attempts = relationship(
        "ExaminationAttempt",
        back_populates="examination",
        cascade="all, delete-orphan",
    )


class ExaminationQuestion(Base):
    __tablename__ = "examination_questions"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    examination_id = Column(Integer, ForeignKey("examinations.id", ondelete="CASCADE"), nullable=False)
    order_index = Column(Integer, nullable=False)
    question_text = Column(Text, nullable=False)
    question_type = Column(String(20), nullable=False)
    options = Column(JSON, nullable=True)
    correct_answer = Column(Text, nullable=True)
    explanation = Column(Text, nullable=True)
    marking_guide = Column(Text, nullable=True)
    marks = Column(Float, nullable=False, default=1.0)
    source_type = Column(String(20), nullable=False, default="ai")
    answer_source = Column(String(20), nullable=False, default="ai_estimate")

    examination = relationship("Examination", back_populates="questions")
    answers = relationship("ExaminationAnswer", back_populates="question", cascade="all, delete-orphan")


class ExaminationAttempt(Base):
    __tablename__ = "examination_attempts"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    examination_id = Column(Integer, ForeignKey("examinations.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(20), nullable=False, default="active")
    started_at = Column(DateTime, nullable=False)
    deadline_at = Column(DateTime, nullable=False)
    submitted_at = Column(DateTime, nullable=True)
    result_json = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    examination = relationship("Examination", back_populates="attempts")
    answers = relationship("ExaminationAnswer", back_populates="attempt", cascade="all, delete-orphan")


class ExaminationAnswer(Base):
    __tablename__ = "examination_answers"
    __table_args__ = (
        UniqueConstraint("attempt_id", "question_id", name="uq_exam_answer_attempt_question"),
    )

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    attempt_id = Column(Integer, ForeignKey("examination_attempts.id", ondelete="CASCADE"), nullable=False)
    question_id = Column(Integer, ForeignKey("examination_questions.id", ondelete="CASCADE"), nullable=False)
    answer = Column(Text, nullable=False, default="")
    visited = Column(Boolean, nullable=False, default=False)
    marked_for_review = Column(Boolean, nullable=False, default=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    attempt = relationship("ExaminationAttempt", back_populates="answers")
    question = relationship("ExaminationQuestion", back_populates="answers")


class StudyPlan(Base):
    __tablename__ = "study_plans"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    education_level = Column(String(50), default="School")
    class_grade = Column(String(50), default="Class 10")
    university = Column(String(200), default="")
    scheme = Column(String(100), default="")
    branch = Column(String(100), default="General")
    academic_year = Column(String(50), default="")
    semester = Column(String(50), default="")
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    subjects = Column(JSON, default=list)
    examination_dates = Column(JSON, default=dict)
    daily_hours = Column(Float, default=2.0)
    preferred_times = Column(JSON, default=list)
    preparation_level = Column(String(50), default="Intermediate")
    difficult_subjects = Column(JSON, default=list)
    completed_topics = Column(JSON, default=list)
    remaining_topics = Column(JSON, default=list)
    target_score = Column(Float, default=75.0)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    tasks = relationship("StudyTask", back_populates="plan", cascade="all, delete-orphan")
    document = relationship("Document")


class StudyTask(Base):
    __tablename__ = "study_tasks"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    plan_id = Column(Integer, ForeignKey("study_plans.id", ondelete="CASCADE"), nullable=False)
    subject = Column(String(100), nullable=False)
    topic = Column(String(255), nullable=False)
    task_type = Column(String(50), default="Study")
    task_date = Column(String(10), nullable=False)
    start_time = Column(String(5), default="18:00")
    duration_minutes = Column(Integer, default=60)
    status = Column(String(30), default="pending")
    difficulty = Column(String(30), default="Medium")
    source_document_id = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    plan = relationship("StudyPlan", back_populates="tasks")
    source_document = relationship("Document")


class TimetableSession(Base):
    __tablename__ = "timetable_sessions"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    subject = Column(String(100), nullable=False)
    session_date = Column(String(10), nullable=False)
    start_time = Column(String(5), nullable=False)
    end_time = Column(String(5), nullable=False)
    session_type = Column(String(50), default="Study")
    status = Column(String(30), default="pending")
    color = Column(String(20), default="#3366ff")
    plan_task_id = Column(Integer, ForeignKey("study_tasks.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    plan_task = relationship("StudyTask")
