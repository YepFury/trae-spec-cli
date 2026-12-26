import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

const apiMock = vi.hoisted(() => ({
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
}))

vi.mock('@/api', () => apiMock)

import { useDocumentsStore } from '@/stores/documents'
import { usePapersStore } from '@/stores/papers'
import { useExamStore } from '@/stores/exam'
import { useProgressStore } from '@/stores/progress'
import { useReportsStore } from '@/stores/reports'
import { useAccessLogsStore } from '@/stores/accessLogs'
import { useModelConfigsStore } from '@/stores/modelConfigs'

describe('domain stores', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('documents store CRUD', async () => {
    apiMock.listDocuments.mockResolvedValue({ items: [{ id: 'd1', status: 'failed' }], total: 1, page: 1, page_size: 20 })
    apiMock.uploadDocument.mockResolvedValue({ id: 'd2', status: 'parsing' })
    apiMock.getDocument.mockResolvedValue({ id: 'd1', status: 'parsing' })
    apiMock.retryDocument.mockResolvedValue({ id: 'd1', status: 'parsing' })
    apiMock.deleteDocument.mockResolvedValue(undefined)
    const store = useDocumentsStore()
    await store.load(1)
    expect(store.items.length).toBe(1)
    await store.upload(new File(['x'], 'a.md'))
    expect(store.uploading).toBe(false)
    await store.refreshOne('d1')
    expect(store.items[0].status).toBe('parsing')
    await store.retry('d1')
    await store.remove('d1')
    expect(apiMock.deleteDocument).toHaveBeenCalledWith('d1')
  })

  it('papers store create/regenerate/refresh/start', async () => {
    apiMock.listPapers.mockResolvedValue({ items: [{ id: 'p1', status: 'generating' }], total: 1, page: 1, page_size: 20 })
    apiMock.createPaper.mockResolvedValue({ id: 'p2', status: 'generating' })
    apiMock.regeneratePaper.mockResolvedValue({ id: 'p3', status: 'generating' })
    apiMock.getPaper.mockResolvedValue({ id: 'p1', status: 'generated' })
    apiMock.startAttempt.mockResolvedValue({ id: 'a1', status: 'in_progress' })
    const store = usePapersStore()
    await store.load(1)
    await store.create({ document_ids: ['d1'], question_count: 5 })
    await store.regenerate('p1')
    await store.refreshOne('p1')
    expect(store.items[0].status).toBe('generated')
    const attempt = await store.startExam('p1')
    expect(attempt.id).toBe('a1')
  })

  it('exam store lifecycle', async () => {
    apiMock.startAttempt.mockResolvedValue({
      id: 'a1',
      paper_id: 'p1',
      status: 'in_progress',
      started_at: null,
      submitted_at: null,
      duration_ms: null,
      timeout_flag: false,
      abandoned: false,
      score: null,
      questions: [{ id: 'q1', order_index: 0, type: 'single_choice', difficulty: 'easy', content: 'x', options: [], knowledge_points: [] }],
    })
    apiMock.getAttempt.mockResolvedValue({ id: 'a1', questions: [], status: 'in_progress' })
    apiMock.submitAttempt.mockResolvedValue({ attempt_id: 'a1', status: 'grading' })
    apiMock.abandonAttempt.mockResolvedValue({ attempt_id: 'a1', status: 'completed', score: 0, abandoned: true })
    apiMock.getResult.mockResolvedValue({ attempt_id: 'a1', score: 80 })
    apiMock.regradeAttempt.mockResolvedValue({ status: 'grading' })
    const store = useExamStore()
    await store.start('p1')
    expect(store.answers.q1).toBe(null)
    store.setAnswer('q1', 'A')
    await store.submit()
    expect(apiMock.submitAttempt).toHaveBeenCalled()
    await store.loadAttempt('a1')
    await store.abandon()
    await store.loadResult('a1')
    expect(store.result?.score).toBe(80)
    await store.regrade('a1')
    expect(apiMock.regradeAttempt).toHaveBeenCalledWith('a1')
  })

  it('progress, reports, access logs and model config stores', async () => {
    apiMock.getProgressOverview.mockResolvedValue({ cards: {}, knowledge_points: [], weak_points: [], documents: [] })
    apiMock.getNote.mockResolvedValue({ document_id: 'd1', content: 'n', updated_at: null })
    apiMock.putNote.mockResolvedValue({ document_id: 'd1', content: 'n2', updated_at: null })
    apiMock.deleteNote.mockResolvedValue(undefined)
    apiMock.listReports.mockResolvedValue({ items: [{ id: 'r1', status: 'generating' }], total: 1, page: 1, page_size: 20 })
    apiMock.createReport.mockResolvedValue({ id: 'r2', status: 'generating' })
    apiMock.getReport.mockResolvedValue({ id: 'r1', status: 'generated' })
    apiMock.retryReport.mockResolvedValue({ id: 'r1', status: 'generating' })
    apiMock.listAccessLogs.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 })
    apiMock.listModelConfigs.mockResolvedValue([])
    apiMock.createModelConfig.mockResolvedValue({ id: 'm1' })
    apiMock.updateModelConfig.mockResolvedValue({ id: 'm1' })
    apiMock.testModelConfig.mockResolvedValue({ ok: true, latency_ms: 1 })
    apiMock.activateModelConfig.mockResolvedValue({ id: 'm1' })
    apiMock.deactivateModelConfig.mockResolvedValue({ id: 'm1' })

    const progress = useProgressStore()
    await progress.loadOverview()
    await progress.loadNote('d1')
    await progress.saveNote('d1', 'n2')
    expect(progress.notes.d1.content).toBe('n2')
    await progress.removeNote('d1')

    const reports = useReportsStore()
    await reports.load(1)
    await reports.create('2026-01-01', '2026-01-01')
    await reports.refreshOne('r1')
    expect(reports.items[0].status).toBe('generated')
    await reports.retry('r1')

    const access = useAccessLogsStore()
    access.filters.mode = 'guest'
    await access.load(1)
    expect(apiMock.listAccessLogs).toHaveBeenCalledWith(expect.objectContaining({ mode: 'guest' }))

    const models = useModelConfigsStore()
    await models.load()
    await models.create({ provider: 'p' })
    await models.update('m1', { provider: 'p2' })
    const testRes = await models.test('m1')
    expect(testRes.ok).toBe(true)
    expect(models.testingId).toBe(null)
    await models.activate('m1')
    await models.deactivate('m1')
  })
})
