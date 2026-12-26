import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'

const apiMock = vi.hoisted(() => ({
  listModelConfigs: vi.fn(),
  createModelConfig: vi.fn(),
  updateModelConfig: vi.fn(),
  testModelConfig: vi.fn(),
  activateModelConfig: vi.fn(),
  deactivateModelConfig: vi.fn(),
}))

vi.mock('@/api', () => apiMock)

import ModelConfigView from '@/views/ModelConfigView.vue'

describe('ModelConfigView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    apiMock.listModelConfigs.mockResolvedValue([
      {
        id: 'm1',
        provider: 'acme',
        region: 'domestic',
        base_url: 'https://example.com/v1',
        model_name: 'm1',
        timeout_s: 30,
        enabled: true,
        connectivity_status: 'ok',
        connectivity_checked_at: null,
        is_active: true,
        has_api_key: true,
      },
    ])
    apiMock.updateModelConfig.mockResolvedValue({ id: 'm1' })
  })

  it('edits a model config without sending blank API key', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const wrapper = mount(ModelConfigView, { global: { plugins: [createPinia()] } })
    await flushPromises()
    expect(wrapper.text()).toContain('acme')
    await wrapper.find('[data-testid="edit-model"]').trigger('click')
    expect((wrapper.find('#mc-provider').element as HTMLInputElement).value).toBe('acme')
    expect((wrapper.find('#mc-key').element as HTMLInputElement).value).toBe('')
    await wrapper.find('#mc-provider').setValue('acme2')
    expect(wrapper.find('[data-testid="create-model"]').text()).toBe('更新配置')
    await wrapper.find('[data-testid="create-model"]').trigger('click')
    await flushPromises()
    expect(apiMock.updateModelConfig).toHaveBeenCalledWith('m1', {
      provider: 'acme2',
      region: 'domestic',
      base_url: 'https://example.com/v1',
      model_name: 'm1',
      timeout_s: 30,
    })
    expect(wrapper.find('[data-testid="cancel-edit"]').exists()).toBe(false)
  })

  it('shows backend error when overseas create is blocked', async () => {
    apiMock.createModelConfig.mockRejectedValue(new Error('合规确认前仅允许境内或本地模型'))
    const wrapper = mount(ModelConfigView, { global: { plugins: [createPinia()] } })
    await flushPromises()
    await wrapper.find('#mc-provider').setValue('p')
    await wrapper.find('#mc-url').setValue('https://x/v1')
    await wrapper.find('#mc-model').setValue('m')
    await wrapper.find('#mc-key').setValue('k')
    await wrapper.find('#mc-region').setValue('overseas')
    await wrapper.find('[data-testid="create-model"]').trigger('click')
    await flushPromises()
    expect(apiMock.createModelConfig).toHaveBeenCalled()
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
  })
})
