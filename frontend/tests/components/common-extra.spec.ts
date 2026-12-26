import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { mount } from '@vue/test-utils'

const apiMock = vi.hoisted(() => ({
  getContext: vi.fn(),
  consent: vi.fn(),
  exportMyData: vi.fn(),
}))

vi.mock('@/api', () => ({
  ...apiMock,
  EXPORT_KEYS: ['documents', 'notes', 'assessments', 'reports', 'chats', 'access_logs', 'ai_logs'],
  EXPORT_DEFAULT: ['documents', 'notes', 'assessments', 'reports'],
}))

import PrivacyConsentDialog from '@/components/common/PrivacyConsentDialog.vue'
import ToastHost from '@/components/common/ToastHost.vue'
import ExportDialog from '@/components/common/ExportDialog.vue'
import { useAppStore } from '@/stores/app'
import { toast } from '@/utils/toast'

describe('common components extra', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('PrivacyConsentDialog confirms and calls consent', async () => {
    apiMock.getContext.mockResolvedValue({
      mode: 'guest',
      privacy: { notice_version: 'v1', consent_required: true, notice_text: 'notice' },
      admin_login_enabled: true,
    })
    apiMock.consent.mockResolvedValue({ consented_at: '2026-01-01T00:00:00Z' })
    const app = useAppStore()
    await app.bootstrap()
    const wrapper = mount(PrivacyConsentDialog)
    expect(wrapper.text()).toContain('notice')
    await wrapper.find('button').trigger('click')
    await vi.waitFor(() => expect(apiMock.consent).toHaveBeenCalledWith('v1'))
    expect(wrapper.find('.modal').exists()).toBe(false)
  })

  it('ToastHost renders toasts', () => {
    toast.error('出错了')
    const wrapper = mount(ToastHost)
    expect(wrapper.text()).toContain('出错了')
    const state = wrapper.find('.toast-host')
    expect(state.exists()).toBe(true)
  })

  it('ExportDialog exports selected categories and closes', async () => {
    apiMock.exportMyData.mockResolvedValue(undefined)
    const wrapper = mount(ExportDialog)
    await wrapper.find('button.primary').trigger('click')
    await vi.waitFor(() => expect(apiMock.exportMyData).toHaveBeenCalled())
    expect(apiMock.exportMyData).toHaveBeenCalledWith(['documents', 'notes', 'assessments', 'reports'])
    expect(wrapper.emitted('close')).toBeTruthy()
  })
})
