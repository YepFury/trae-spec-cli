import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'
import { usePolling } from '@/composables/usePolling'
import { useNoteAutosave } from '@/composables/useNoteAutosave'
import { useExamDraft } from '@/composables/useExamDraft'
import { useExamTimer } from '@/composables/useExamTimer'
import { consumeSseStream, parseSseBuffer, useSseChat } from '@/composables/useSseChat'
import { STORAGE_KEYS, getLocal } from '@/utils/storage'

describe('composables', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('usePolling stops at terminal state and backs off', async () => {
    const fn = vi.fn().mockResolvedValueOnce(false).mockResolvedValueOnce(true)
    const p = usePolling(fn, { baseMs: 1000, maxMs: 5000 })
    p.start()
    expect(fn).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1000)
    expect(fn).toHaveBeenCalledTimes(1)
    expect(p.polling.value).toBe(true)
    await vi.advanceTimersByTimeAsync(1500)
    expect(fn).toHaveBeenCalledTimes(2)
    expect(p.polling.value).toBe(false)
  })

  it('usePolling reports failure after 3 consecutive errors', async () => {
    const fn = vi.fn().mockRejectedValue(new Error('x'))
    const p = usePolling(fn, { baseMs: 1000, maxMs: 5000, maxFailures: 3 })
    p.start()
    await vi.advanceTimersByTimeAsync(1000)
    await vi.advanceTimersByTimeAsync(1500)
    await vi.advanceTimersByTimeAsync(2250)
    expect(p.failures.value).toBe(3)
    expect(p.polling.value).toBe(false)
    expect(p.errorMessage.value).toContain('加载失败')
  })

  it('useNoteAutosave debounces, saves and clears draft', async () => {
    const save = vi.fn().mockResolvedValue(undefined)
    const n = useNoteAutosave({ docId: 'doc1', initialContent: '', save, debounceMs: 1500 })
    n.setContent('hello')
    expect(n.status.value).toBe('saving')
    expect(getLocal(`${STORAGE_KEYS.noteDraftPrefix}doc1`)).toBe('hello')
    expect(save).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1500)
    expect(save).toHaveBeenCalledWith('hello')
    expect(n.status.value).toBe('saved')
    expect(getLocal(`${STORAGE_KEYS.noteDraftPrefix}doc1`)).toBe(null)
  })

  it('useNoteAutosave keeps draft on failure and restores draft on init', async () => {
    const save = vi.fn().mockRejectedValue(new Error('fail'))
    const n = useNoteAutosave({ docId: 'doc2', initialContent: '', save })
    n.setContent('draft content')
    await vi.advanceTimersByTimeAsync(1500)
    expect(n.status.value).toBe('failed')
    expect(getLocal(`${STORAGE_KEYS.noteDraftPrefix}doc2`)).toBe('draft content')
    const n2 = useNoteAutosave({ docId: 'doc2', initialContent: 'server', save })
    expect(n2.restored.value).toBe(true)
    expect(n2.content.value).toBe('draft content')
  })

  it('useExamDraft persists and clears answers', () => {
    const d = useExamDraft('attempt-1')
    expect(d.restored.value).toBe(false)
    d.setAnswer('q1', 'A')
    expect(getLocal(`${STORAGE_KEYS.examDraftPrefix}attempt-1`)).toContain('"q1":"A"')
    const d2 = useExamDraft('attempt-1')
    expect(d2.restored.value).toBe(true)
    expect(d2.answers.value.q1).toBe('A')
    d2.clear()
    expect(getLocal(`${STORAGE_KEYS.examDraftPrefix}attempt-1`)).toBe(null)
  })

  it('useExamTimer counts down from server started_at and expires', async () => {
    vi.setSystemTime(new Date('2026-12-26T00:00:00Z'))
    const t = useExamTimer('2026-12-26T00:00:00Z', 1 / 3600)
    t.start()
    expect(t.display.value).toBe('0:01')
    expect(t.expired.value).toBe(false)
    await vi.advanceTimersByTimeAsync(1000)
    expect(t.expired.value).toBe(true)
    const t2 = useExamTimer('2026-12-26T00:00:00Z', 2)
    expect(t2.remainingMs.value).toBeGreaterThan(0)
  })

  it('parseSseBuffer and consumeSseStream parse events', async () => {
    const first = parseSseBuffer('event: delta\ndata: {"text":"a"}\n\nevent: do')
    expect(first.events).toEqual([{ event: 'delta', data: '{"text":"a"}' }])
    expect(first.rest).toBe('event: do')
    const body = 'event: citations\ndata: {"citations":[]}\n\nevent: delta\ndata: {"text":"hi"}\n\nevent: done\ndata: {"message_id":"m1","confidence":0.8,"versions":{},"fallback_used":false,"draft_flag":false}\n\n'
    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(body))
        controller.close()
      },
    })
    const citations = vi.fn()
    const delta = vi.fn()
    const done = vi.fn()
    await consumeSseStream(stream, { onCitations: citations, onDelta: delta, onDone: done })
    expect(citations).toHaveBeenCalledWith([])
    expect(delta).toHaveBeenCalledWith('hi')
    expect(done).toHaveBeenCalledWith(expect.objectContaining({ message_id: 'm1' }))
  })

  it('useSseChat sends POST and handles stream', async () => {
    const sse =
      'event: citations\ndata: {"citations":[]}\n\nevent: delta\ndata: {"text":"answer"}\n\nevent: done\ndata: {"message_id":"m9","confidence":0.7,"versions":{"model_version":"m"},"fallback_used":false,"draft_flag":false}\n\n'
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        new ReadableStream({
          start(c) {
            c.enqueue(new TextEncoder().encode(sse))
            c.close()
          },
        }),
        { status: 200, headers: { 'Content-Type': 'text/event-stream' } },
      ),
    )
    vi.stubGlobal('fetch', fetchMock)
    const chat = useSseChat()
    const onDone = vi.fn()
    const done = await chat.send('s1', '你好', { onDone })
    expect(done?.message_id).toBe('m9')
    expect(chat.streamedText.value).toBe('answer')
    expect(onDone).toHaveBeenCalled()
    const [url, init] = fetchMock.mock.calls[0]
    expect(String(url)).toContain('/chat/sessions/s1/messages')
    expect(init.headers.Accept).toBe('text/event-stream')
  })
})
