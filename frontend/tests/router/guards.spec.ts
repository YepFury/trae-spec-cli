import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { STORAGE_KEYS, setSession } from '@/utils/storage'
import router from '@/router'
import { useAuthStore } from '@/stores/auth'

describe('router guards', () => {
  beforeEach(async () => {
    setActivePinia(createPinia())
    await router.push('/learning')
  })

  it('redirects guest from admin route to login with redirect', async () => {
    await router.push('/documents')
    expect(router.currentRoute.value.path).toBe('/login')
    expect(router.currentRoute.value.query.redirect).toBe('/documents')
  })

  it('allows guest learning route and unknown route falls back to learning', async () => {
    await router.push('/learning')
    expect(router.currentRoute.value.path).toBe('/learning')
    await router.push('/not-exist-page')
    expect(router.currentRoute.value.path).toBe('/learning')
  })

  it('allows admin token to open documents and redirects logged-in login to learning', async () => {
    setSession(STORAGE_KEYS.token, 'valid-token')
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({ username: 'admin', role: 'admin', expires_at: '2026-12-27T00:00:00Z' }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      ),
    )
    vi.stubGlobal('fetch', fetchMock)
    const auth = useAuthStore()
    auth.token = 'valid-token'
    auth.ready = false
    await router.push('/documents')
    expect(router.currentRoute.value.path).toBe('/documents')
    await router.push('/login')
    expect(router.currentRoute.value.path).toBe('/learning')
  })
})
