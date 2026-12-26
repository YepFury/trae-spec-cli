import { request, parseFilename, downloadBlob } from './client'
import type { PageResult } from '@/types/api'
import type {
  AccessLogItem,
  AttemptView,
  ChatMessage,
  ChatSession,
  ChatSessionDetail,
  DocumentItem,
  ExamResult,
  LearningDocument,
  ModelConfigItem,
  NoteData,
  PaperDetail,
  PaperItem,
  ProgressOverview,
  PublicContext,
  ReportItem,
} from '@/types/models'

// ---- auth ----
export interface LoginResult {
  token: string
  expires_at: string
  role: 'admin'
}
export const login = (username: string, password: string) =>
  request<LoginResult>('/auth/login', { method: 'POST', body: { username, password }, skipAuth: true })
export const me = () => request<{ username: string; role: 'admin'; expires_at: string | null }>('/auth/me')
export const logout = () => request<void>('/auth/logout', { method: 'POST' })

// ---- public ----
export const getContext = () => request<PublicContext>('/public/context')
export const consent = (notice_version: string) =>
  request<{ consented_at: string }>('/public/consent', { method: 'POST', body: { notice_version } })
export const visit = (path: string) =>
  request<void>('/public/visit', { method: 'POST', body: { path } }).catch(() => undefined)

// ---- learning ----
export const learningDocuments = () => request<LearningDocument[]>('/learning/documents')
export const learningChunk = (docId: string, chunkId: string) =>
  request<{ id: string; content: string; page_or_section: string | null }>(
    `/learning/documents/${docId}/chunks/${chunkId}`,
  )

// ---- chat ----
export const createSession = (payload: { selected_document_id?: string | null; api_enabled?: boolean }) =>
  request<ChatSession>('/chat/sessions', { method: 'POST', body: payload })
export const listSessions = (page = 1, page_size = 20) =>
  request<PageResult<ChatSession>>('/chat/sessions', { query: { page, page_size } })
export const getSession = (id: string) => request<ChatSessionDetail>(`/chat/sessions/${id}`)
export const patchSession = (id: string, payload: { api_enabled?: boolean; selected_document_id?: string }) =>
  request<ChatSession>(`/chat/sessions/${id}`, { method: 'PATCH', body: payload })
export const sendMessage = (sessionId: string, question: string, selected_document_id?: string) =>
  request<{
    message_id: string
    answer: string
    citations: ChatMessage['citations']
    confidence: number
    versions: ChatMessage['versions']
    fallback_used: boolean
    draft_flag: boolean
  }>(`/chat/sessions/${sessionId}/messages`, {
    method: 'POST',
    body: { question, selected_document_id },
  })
export const feedbackMessage = (messageId: string, payload: { field_name: string; reason?: string; corrected_value?: string }) =>
  request<{ id: number }>(`/chat/messages/${messageId}/feedback`, { method: 'POST', body: payload })

// ---- documents ----
export const uploadDocument = (file: File) => {
  const fd = new FormData()
  fd.append('file', file)
  return request<DocumentItem>('/documents', { method: 'POST', body: fd })
}
export const listDocuments = (page = 1, page_size = 20) =>
  request<PageResult<DocumentItem>>('/documents', { query: { page, page_size } })
export const getDocument = (id: string) => request<DocumentItem>(`/documents/${id}`)
export const retryDocument = (id: string) => request<DocumentItem>(`/documents/${id}/retry`, { method: 'POST' })
export const deleteDocument = (id: string) => request<void>(`/documents/${id}`, { method: 'DELETE' })
export const getNote = (docId: string) => request<NoteData>(`/documents/${docId}/note`)
export const putNote = (docId: string, content: string) =>
  request<NoteData>(`/documents/${docId}/note`, { method: 'PUT', body: { content } })
export const deleteNote = (docId: string) => request<void>(`/documents/${docId}/note`, { method: 'DELETE' })

// ---- papers ----
export const listPapers = (page = 1, page_size = 20) =>
  request<PageResult<PaperItem>>('/papers', { query: { page, page_size } })
export const createPaper = (payload: { document_ids: string[]; question_count: number; type_counts?: Record<string, number> }) =>
  request<PaperItem>('/papers', { method: 'POST', body: payload })
