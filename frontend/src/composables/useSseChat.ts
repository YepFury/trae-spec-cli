import { ref } from 'vue'
import { API_BASE, ApiError } from '@/api/client'
import type { Citation, SseDonePayload } from '@/types/api'
import { STORAGE_KEYS, getSession } from '@/utils/storage'

export interface SseHandlers {
  onCitations?: (citations: Citation[]) => void
  onDelta?: (text: string) => void
  onDone?: (payload: SseDonePayload) => void
  onError?: (payload: { code: string; message: string; retryable?: boolean }) => void
}

export interface ParsedSseEvent {
  event: string
  data: string
}

export function parseSseBuffer(buffer: string): { events: ParsedSseEvent[]; rest: string } {
  const events: ParsedSseEvent[] = []
  const parts = buffer.split('\n\n')
  const rest = parts.pop() ?? ''
  for (const chunk of parts) {
    let event = 'message'
    const dataLines: string[] = []
    for (const line of chunk.split('\n')) {
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
    }
    if (dataLines.length) events.push({ event, data: dataLines.join('\n') })
  }
  return { events, rest }
}

export async function consumeSseStream(
  body: ReadableStream<Uint8Array>,
  handlers: SseHandlers,
): Promise<void> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const { events, rest } = parseSseBuffer(buffer)
    buffer = rest
    for (const evt of events) {
      let payload: any = {}
      try {
        payload = JSON.parse(evt.data)
      } catch {
        payload = {}
      }
      if (evt.event === 'citations') handlers.onCitations?.(payload.citations || [])
      else if (evt.event === 'delta') handlers.onDelta?.(payload.text || '')
      else if (evt.event === 'done') handlers.onDone?.(payload as SseDonePayload)
      else if (evt.event === 'error') handlers.onError?.(payload)
    }
  }
}

export function useSseChat() {
  const sending = ref(false)
  const streamedText = ref('')
  const errorMessage = ref('')

  async function send(
    sessionId: string,
    question: string,
    handlers: SseHandlers,
    signal?: AbortSignal,
  ): Promise<SseDonePayload | null> {
    sending.value = true
    streamedText.value = ''
    errorMessage.value = ''
    const headers: Record<string, string> = {
      Accept: 'text/event-stream',
      'Content-Type': 'application/json',
    }
    const token = getSession(STORAGE_KEYS.token)
    if (token) headers.Authorization = `Bearer ${token}`
    try {
      const response = await fetch(`${API_BASE}/chat/sessions/${sessionId}/messages`, {
        method: 'POST',
        headers,
        body: JSON.stringify({ question }),
        signal,
      })
      if (!response.ok) {
        let code = 'HTTP_ERROR'
        let message = `请求失败（${response.status}）`
        try {
          const data = await response.json()
          if (data?.error) {
            code = data.error.code
            message = data.error.message
          }
        } catch {
          /* ignore */
        }
        throw new ApiError(code, message, response.status)
      }
      const contentType = response.headers.get('content-type') || ''
      if (contentType.includes('text/event-stream') && response.body) {
        let donePayload: SseDonePayload | null = null
        await consumeSseStream(response.body, {
          onCitations: handlers.onCitations,
          onDelta: (text) => {
            streamedText.value += text
            handlers.onDelta?.(text)
          },
          onDone: (payload) => {
            donePayload = payload
            handlers.onDone?.(payload)
          },
          onError: (payload) => {
            errorMessage.value = payload.message
            handlers.onError?.(payload)
          },
        })
        return donePayload
      }
      // JSON fallback
      const data = await response.json()
      const done: SseDonePayload = {
        message_id: data.message_id,
        confidence: data.confidence,
        versions: data.versions,
        fallback_used: data.fallback_used,
        draft_flag: data.draft_flag,
      }
      handlers.onCitations?.(data.citations || [])
      handlers.onDelta?.(data.answer || '')
      handlers.onDone?.(done)
      return done
    } catch (err) {
      if ((err as Error).name === 'AbortError') throw err
      if (err instanceof ApiError) {
        errorMessage.value = err.message
        handlers.onError?.({ code: err.code, message: err.message, retryable: err.status >= 500 })
      } else {
        errorMessage.value = '网络异常，请检查后重试'
        handlers.onError?.({ code: 'NETWORK_ERROR', message: errorMessage.value, retryable: true })
      }
      return null
    } finally {
      sending.value = false
    }
  }

  return { sending, streamedText, errorMessage, send }
}
