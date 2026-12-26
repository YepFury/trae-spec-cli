import { STORAGE_KEYS, getSession } from '@/utils/storage'

export const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '/api'

export class ApiError extends Error {
  code: string
  status: number
  details: unknown[]
  requestId: string

  constructor(code: string, message: string, status: number, details: unknown[] = [], requestId = '') {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.details = details
    this.requestId = requestId
  }
}

let unauthorizedHandler: (() => void) | null = null

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler
}

export interface RequestOptions {
  method?: string
  body?: unknown
  query?: Record<string, string | number | boolean | undefined | null>
  headers?: Record<string, string>
  responseType?: 'json' | 'blob' | 'text'
  signal?: AbortSignal
  skipAuth?: boolean
}

function buildQuery(query?: RequestOptions['query']): string {
  if (!query) return ''
  const params = new URLSearchParams()
  for (const [k, v] of Object.entries(query)) {
    if (v !== undefined && v !== null && v !== '') params.append(k, String(v))
  }
  const qs = params.toString()
  return qs ? `?${qs}` : ''
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, query, headers = {}, responseType = 'json', signal, skipAuth } = options
  const finalHeaders: Record<string, string> = { Accept: 'application/json', ...headers }
  if (!skipAuth) {
    const token = getSession(STORAGE_KEYS.token)
    if (token) finalHeaders.Authorization = `Bearer ${token}`
  }
  let payload: BodyInit | undefined
  if (body instanceof FormData) {
    payload = body
  } else if (body !== undefined) {
    finalHeaders['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}${buildQuery(query)}`, {
      method,
      headers: finalHeaders,
      body: payload,
      signal,
    })
  } catch (err) {
    if ((err as Error)?.name === 'AbortError') throw err
    throw new ApiError('NETWORK_ERROR', '网络异常，请检查后重试', 0)
  }
  const requestId = response.headers.get('X-Request-ID') || ''
  if (response.ok) {
    if (response.status === 204 || responseType === 'blob') return (await response.blob()) as T
    if (responseType === 'text') return (await response.text()) as T
    return (await response.json()) as T
  }
  let code = 'HTTP_ERROR'
  let message = `请求失败（${response.status}）`
  let details: unknown[] = []
  try {
    const data = (await response.json()) as { error?: { code: string; message: string; details?: unknown[]; request_id?: string } }
    if (data?.error) {
      code = data.error.code
      message = data.error.message
      details = data.error.details || []
    }
  } catch {
    /* ignore parse error */
  }
  if (response.status === 401 && code === 'AUTH_SESSION_EXPIRED') {
    unauthorizedHandler?.()
  }
  throw new ApiError(code, message, response.status, details, requestId)
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

export function parseFilename(disposition: string | null, fallback: string): string {
  if (!disposition) return fallback
  const star = /filename\*=UTF-8''([^;]+)/i.exec(disposition)
  if (star) {
    try {
      return decodeURIComponent(star[1])
    } catch {
      return fallback
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(disposition)
  return plain ? plain[1] : fallback
}