export const getPaper = (id: string) => request<PaperDetail>(`/papers/${id}`)
export const regeneratePaper = (id: string) => request<PaperItem>(`/papers/${id}/regenerate`, { method: 'POST' })
export const startAttempt = (paperId: string) => request<AttemptView>(`/papers/${paperId}/attempts`, { method: 'POST' })

// ---- exams ----
export const getAttempt = (attemptId: string) => request<AttemptView>(`/attempts/${attemptId}`)
export const submitAttempt = (attemptId: string, answers: Array<{ question_id: string; user_answer: string | null }>) =>
  request<{ attempt_id: string; status: string }>(`/attempts/${attemptId}/submit`, { method: 'POST', body: { answers } })
export const abandonAttempt = (attemptId: string) =>
  request<{ attempt_id: string; status: string; score: number; abandoned: boolean }>(`/attempts/${attemptId}/abandon`, { method: 'POST' })
export const regradeAttempt = (attemptId: string) => request<{ status: string }>(`/attempts/${attemptId}/regrade`, { method: 'POST' })
export const getResult = (attemptId: string) => request<ExamResult>(`/attempts/${attemptId}/result`)
export const feedbackAnswer = (
  attemptId: string,
  questionId: string,
  payload: { field_name: string; reason?: string; corrected_value?: string },
) =>
  request<{ id: number }>(`/attempts/${attemptId}/questions/${questionId}/feedback`, {
    method: 'POST',
    body: payload,
  })

// ---- progress ----
export const getProgressOverview = () => request<ProgressOverview>('/progress/overview')

// ---- reports ----
export const listReports = (page = 1, page_size = 20) =>
  request<PageResult<ReportItem>>('/reports', { query: { page, page_size } })
export const createReport = (date_from: string, date_to: string) =>
  request<ReportItem>('/reports', { method: 'POST', body: { date_from, date_to } })
export const getReport = (id: string) => request<ReportItem>(`/reports/${id}`)
export const retryReport = (id: string) => request<ReportItem>(`/reports/${id}/retry`, { method: 'POST' })
export async function downloadReport(reportId: string, format: 'md' | 'pdf'): Promise<void> {
  const blob = await request<Blob>(`/reports/${reportId}/download`, {
    query: { format },
    responseType: 'blob',
  })
  downloadBlob(blob, `学习报告_${reportId}.${format}`)
}
export async function previewReport(reportId: string, format: 'md' | 'pdf'): Promise<void> {
  const blob = await request<Blob>(`/reports/${reportId}/preview`, {
    query: { format },
    responseType: 'blob',
  })
  const url = URL.createObjectURL(blob)
  window.open(url, '_blank')
  setTimeout(() => URL.revokeObjectURL(url), 60000)
}

// ---- access logs / model config ----
export const listAccessLogs = (params: { date_from?: string; date_to?: string; mode?: string; page?: number; page_size?: number }) =>
  request<PageResult<AccessLogItem>>('/access-logs', { query: params })
export const listModelConfigs = () => request<ModelConfigItem[]>('/model-configs')
export const createModelConfig = (payload: Record<string, unknown>) =>
  request<ModelConfigItem>('/model-configs', { method: 'POST', body: payload })
export const updateModelConfig = (id: string, payload: Record<string, unknown>) =>
  request<ModelConfigItem>(`/model-configs/${id}`, { method: 'PUT', body: payload })
export const testModelConfig = (id: string) =>
  request<{ ok: boolean; latency_ms: number; error_code?: string | null }>(`/model-configs/${id}/test`, { method: 'POST' })
export const activateModelConfig = (id: string) =>
  request<ModelConfigItem>(`/model-configs/${id}/activate`, { method: 'POST' })
export const deactivateModelConfig = (id: string) =>
  request<ModelConfigItem>(`/model-configs/${id}/deactivate`, { method: 'POST' })

// ---- export ----
export const EXPORT_KEYS = ['documents', 'notes', 'assessments', 'reports', 'chats', 'access_logs', 'ai_logs'] as const
export const EXPORT_DEFAULT = ['documents', 'notes', 'assessments', 'reports'] as const
export async function exportMyData(include: string[]): Promise<void> {
  const blob = await request<Blob>('/export/my-data', {
    query: { include: include.join(',') },
    responseType: 'blob',
  })
  downloadBlob(blob, `学习助手数据导出.zip`)
}

export { parseFilename }
