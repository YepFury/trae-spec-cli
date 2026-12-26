from __future__ import annotations

from datetime import date
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------- auth / public ----------


class LoginRequest(StrictModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class ConsentRequest(StrictModel):
    notice_version: str = Field(min_length=1, max_length=64)


class VisitRequest(StrictModel):
    path: str = Field(min_length=1, max_length=512)


# ---------- chat ----------


class ChatSessionCreate(StrictModel):
    selected_document_id: str | None = None
    api_enabled: bool = False


class ChatSessionPatch(StrictModel):
    api_enabled: bool | None = None
    selected_document_id: str | None = None


class ChatMessageCreate(StrictModel):
    question: str = Field(min_length=1, max_length=2000)
    selected_document_id: str | None = None

    @field_validator("question")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("question must not be blank")
        return v


class FeedbackCreate(StrictModel):
    field_name: str = Field(min_length=1, max_length=64)
    reason: str | None = Field(default=None, max_length=2000)
    corrected_value: str | None = Field(default=None, max_length=4000)


# ---------- documents ==========


class DocumentOut(StrictModel):
    id: str
    file_name: str
    file_type: str
    size_bytes: int | None = None
    page_count: int | None = None
    status: str = "parsing"
    fail_code: str | None = None
    fail_reason: str | None = None
    chunk_count: int = 0
    created_at: str | None = None
    deleted_at: str | None = None


# ---------- papers / exams ----------


class TypeCounts(StrictModel):
    single_choice: int = Field(default=0, ge=0)
    true_false: int = Field(default=0, ge=0)
    short_answer: int = Field(default=0, ge=0)


class PaperCreate(StrictModel):
    document_ids: list[str] = Field(min_length=1)
    question_count: int = Field(ge=1, le=50)
    type_counts: TypeCounts | None = None

    @model_validator(mode="after")
    def _check_counts(self) -> "PaperCreate":
        if len(set(self.document_ids)) != len(self.document_ids):
            raise ValueError("document_ids must be unique")
        if self.type_counts is not None:
            total = (
                self.type_counts.single_choice
                + self.type_counts.true_false
                + self.type_counts.short_answer
            )
            if total != self.question_count:
                raise ValueError("type_counts sum must equal question_count")
        return self


class AnswerItem(StrictModel):
    question_id: str
    user_answer: str | None = None


class AttemptSubmit(StrictModel):
    answers: list[AnswerItem] = Field(default_factory=list)


# ---------- notes ----------


class NoteUpsert(StrictModel):
    content: str = Field(default="", max_length=200_000)


# ---------- reports ----------


class ReportCreate(StrictModel):
    date_from: str
    date_to: str

    @field_validator("date_from", "date_to")
    @classmethod
    def _check_date(cls, v: str) -> str:
        date.fromisoformat(v)
        return v

    @model_validator(mode="after")
    def _check_range(self) -> "ReportCreate":
        if self.date_from > self.date_to:
            raise ValueError("date_from must not be after date_to")
        return self


# ---------- model config ----------


class ModelConfigCreate(StrictModel):
    provider: str = Field(min_length=1, max_length=64)
    region: Literal["local", "domestic", "overseas"] = "domestic"
    base_url: str = Field(min_length=1, max_length=512)
    model_name: str = Field(min_length=1, max_length=128)
    api_key: str = Field(min_length=1, max_length=512)
    timeout_s: int = Field(default=30, ge=1, le=600)


class ModelConfigUpdate(StrictModel):
    provider: str | None = Field(default=None, min_length=1, max_length=64)
    region: Literal["local", "domestic", "overseas"] | None = None
    base_url: str | None = Field(default=None, min_length=1, max_length=512)
    model_name: str | None = Field(default=None, min_length=1, max_length=128)
    api_key: str | None = Field(default=None, min_length=1, max_length=512)
    timeout_s: int | None = Field(default=None, ge=1, le=600)


class AiLogOut(StrictModel):
    id: int
    task_type: str
    model_version: str
    prompt_version: str
    knowledge_version: str | None = None
    rule_version: str
    latency_ms: int | None = None
    token_usage: dict[str, Any] | None = None
    fallback_used: bool
    status: str
    error_code: str | None = None
    created_at: str | None = None


# ---------- response models (OpenAPI contract) ----------


class ApiModel(BaseModel):
    """Permissive response base: required fields are validated, extra fields preserved."""

    model_config = ConfigDict(extra="allow")


class AnyObject(ApiModel):
    pass


class LoginResponse(ApiModel):
    token: str
    expires_at: str
    role: str


class MeResponse(ApiModel):
    username: str | None = None
    role: str
    expires_at: str | None = None


class ConsentResponse(ApiModel):
    consented_at: str | None = None


class FeedbackResponse(ApiModel):
    id: int
    target_type: str
    target_id: str


T = TypeVar("T")


class PageResponse(ApiModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class ExportResponse(ApiModel):
    detail: str | None = None


class LearningDocumentResponse(ApiModel):
    id: str
    file_name: str
    file_type: str


class ChunkResponse(ApiModel):
    id: str
    document_id: str
    content: str
    page_or_section: str | None = None
    chunk_index: int | None = None


class PrivacyInfo(ApiModel):
    notice_version: str
    consent_required: bool
    notice_text: str


class PublicContextResponse(ApiModel):
    mode: str
    privacy: PrivacyInfo
    admin_login_enabled: bool


class DocumentResponse(ApiModel):
    id: str
    file_name: str
    file_type: str
    size_bytes: int | None = None
    page_count: int | None = None
    status: str
    fail_code: str | None = None
    fail_reason: str | None = None
    chunk_count: int = 0
    created_at: str | None = None
    deleted_at: str | None = None


class NoteResponse(ApiModel):
    document_id: str
    content: str
    updated_at: str | None = None
    save_status: str | None = None


class CitationModel(ApiModel):
    chunk_id: str | None = None
    document_id: str | None = None
    document_name: str | None = None
    page_or_section: str | None = None
    chunk_index: int | None = None
    excerpt: str | None = None


class VersionsModel(ApiModel):
    model_version: str | None = None
    prompt_version: str | None = None
    knowledge_version: str | None = None
    rule_version: str | None = None


class ChatSessionResponse(ApiModel):
    id: str
    role: str | None = None
    selected_document_id: str | None = None
    selected_document_name: str | None = None
    source_deleted: bool = False
    api_enabled: bool = False
    message_count: int = 0
    created_at: str | None = None
    updated_at: str | None = None


class ChatMessageResponse(ApiModel):
    id: str
    session_id: str | None = None
    question: str
    answer: str | None = None
    citations: list[CitationModel] = Field(default_factory=list)
    confidence: float | None = None
    versions: VersionsModel | None = None
    fallback_used: bool = False
    draft_flag: bool = False
    ai_log_id: int | None = None
    created_at: str | None = None


class ChatSessionDetailResponse(ChatSessionResponse):
    messages: list[ChatMessageResponse] = Field(default_factory=list)


class ChatSendResponse(ApiModel):
    message_id: str
    answer: str
    citations: list[CitationModel] = Field(default_factory=list)
    confidence: float
    versions: VersionsModel
    fallback_used: bool
    draft_flag: bool


class PaperQuestionResponse(ApiModel):
    id: str
    paper_id: str | None = None
    order_index: int
    type: str
    difficulty: str
    content: str
    options: list[dict[str, Any]] | None = None
    knowledge_points: list[str] = Field(default_factory=list)
    standard_answer: str | None = None
    scoring_points: list[dict[str, Any]] | None = None
    saved_answer: str | None = None


class PaperDocumentRef(ApiModel):
    document_id: str
    file_name: str
    source_deleted: bool = False


class PaperResponse(ApiModel):
    id: str
    status: str
    requested_question_count: int
    requested_type_counts: dict[str, Any]
    question_count: int | None = None
    score: float | None = None
    fail_code: str | None = None
    fail_reason: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    document_count: int | None = None


class PaperDetailResponse(PaperResponse):
    documents: list[PaperDocumentRef] = Field(default_factory=list)
    questions: list[PaperQuestionResponse] = Field(default_factory=list)


class AttemptViewResponse(ApiModel):
    id: str
    paper_id: str
    paper_status: str | None = None
    status: str
    started_at: str | None = None
    submitted_at: str | None = None
    duration_ms: int | None = None
    timeout_flag: bool = False
    abandoned: bool = False
    score: float | None = None
    questions: list[PaperQuestionResponse] = Field(default_factory=list)


class AttemptActionResponse(ApiModel):
    attempt_id: str
    status: str
    score: float | None = None
    abandoned: bool | None = None


class QuestionResultResponse(PaperQuestionResponse):
    user_answer: str | None = None
    is_correct: bool | None = None
    score: float | None = None
    max_score: float | None = None
    ai_comment: dict[str, Any] | None = None


class AttemptHistoryResponse(ApiModel):
    id: str
    status: str
    score: float | None = None
    abandoned: bool = False
    timeout_flag: bool = False
    duration_ms: int | None = None
    submitted_at: str | None = None
    created_at: str | None = None


class ExamResultResponse(ApiModel):
    attempt_id: str
    paper_id: str
    score: float
    correct_count: int
    wrong_count: int
    duration_ms: int
    abandoned: bool
    timeout_flag: bool
    questions: list[QuestionResultResponse] = Field(default_factory=list)
    history: list[AttemptHistoryResponse] = Field(default_factory=list)


class ProgressCards(ApiModel):
    documents_total: int
    mastered_documents: int
    learning_count: int
    average_score: float | None = None
    weak_points_count: int


class KnowledgePointResponse(ApiModel):
    name: str
    normalized_name: str
    mastery: float
    level: str
    assessed: bool
    document_names: list[str] = Field(default_factory=list)


class WeakPointResponse(ApiModel):
    name: str
    normalized_name: str
    document_names: list[str] = Field(default_factory=list)
    mastery: float
    advice: str


class ProgressDocumentResponse(ApiModel):
    id: str
    file_name: str
    status: str
    chunk_count: int
    created_at: str | None = None


class ProgressOverviewResponse(ApiModel):
    cards: ProgressCards
    knowledge_points: list[KnowledgePointResponse] = Field(default_factory=list)
    weak_points: list[WeakPointResponse] = Field(default_factory=list)
    documents: list[ProgressDocumentResponse] = Field(default_factory=list)


class ReportResponse(ApiModel):
    id: str
    date_from: str
    date_to: str
    version: int
    status: str
    summary_json: dict[str, Any] | None = None
    has_md: bool = False
    has_pdf: bool = False
    fail_code: str | None = None
    fail_reason: str | None = None
    created_at: str | None = None
    completed_at: str | None = None
    title: str


class AccessLogResponse(ApiModel):
    id: int
    ip_masked: str
    access_time: str | None = None
    path: str
    mode: str
    user_agent_hash: str | None = None
    session_tag: str | None = None


class ModelConfigResponse(ApiModel):
    id: str
    provider: str
    region: str
    base_url: str
    model_name: str
    timeout_s: int
    enabled: bool
    connectivity_status: str
    connectivity_checked_at: str | None = None
    is_active: bool
    has_api_key: bool
    created_at: str | None = None
    updated_at: str | None = None


class ModelTestResponse(ApiModel):
    ok: bool
    latency_ms: int = 0
    error_code: str | None = None


class AiLogResponse(ApiModel):
    id: int
    task_type: str
    input_ref: str | None = None
    output_ref: str | None = None
    model_version: str
    prompt_version: str
    knowledge_version: str | None = None
    rule_version: str
    latency_ms: int | None = None
    token_usage: dict[str, Any] | None = None
    fallback_used: bool
    status: str
    error_code: str | None = None
    created_at: str | None = None


class AuditLogResponse(ApiModel):
    id: int
    event_type: str
    actor: str
    target: str | None = None
    detail: dict[str, Any] | None = None
    request_id: str | None = None
    created_at: str | None = None
