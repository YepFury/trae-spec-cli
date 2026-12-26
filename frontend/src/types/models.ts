import type { Citation, Versions } from './api'
import type {
  AttemptStatus,
  Difficulty,
  DocumentStatus,
  KnowledgeLevel,
  ModelRegion,
  PaperStatus,
  QuestionType,
  ReportStatus,
  Role,
} from './enums'

export interface PublicContext {
  mode: Role
  privacy: { notice_version: string; consent_required: boolean; notice_text: string }
  admin_login_enabled: boolean
}

export interface LearningDocument {
  id: string
  file_name: string
  file_type: string
}

export interface ChatSession {
  id: string
  role?: Role
  selected_document_id: string | null
  selected_document_name: string | null
  source_deleted: boolean
  api_enabled: boolean
  message_count: number
  created_at: string | null
  updated_at?: string | null
}

export interface ChatMessage {
  id: string
  session_id?: string
  question: string
  answer: string | null
  citations: Citation[]
  confidence: number | null
  versions?: Versions
  fallback_used?: boolean
  draft_flag?: boolean
  ai_log_id?: number | null
  created_at: string | null
}

export interface ChatSessionDetail extends ChatSession {
  messages: ChatMessage[]
}

export interface DocumentItem {
  id: string
  file_name: string
  file_type: string
  size_bytes: number | null
  page_count: number | null
  status: DocumentStatus
  fail_code: string | null
  fail_reason: string | null
  chunk_count: number
  created_at: string | null
}

export interface PaperItem {
  id: string
  status: PaperStatus
  requested_question_count: number
  requested_type_counts: Record<string, number>
  question_count: number | null
  score: number | null
  fail_code: string | null
  fail_reason: string | null
  created_at: string | null
  document_count: number | null
}

export interface PaperQuestion {
  id: string
  order_index: number
  type: QuestionType
  difficulty: Difficulty
  content: string
  options: Array<{ key: string; text: string }> | null
  knowledge_points: string[]
  standard_answer?: string
  scoring_points?: Array<{ point: string; weight: number }> | null
}

export interface PaperDetail extends PaperItem {
  documents: Array<{ document_id: string; file_name: string; source_deleted: boolean }>
  questions: PaperQuestion[]
}

export interface AttemptView {
  id: string
  paper_id: string
  status: AttemptStatus
  started_at: string | null
  submitted_at: string | null
  duration_ms: number | null
  timeout_flag: boolean
  abandoned: boolean
  score: number | null
  questions: PaperQuestion[]
}

export interface AiComment {
  score: number
  max_score: number
  correct_points: string[]
  weak_points: string[]
  improvement: string
  point_hits: Array<{ point: string; hit: boolean }>
  review_required?: boolean
}

export interface QuestionResult extends PaperQuestion {
  standard_answer: string
  user_answer: string | null
  is_correct: boolean | null
  score: number | null
  max_score: number
  ai_comment: AiComment | null
}

export interface ExamResult {
  attempt_id: string
  paper_id: string
  score: number
  correct_count: number
  wrong_count: number
  duration_ms: number
  abandoned: boolean
  timeout_flag: boolean
  questions: QuestionResult[]
  history: Array<{
    id: string
    status: AttemptStatus
    score: number | null
    abandoned: boolean
    timeout_flag: boolean
    duration_ms: number | null
    submitted_at: string | null
    created_at: string | null
  }>
}

export interface KnowledgePointView {
  name: string
  normalized_name: string
  mastery: number
  level: KnowledgeLevel
  assessed: boolean
  document_names: string[]
}

export interface WeakPointView {
  name: string
  normalized_name: string
  document_names: string[]
  mastery: number
  advice: string
}

export interface ProgressOverview {
  cards: {
    documents_total: number
    mastered_documents: number
    learning_count: number
    average_score: number | null
    weak_points_count: number
  }
  knowledge_points: KnowledgePointView[]
  weak_points: WeakPointView[]
  documents: Array<{ id: string; file_name: string; status: DocumentStatus; chunk_count: number; created_at: string | null }>
}

export interface NoteData {
  document_id: string
  content: string
  updated_at: string | null
  save_status?: 'saved'
}

export interface ReportItem {
  id: string
  date_from: string
  date_to: string
  version: number
  status: ReportStatus
  summary_json: Record<string, any> | null
  has_md: boolean
  has_pdf: boolean
  fail_code: string | null
  fail_reason: string | null
  created_at: string | null
  completed_at: string | null
  title: string
}

export interface AccessLogItem {
  id: number
  ip_masked: string
  access_time: string | null
  path: string
  mode: Role
  user_agent_hash: string | null
  session_tag: string | null
}

export interface ModelConfigItem {
  id: string
  provider: string
  region: ModelRegion
  base_url: string
  model_name: string
  timeout_s: number
  enabled: boolean
  connectivity_status: 'unknown' | 'ok' | 'failed'
  connectivity_checked_at: string | null
  is_active: boolean
  has_api_key: boolean
}
