import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { flushPromises, mount } from '@vue/test-utils'

const apiMock = vi.hoisted(() => ({
  getContext: vi.fn(),
  learningDocuments: vi.fn(),
  listSessions: vi.fn(),
  createSession: vi.fn(),
  getSession: vi.fn(),
  patchSession: vi.fn(),
  sendMessage: vi.fn(),
  feedbackMessage: vi.fn(),
  me: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  consent: vi.fn(),
  visit: vi.fn(),
  learningChunk: vi.fn(),
}))

vi.mock('@/api', () => apiMock)

import LearningView from '@/views/LearningView.vue'

const RouterLinkStub = {
  template: '<a class="router-link"><slot /></a>',
}

describe('LearningView page interactions', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    apiMock.getContext.mockResolvedValue({
      mode: 'guest',
      privacy: { notice_version: 'v1', consent_required: false, notice_text: 'notice' },
      admin_login_enabled: true,
    })
    apiMock.learningDocuments.mockResolvedValue([
      { id: 'd1', file_name: '注意力资料.md', file_type: 'md' },
      { id: 'd2', file_name: '分词资料.md', file_type: 'md' },
    ])
    apiMock.listSessions.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 50 })
    apiMock.createSession.mockResolvedValue({
      id: 's1',
      selected_document_id: 'd1',
      selected_document_name: '注意力资料.md',
      source_deleted: false,
      api_enabled: false,
      message_count: 0,
      created_at: null,
    })
    window.localStorage.setItem('la_privacy_consent_version', 'v1')
  })

  it('guest sees no API switch / ordinary chat, switching document locks input until new chat', async () => {
    const wrapper = mount(LearningView, {
      global: {
        plugins: [createPinia()],
        stubs: { RouterLink: RouterLinkStub },
      },
    })
    await flushPromises()
    expect(wrapper.find('[data-testid="api-switch"]').exists()).toBe(false)
    const options = wrapper.findAll('[data-testid="document-select"] option')
    expect(options.map((o) => o.text())).toContain('注意力资料.md')
    expect(options.map((o) => o.text())).not.toContain('普通对话')

    await wrapper.find('[data-testid="new-conversation"]').trigger('click')
    await flushPromises()
    expect(apiMock.createSession).toHaveBeenCalledWith({
      selected_document_id: 'd1',
      api_enabled: false,
    })

    await wrapper.find('[data-testid="document-select"]').setValue('d2')
    expect(wrapper.find('[data-testid="lock-notice"]').text()).toContain('已切换资料，请新建对话')
    expect((wrapper.find('[data-testid="question-input"]').element as HTMLInputElement).disabled).toBe(true)
  })

  it('guest can see history, open citation original chunk, and submit structured feedback', async () => {
    apiMock.listSessions.mockResolvedValue({
      items: [
        {
          id: 's-old',
          selected_document_id: 'd1',
          selected_document_name: '注意力资料.md',
          source_deleted: false,
          api_enabled: false,
          message_count: 1,
          created_at: null,
        },
      ],
      total: 1,
      page: 1,
      page_size: 50,
    })
    apiMock.getSession.mockResolvedValue({
      id: 's-old',
      selected_document_id: 'd1',
      selected_document_name: '注意力资料.md',
      source_deleted: false,
      api_enabled: false,
      message_count: 1,
      created_at: null,
      messages: [
        {
          id: 'm-old',
          question: '注意力机制是什么',
          answer: '注意力机制是核心组件',
          citations: [
            {
              chunk_id: 'c1',
              document_id: 'd1',
              document_name: '注意力资料.md',
              page_or_section: 'p1',
              chunk_index: 0,
              excerpt: 'excerpt',
            },
          ],
          confidence: 0.8,
          created_at: null,
        },
      ],
    })
    apiMock.learningChunk.mockResolvedValue({
      id: 'c1',
      document_id: 'd1',
      content: '这里是资料原文完整片段',
      page_or_section: 'p1',
      chunk_index: 0,
    })
    apiMock.feedbackMessage.mockResolvedValue({ id: 1 })

    const wrapper = mount(LearningView, {
      global: {
        plugins: [createPinia()],
        stubs: { RouterLink: RouterLinkStub },
      },
    })
    await flushPromises()
    expect(wrapper.find('[data-testid="history-section"]').exists()).toBe(true)
    const historyBtns = wrapper.findAll('[data-testid="history-session"]')
    expect(historyBtns.length).toBe(1)
    await historyBtns[0].trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('注意力机制是核心组件')

    await wrapper.find('[data-testid="view-citation"]').trigger('click')
    await flushPromises()
    expect(apiMock.learningChunk).toHaveBeenCalledWith('d1', 'c1')
    expect(wrapper.find('[data-testid="chunk-viewer"]').text()).toContain('这里是资料原文完整片段')
    await wrapper.find('[data-testid="chunk-viewer"] button').trigger('click')

    await wrapper.find('[data-testid="feedback-btn"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="feedback-field"]').exists()).toBe(true)
    await wrapper.find('[data-testid="feedback-reason"]').setValue('引用不准确')
    await wrapper.find('[role="dialog"] form').trigger('submit.prevent')
    await flushPromises()
    expect(apiMock.feedbackMessage).toHaveBeenCalledWith('m-old', {
      field_name: 'answer',
      reason: '引用不准确',
      corrected_value: undefined,
    })
  })
})
