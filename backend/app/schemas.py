from pydantic import BaseModel, Field, field_validator, model_validator
from typing import List, Optional, Dict, Any, Literal
from datetime import datetime

# Settings Schemas
class SettingsBase(BaseModel):
    student_name: str = "Student"
    target_class: str = "Class 10"
    favorite_subject: str = "Science"
    default_response_style: str = "detailed"
    education_level: str = "School"
    university: str = ""
    scheme: str = ""
    branch: str = "General"
    academic_year: str = ""
    semester: str = ""
    subjects: List[str] = Field(default_factory=list)

class SettingsResponse(SettingsBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

# Document Schemas
class DocumentResponse(BaseModel):
    id: int
    filename: str
    file_size: int
    page_count: int
    chunk_count: int
    subject: str
    class_grade: str
    uploaded_at: datetime

    class Config:
        from_attributes = True

class DocumentChunkResponse(BaseModel):
    id: int
    chunk_index: int
    page_number: int
    content: str

    class Config:
        from_attributes = True

# Chat Schemas
class MessageSource(BaseModel):
    document: str
    page: int
    snippet: str

class ChatMessageCreate(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    conversation_id: Optional[int] = None
    document_id: Optional[int] = None
    document_ids: List[int] = Field(default_factory=list, max_length=10)
    subject: Optional[str] = None
    class_grade: Optional[str] = None
    response_style: Optional[str] = "detailed" # simple, detailed, 2-mark, 5-mark, 10-mark, point-wise, examples
    education_level: Optional[str] = None
    university: Optional[str] = None
    scheme: Optional[str] = None
    branch: Optional[str] = None
    academic_year: Optional[str] = None
    semester: Optional[str] = None

class ConversationContextUpdate(BaseModel):
    subject: Optional[str] = None
    class_grade: Optional[str] = None
    response_style: Optional[str] = None
    education_level: Optional[str] = None
    university: Optional[str] = None
    scheme: Optional[str] = None
    branch: Optional[str] = None
    academic_year: Optional[str] = None
    semester: Optional[str] = None

class ConversationDocumentsUpdate(ConversationContextUpdate):
    document_ids: List[int] = Field(default_factory=list, max_length=10)

class ChatMessageResponse(BaseModel):
    id: int
    conversation_id: int
    sender: str
    content: str
    response_style: Optional[str] = None
    sources: Optional[List[Dict[str, Any]]] = None
    created_at: datetime

    class Config:
        from_attributes = True

class ChatConversationResponse(BaseModel):
    id: int
    title: str
    document_id: Optional[int] = None
    subject: str
    class_grade: str
    response_style: str
    created_at: datetime
    updated_at: datetime
    messages: Optional[List[ChatMessageResponse]] = []

    class Config:
        from_attributes = True

# Quiz Schemas
class QuizCreateRequest(BaseModel):
    title: Optional[str] = None
    subject: str = "Study Material"
    class_grade: str = "Any Level"
    topic: str = ""
    difficulty: str = "Medium" # Easy, Medium, Hard
    question_count: int = Field(default=5, ge=1, le=30)
    document_id: Optional[int] = None
    document_ids: List[int] = Field(default_factory=list)
    education_level: str = "School"
    university: str = ""
    scheme: str = ""
    branch: str = "General"
    academic_year: str = ""
    semester: str = ""
    question_type: str = "mcq"

class QuizQuestionResponse(BaseModel):
    id: int
    question_text: str
    question_type: str
    options: Optional[List[str]] = None
    marks: int = 1

    class Config:
        from_attributes = True

class QuizDetailResponse(BaseModel):
    id: int
    title: str
    subject: str
    class_grade: str
    topic: str
    difficulty: str
    question_count: int
    document_id: Optional[int] = None
    created_at: datetime
    questions: List[QuizQuestionResponse]

    class Config:
        from_attributes = True

class QuizSubmitAnswer(BaseModel):
    question_id: int
    answer: str

class QuizSubmitRequest(BaseModel):
    answers: List[QuizSubmitAnswer]

class QuestionEvaluation(BaseModel):
    question_id: int
    question_text: str
    user_answer: str
    correct_answer: str
    is_correct: bool
    explanation: str
    marks_awarded: float
    total_marks: float

class QuizAttemptResultResponse(BaseModel):
    id: int
    quiz_id: int
    score: float
    total_marks: int
    percentage: float
    completed_at: datetime
    evaluations: List[QuestionEvaluation]

    class Config:
        from_attributes = True

# Dashboard Stats Schema
class DashboardStatsResponse(BaseModel):
    total_documents: int
    total_questions_asked: int
    total_quizzes_completed: int
    recent_conversations: List[ChatConversationResponse]
    recent_quiz_results: List[Any]
    current_settings: SettingsBase
    gemini_status: Dict[str, Any]


class ExaminationSourceQuestion(BaseModel):
    question_text: str = Field(min_length=1, max_length=5000)
    question_type: Literal["mcq", "short_answer", "long_answer"]
    options: Optional[List[str]] = Field(default=None, max_length=8)
    correct_answer: Optional[str] = Field(default=None, max_length=5000)
    explanation: Optional[str] = Field(default=None, max_length=10000)
    marking_guide: Optional[str] = Field(default=None, max_length=10000)
    marks: Optional[float] = Field(default=None, gt=0, le=100)
    answer_source: Literal["paper", "ai_estimate"] = "ai_estimate"


class ExaminationCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    subject: str = Field(min_length=1, max_length=100)
    topic: str = Field(default="", max_length=500)
    question_count: int = Field(ge=1, le=60)
    duration_minutes: int = Field(ge=1, le=240)
    question_types: List[Literal["mcq", "short_answer", "long_answer"]] = Field(min_length=1, max_length=3)
    difficulty: Literal["Easy", "Medium", "Hard", "Mixed"]
    marks_per_question: Optional[float] = Field(default=None, gt=0, le=100)
    negative_marking: float = Field(default=0, ge=0, le=100)
    source_mode: Literal["ai_only", "paper_only", "similar", "mix"] = "ai_only"
    source_document_ids: List[int] = Field(default_factory=list, max_length=10)
    source_labels: List[str] = Field(default_factory=list, max_length=10)
    source_questions: List[ExaminationSourceQuestion] = Field(default_factory=list, max_length=100)
    practice_mode: bool = False

    @field_validator("title", "subject")
    @classmethod
    def reject_blank_values(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field must not be blank.")
        return normalized

    @model_validator(mode="after")
    def validate_exam_configuration(self):
        if len(set(self.question_types)) != len(self.question_types):
            raise ValueError("Question types must be unique.")
        if self.question_count < len(self.question_types):
            raise ValueError("The question count must be at least the number of selected question types.")
        if self.negative_marking and "mcq" not in self.question_types:
            raise ValueError("Negative marking can only be used when MCQs are included.")
        return self


class ExaminationAnswerInput(BaseModel):
    question_id: int = Field(ge=1)
    answer: str = Field(default="", max_length=10000)


class ExaminationProgressRequest(BaseModel):
    answers: List[ExaminationAnswerInput] = Field(default_factory=list, max_length=60)
    visited_question_ids: List[int] = Field(default_factory=list, max_length=60)
    review_question_ids: List[int] = Field(default_factory=list, max_length=60)
