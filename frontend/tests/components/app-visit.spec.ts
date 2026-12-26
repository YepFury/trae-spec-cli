import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'

const apiMock = vi.hoisted(() => ({
  getContext: vi.fn(),
  visit: vi.fn(),
  consent: vi.fn(),
  me: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  exportMyData: vi.fn(),
}))

vi.mock('@/api', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api')>()
  return { ...actual, ...apiMock }
})

import App from '@/App.vue'
import router from '@/router'

describe('App visit reporting and ResultView feedback wiring', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('reports initial visit_page after bootstrap when consent is not required', async () => {
    apiMock.getContext.mockResolvedValue({
      mode: 'guest',
      privacy: { notice_version: 'v1', consent_required: false, notice_text: 'notice' },
      admin_login_enabled: true,
    })
    apiMock.visit.mockResolvedValue(undefined)
    await router.push('/learning')
    const pinia = createPinia()
    setActivePinia(pinia)
    mount(App, { global: { plugins: [pinia, router] } })
    await flushPromises()
    expect(apiMock.visit).toHaveBeenCalledWith('/learning')
  })

  it('ResultView passes corrected_value into question feedback', () => {
    const src = readFileSync(resolve(process.cwd(), 'src/views/ResultView.vue'), 'utf-8')
    expect(src).toContain('corrected_value: payload.corrected_value || undefined')
    expect(src).toContain('feedbackAnswer(')
  })
})
