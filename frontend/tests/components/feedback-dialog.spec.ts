import { describe, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import FeedbackDialog from '@/components/learning/FeedbackDialog.vue'

describe('FeedbackDialog', () => {
  it('submits structured field feedback and closes', async () => {
    const submit = vi.fn().mockResolvedValue(undefined)
    const wrapper = mount(FeedbackDialog, {
      props: { title: '反馈回答', fields: ['answer', 'citation'], submit },
    })
    await wrapper.find('[data-testid="feedback-field"]').setValue('citation')
    await wrapper.find('[data-testid="feedback-reason"]').setValue('引用页码不对')
    await wrapper.find('[data-testid="feedback-corrected"]').setValue('应为第 3 页')
    await wrapper.find('form').trigger('submit.prevent')
    await flushPromises()
    expect(submit).toHaveBeenCalledWith({
      field_name: 'citation',
      reason: '引用页码不对',
      corrected_value: '应为第 3 页',
    })
    expect(wrapper.emitted('close')).toBeTruthy()
  })

  it('shows error when submit fails', async () => {
    const submit = vi.fn().mockRejectedValue(new Error('保存失败'))
    const wrapper = mount(FeedbackDialog, { props: { submit } })
    await wrapper.find('form').trigger('submit.prevent')
    await flushPromises()
    expect(wrapper.find('[role="alert"]').text()).toContain('保存失败')
    expect(wrapper.emitted('close')).toBeFalsy()
  })
})
