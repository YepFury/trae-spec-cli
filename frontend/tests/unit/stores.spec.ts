import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { STORAGE_KEYS, getSession, setSession } from '@/utils/storage'

const apiMock = vi.hoisted(() => ({
  login: vi.fn(),
  me: vi.fn(),
  logout: vi.fn(),
  getContext: vi.fn(),
  consent: vi.fn(),
  visit: vi.fn(),
  learningDocuments: vi.fn(),
  listSessions: vi.fn(),
  createSession: vi.fn(),
  getSession: vi.fn(),
  patchSession: vi.fn(),
  listDocuments: vi.fn(),
  uploadDocument: vi.fn(),
  getDocument: vi.fn(),
  retryDocument: vi.fn(),
  deleteDocument: vi.fn(),
  listPapers: vi.fn(),
  createPaper: vi.fn(),
  regeneratePaper: vi.fn(),
  getPaper: vi.fn(),
  startAttempt: vi.fn(),
  getAttempt: vi.fn(),
  submitAttempt: vi.fn(),
  abandonAttempt: vi.fn(),
  regradeAttempt: vi.fn(),
  getResult: vi.fn(),
  getProgressOverview: vi.fn(),
  getNote: vi.fn(),
  putNote: vi.fn(),
  deleteNote: vi.fn(),
  listReports: vi.fn(),
  createReport: vi.fn(),
  getReport: vi.fn(),
  retryReport: vi.fn(),
  listAccessLogs: vi.fn(),
  listModelConfigs: vi.fn(),
  createModelConfig: vi.fn(),
  updateModelConfig: vi.fn(),
  testModelConfig: vi.fn(),
  activateModelConfig: vi.fn(),
  deactivateModelConfig: vi.fn(),
  sendMessage: vi.fn(),
  feedbackMessage: vi.fn(),
}))

vi.mock('@/api', () => apiMock)

import { useAuthStore } from '@/stores/auth'
import { useAppStore } from '@/stores/app'
import { useLearningStore } from '@/stores/learning'

describe('stores', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('auth login / ensureLoaded / logout', async () => {
    apiMock.login.mockResolvedValue({ token: 't1', expires_at: '2026-12-27T00:00:00Z', role: 'admin' })
    apiMock.me.mockResolvedValue({ username: 'admin', role: 'admin', expires_at: '2026-12-27T00:00:00Z' })
    apiMock.logout.mockResolvedValue(undefined)
    const auth = useAuthStore()
    expect(auth.isAdmin).toBe(false)
    await auth.login('admin', 'ChangeMe123!')
    expect(auth.isAdmin).toBe(true)
    expect(getSession(STORAGE_KEYS.token)).toBe('t1')
    await auth.ensureLoaded()
    expect(auth.username).toBe('admin')
    await auth.logout()
    expect(auth.isAdmin).toBe(false)
    expect(getSession(STORAGE_KEYS.token)).toBe(null)
  })

  it('auth ensureLoaded clears invalid token', async () => {
    setSession(STORAGE_KEYS.token, 'bad')
    apiMock.me.mockRejectedValue(new Error('401'))
    const auth = useAuthStore()
    await auth.ensureLoaded()
    expect(auth.isAdmin).toBe(false)
    expect(getSession(STORAGE_KEYS.token)).toBe(null)
  })

  it('app bootstrap and consent', async () => {
    apiMock.getContext.mockResolvedValue({
      mode: 'guest',
      privacy: { notice_version: 'v1', consent_required: true, notice_text: 'notice' },
      admin_login_enabled: true,
    })
    apiMock.consent.mockResolvedValue({ consented_at: '2026-01-01T00:00:00Z' })
    apiMock.visit.mockResolvedValue(undefined)
    const app = useAppStore()
    await app.bootstrap()
    expect(app.consentRequired).toBe(true)
    await app.acceptConsent()
    expect(app.consentRequired).toBe(false)
    expect(window.localStorage.getItem(STORAGE_KEYS.privacyConsentVersion)).toBe('v1')
    await app.reportVisit('/learning')
    expect(apiMock.visit).toHaveBeenCalledWith('/learning')
  })

  it('learning session creation, send, switch and lock', async () => {
    apiMock.learningDocuments.mockResolvedValue([
      { id: 'd1', file_name: 'a.md', file_type: 'md' },
      { id: 'd2', file_name: 'b.md', file_type: 'md' },
    ])
    apiMock.listSessions.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 50 })
    apiMock.createSession.mockResolvedValue({
      id: 's1',
      selected_document_id: 'd1',
      selected_document_name: 'a.md',
      source_deleted: false,
      api_enabled: false,
      message_count: 0,
      created_at: null,
    })
    apiMock.sendMessage.mockResolvedValue({
      message_id: 'm1',
      answer: '回答',
      citations: [],
      confidence: 0.8,
      versions: { model_version: 'builtin:fallback:local', prompt_version: 'prompt-v1', knowledge_version: null, rule_version: 'rules-v1' },
      fallback_used: false,
      draft_flag: false,
    })
    apiMock.getSession.mockResolvedValue({
      id: 's1',
      selected_document_id: 'd1',
      selected_document_name: 'a.md',
      source_deleted: false,
      api_enabled: false,
      message_count: 1,
      created_at: null,
      messages: [],
    })
    const learning = useLearningStore()
    await learning.loadDocuments()
    learning.selectedDocumentId = 'd1'
    await learning.createSession()
    expect(learning.currentSession?.id).toBe('s1')
    await learning.send('注意力机制是什么')
    expect(learning.messages.length).toBe(1)
    expect(learning.messages[0].answer).toBe('回答')
    learning.onDocumentChange('d2')
    expect(learning.isLocked).toBe(true)
    learning.lockNotice = ''
    learning.selectedDocumentId = 'd1'
    await learning.switchSession('s1')
    expect(learning.selectedDocumentId).toBe('d1')
  })
})
