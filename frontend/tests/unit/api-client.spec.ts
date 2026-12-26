import { describe, expect, it, vi } from 'vitest'
import { ApiError, parseFilename, request, setUnauthorizedHandler } from '@/api/client'
import { STORAGE_KEYS, setSession } from '@/utils/storage'

function jsonResponse(body: unknown, status = 200, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  })
}

describe('api client', () => {
  it('attaches bearer token and parses json', async () => {
    setSession(STORAGE_KEYS.token, 'tok-1')
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse({ id: 'x' }, 200, { 'X-Request-ID': 'req-1' }),
    )
    vi.stubGlobal('fetch', fetchMock)
    const data = await request<{ id: string }>('/documents', { query: { page: 2 } })
    expect(data.id).toBe('x')
    const [url, init] = fetchMock.mock.calls[0]
    expect(String(url)).toContain('/api/documents?page=2')
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer tok-1')
  })

  it('parses error envelope and triggers 401 handler', async () => {
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        jsonResponse(
          { error: { code: 'AUTH_SESSION_EXPIRED', message: '会话已过期，请重新登录', details: [], request_id: 'r1' } },
          401,
        ),
      ),
    )
    await expect(request('/documents')).rejects.toMatchObject({
      code: 'AUTH_SESSION_EXPIRED',
      status: 401,
      message: '会话已过期，请重新登录',
    })
    expect(handler).toHaveBeenCalledTimes(1)
    setUnauthorizedHandler(null)
  })

  it('wraps network errors', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('boom')))
    await expect(request('/documents')).rejects.toBeInstanceOf(ApiError)
    await expect(request('/documents')).rejects.toMatchObject({ code: 'NETWORK_ERROR' })
  })

  it('handles 204 and parses filenames', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })))
    expect(await request('/documents/x', { method: 'DELETE' })).toBeInstanceOf(Blob)
    expect(parseFilename("attachment; filename*=UTF-8''%E5%AD%A6%E4%B9%A0.pdf", 'x.pdf')).toBe('学习.pdf')
    expect(parseFilename('attachment; filename="a.md"', 'x')).toBe('a.md')
    expect(parseFilename(null, 'fallback.zip')).toBe('fallback.zip')
  })
})
