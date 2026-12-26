from __future__ import annotations

from enum import Enum


class DocumentStatus(str, Enum):
    PARSING = "parsing"
    COMPLETED = "completed"
    FAILED = "failed"


class PaperStatus(str, Enum):
    GENERATING = "generating"
    GENERATED = "generated"
    GENERATION_FAILED = "generation_failed"
    IN_PROGRESS = "in_progress"
    GRADING = "grading"
    COMPLETED = "completed"


class AttemptStatus(str, Enum):
    IN_PROGRESS = "in_progress"
    GRADING = "grading"
    GRADING_FAILED = "grading_failed"
    COMPLETED = "completed"


class QuestionType(str, Enum):
    SINGLE_CHOICE = "single_choice"
    TRUE_FALSE = "true_false"
    SHORT_ANSWER = "short_answer"


class Difficulty(str, Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class Role(str, Enum):
    GUEST = "guest"
    ADMIN = "admin"


class KnowledgeSource(str, Enum):
    EXTRACT = "extract"
    QUESTION = "question"


class ReportStatus(str, Enum):
    GENERATING = "generating"
    GENERATED = "generated"
    GENERATION_FAILED = "generation_failed"


class TaskType(str, Enum):
    PARSE_DOCUMENT = "parse_document"
    EXTRACT_KNOWLEDGE = "extract_knowledge"
    GENERATE_PAPER = "generate_paper"
    GRADE_ATTEMPT = "grade_attempt"
    GENERATE_REPORT = "generate_report"
    CLEANUP_LOGS = "cleanup_logs"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ModelRegion(str, Enum):
    LOCAL = "local"
    DOMESTIC = "domestic"
    OVERSEAS = "overseas"


class ConnectivityStatus(str, Enum):
    UNKNOWN = "unknown"
    OK = "ok"
    FAILED = "failed"


class FeedbackTarget(str, Enum):
    CHAT_MESSAGE = "chat_message"
    QUESTION_ANSWER = "question_answer"


class AiLogTaskType(str, Enum):
    CHAT = "chat"
    KNOWLEDGE_EXTRACT = "knowledge_extract"
    PAPER_GENERATE = "paper_generate"
    GRADING = "grading"
    REPORT_GENERATE = "report_generate"
    EMBEDDING = "embedding"


class AiLogStatus(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"


class ErrorCode(str, Enum):
    AUTH_INVALID_CREDENTIALS = "AUTH_INVALID_CREDENTIALS"
    AUTH_SESSION_EXPIRED = "AUTH_SESSION_EXPIRED"
    AUTH_FORBIDDEN = "AUTH_FORBIDDEN"
    GUEST_API_FORBIDDEN = "GUEST_API_FORBIDDEN"
    CONSENT_REQUIRED = "CONSENT_REQUIRED"
    OVERSEAS_MODEL_BLOCKED = "OVERSEAS_MODEL_BLOCKED"
    DOCUMENT_REQUIRED = "DOCUMENT_REQUIRED"
    DOCUMENT_NOT_READY = "DOCUMENT_NOT_READY"
    SESSION_DOCUMENT_LOCKED = "SESSION_DOCUMENT_LOCKED"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    FILE_TYPE_NOT_ALLOWED = "FILE_TYPE_NOT_ALLOWED"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    FILE_EMPTY = "FILE_EMPTY"
    MULTI_FILE_NOT_ALLOWED = "MULTI_FILE_NOT_ALLOWED"
    PAGE_LIMIT_EXCEEDED = "PAGE_LIMIT_EXCEEDED"
    NO_LEARNING_DATA = "NO_LEARNING_DATA"
    INVALID_STATE = "INVALID_STATE"
    MODEL_NOT_VERIFIED = "MODEL_NOT_VERIFIED"
    PROMPT_INJECTION_BLOCKED = "PROMPT_INJECTION_BLOCKED"
    AI_SERVICE_UNAVAILABLE = "AI_SERVICE_UNAVAILABLE"
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
    SESSION_NOT_FOUND = "SESSION_NOT_FOUND"
    INTERNAL_ERROR = "INTERNAL_ERROR"


ERROR_HTTP_MAP: dict[ErrorCode, int] = {
    ErrorCode.AUTH_INVALID_CREDENTIALS: 401,
    ErrorCode.AUTH_SESSION_EXPIRED: 401,
    ErrorCode.AUTH_FORBIDDEN: 403,
    ErrorCode.GUEST_API_FORBIDDEN: 403,
    ErrorCode.CONSENT_REQUIRED: 403,
    ErrorCode.OVERSEAS_MODEL_BLOCKED: 403,
    ErrorCode.DOCUMENT_REQUIRED: 422,
    ErrorCode.DOCUMENT_NOT_READY: 422,
    ErrorCode.SESSION_DOCUMENT_LOCKED: 409,
    ErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.FILE_TYPE_NOT_ALLOWED: 422,
    ErrorCode.FILE_TOO_LARGE: 413,
    ErrorCode.FILE_EMPTY: 422,
    ErrorCode.MULTI_FILE_NOT_ALLOWED: 422,
    ErrorCode.PAGE_LIMIT_EXCEEDED: 422,
    ErrorCode.NO_LEARNING_DATA: 422,
    ErrorCode.INVALID_STATE: 409,
    ErrorCode.MODEL_NOT_VERIFIED: 409,
    ErrorCode.PROMPT_INJECTION_BLOCKED: 422,
    ErrorCode.AI_SERVICE_UNAVAILABLE: 503,
    ErrorCode.RESOURCE_NOT_FOUND: 404,
    ErrorCode.SESSION_NOT_FOUND: 404,
    ErrorCode.INTERNAL_ERROR: 500,
}

ERROR_DEFAULT_MESSAGE: dict[ErrorCode, str] = {
    ErrorCode.AUTH_INVALID_CREDENTIALS: "账号或密码错误",
    ErrorCode.AUTH_SESSION_EXPIRED: "会话已过期，请重新登录",
    ErrorCode.AUTH_FORBIDDEN: "请先以管理员身份登录",
    ErrorCode.GUEST_API_FORBIDDEN: "访客仅支持已上传资料检索问答",
    ErrorCode.CONSENT_REQUIRED: "请阅读并同意隐私告知后使用",
    ErrorCode.OVERSEAS_MODEL_BLOCKED: "合规确认前仅允许境内或本地模型",
    ErrorCode.DOCUMENT_REQUIRED: "请选择一份资料",
    ErrorCode.DOCUMENT_NOT_READY: "请等待资料解析完成",
    ErrorCode.SESSION_DOCUMENT_LOCKED: "已切换资料，请新建对话",
    ErrorCode.VALIDATION_ERROR: "参数校验失败",
    ErrorCode.FILE_TYPE_NOT_ALLOWED: "仅支持 PDF/PPT/Markdown",
    ErrorCode.FILE_TOO_LARGE: "文件超过 50MB 上限",
    ErrorCode.FILE_EMPTY: "文件内容为空",
    ErrorCode.MULTI_FILE_NOT_ALLOWED: "仅支持单文件上传",
    ErrorCode.PAGE_LIMIT_EXCEEDED: "文件超过 300 页上限",
    ErrorCode.NO_LEARNING_DATA: "该时间段暂无学习记录，请调整日期范围",
    ErrorCode.INVALID_STATE: "当前状态不允许该操作",
    ErrorCode.MODEL_NOT_VERIFIED: "请先完成连通性测试",
    ErrorCode.PROMPT_INJECTION_BLOCKED: "无法处理该请求，请就学习资料提问",
    ErrorCode.AI_SERVICE_UNAVAILABLE: "模型暂不可用，请稍后重试",
    ErrorCode.RESOURCE_NOT_FOUND: "资源不存在或已删除",
    ErrorCode.SESSION_NOT_FOUND: "会话不存在",
    ErrorCode.INTERNAL_ERROR: "系统异常，请稍后重试",
}
