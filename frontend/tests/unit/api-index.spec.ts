import { beforeEach, describe, expect, it, vi } from 'vitest'

const clientMock = vi.hoisted(() => ({
  request: vi.fn(),
  downloadBlob: vi.fn(),
  parseFilename: vi.fn(() => 'x'),
}))

vi.mock('@/api/client', () => clientMock)

import * as api from '@/api'
import { STORAGE_KEYS, setSession } from '@/utils/storage'

describe('api module endpoints', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    clientMock.request.mockResolvedValue({})
    vi.stubGlobal('URL', {
      createObjectURL: vi.fn(() => 'blob:x'),
      revokeObjectURL: vi.fn(),
    })
    vi.stubGlobal('open', vi.fn())
  })

  it('auth and public endpoints call expected paths', async () => {
    await api.login('admin', 'pwd')
    expect(clientMock.request).toHaveBeenCalledWith('/auth/login', expect.objectContaining({ method: 'POST', skipAuth: true }))
    await api.me()
    await api.logout()
    await api.getContext()
    await api.consent('v1')
    await api.visit('/learning')
    expect(clientMock.request).toHaveBeenCalledWith('/public/visit', expect.anything())
  })

  it('learning and chat endpoints', async () => {
    setSession(STORAGE_KEYS.token, 't')
    await api.learningDocuments()
    await api.learningChunk('d1', 'c1')
    await api.createSession({ selected_document_id: 'd1' })
    await api.listSessions(1, 20)
    await api.getSession('s1')
    await api.patchSession('s1', { api_enabled: true })
    await api.sendMessage('s1', 'hello', 'd1')
    await api.feedbackMessage('m1', { field_name: 'answer', reason: 'x' })
    expect(clientMock.request).toHaveBeenCalledWith('/chat/sessions/s1/messages', expect.objectContaining({ method: 'POST' }))
  })

  it('documents, papers, exams endpoints', async () => {
    await api.uploadDocument(new File(['# title'], 'a.md'))
    await api.listDocuments(1, 20)
    await api.getDocument('d1')
    await api.retryDocument('d1')
    await api.deleteDocument('d1')
    await api.getNote('d1')
    await api.putNote('d1', 'n')
    await api.deleteNote('d1')
    await api.listPapers(1, 20)
    await api.createPaper({ document_ids: ['d1'], question_count: 5 })
    await api.getPaper('p1')
    await api.regeneratePaper('p1')
    await api.startAttempt('p1')
    await api.getAttempt('a1')
    await api.submitAttempt('a1', [{ question_id: 'q1', user_answer: 'A' }])
    await api.abandonAttempt('a1')
    await api.regradeAttempt('a1')
    await api.getResult('a1')
    await api.feedbackAnswer('a1', 'q1', { field_name: 'ai_comment' })
    expect(clientMock.request).toHaveBeenCalledWith('/attempts/a1/regrade', expect.objectContaining({ method: 'POST' }))
  })

  it('progress, reports, access logs, model config and export endpoints', async () => {
    await api.getProgressOverview()
    await api.listReports(1, 20)
    await api.createReport('2026-01-01', '2026-01-01')
    await api.getReport('r1')
    await api.retryReport('r1')
    await api.downloadReport('r1', 'md')
    await api.downloadReport('r1', 'pdf')
    await api.previewReport('r1', 'md')
    await api.listAccessLogs({ page: 1 })
    await api.listModelConfigs()
    await api.createModelConfig({ provider: 'p' })
    await api.updateModelConfig('m1', { provider: 'p2' })
    await api.testModelConfig('m1')
    await api.activateModelConfig('m1')
    await api.deactivateModelConfig('m1')
    await api.exportMyData(['documents', 'notes'])
    expect(clientMock.downloadBlob).toHaveBeenCalled()
    expect(clientMock.request).toHaveBeenCalledWith('/export/my-data', expect.objectContaining({ responseType: 'blob' }))
  })
})
