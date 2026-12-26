import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import CitationList from '@/components/learning/CitationList.vue'
import MasteryRadar from '@/components/progress/MasteryRadar.vue'
import ResultDonut from '@/components/papers/ResultDonut.vue'
import StatusTag from '@/components/common/StatusTag.vue'
import ExportDialog from '@/components/common/ExportDialog.vue'
import NoteEditor from '@/components/documents/NoteEditor.vue'

describe('components', () => {
  it('CitationList expands excerpt on click', async () => {
    const wrapper = mount(CitationList, {
      props: {
        citations: [
          {
            chunk_id: 'c1',
            document_id: 'd1',
            document_name: '资料A.pdf',
            page_or_section: 'p1',
            chunk_index: 0,
            excerpt: '注意力机制片段',
          },
        ],
      },
    })
    expect(wrapper.text()).toContain('资料A.pdf')
    expect(wrapper.text()).not.toContain('注意力机制片段')
    await wrapper.find('button').trigger('click')
    expect(wrapper.text()).toContain('注意力机制片段')
  })

  it('MasteryRadar shows text alternative and truncates over 12 points', () => {
    const points = Array.from({ length: 14 }, (_, i) => ({
      name: `知识点${i}`,
      normalized_name: `kp${i}`,
      mastery: i * 5,
      level: 'beginner' as const,
      assessed: true,
      document_names: ['a'],
    }))
    const wrapper = mount(MasteryRadar, { props: { points } })
    expect(wrapper.find('svg').attributes('aria-label')).toContain('12 个维度')
    expect(wrapper.text()).toContain('仅展示掌握度最低的 12 个知识点')
    expect(wrapper.find('table.sr-only').text()).toContain('知识点0')
  })

  it('MasteryRadar shows empty state', () => {
    const wrapper = mount(MasteryRadar, { props: { points: [] } })
    expect(wrapper.text()).toContain('暂无知识点数据')
  })

  it('ResultDonut exposes accessible score', () => {
    const wrapper = mount(ResultDonut, { props: { score: 88.5 } })
    expect(wrapper.attributes('role')).toBe('img')
    expect(wrapper.attributes('aria-label')).toContain('88.5')
  })

  it('StatusTag maps status labels', () => {
    const w = mount(StatusTag, { props: { status: 'generating', kind: 'paper' } })
    expect(w.text()).toBe('生成中')
    const w2 = mount(StatusTag, { props: { status: 'failed', kind: 'document' } })
    expect(w2.text()).toBe('失败')
  })

  it('ExportDialog defaults to 4 items and prevents empty export', async () => {
    const wrapper = mount(ExportDialog)
    const checked = wrapper.findAll('input[type="checkbox"]').filter((c) => (c.element as HTMLInputElement).checked)
    expect(checked.length).toBe(4)
    for (const key of ['documents', 'notes', 'assessments', 'reports']) {
      await wrapper.find(`[data-testid="export-${key}"]`).setValue(false)
    }
    await wrapper.find('button.primary').trigger('click')
    expect(wrapper.text()).toContain('请至少选择一项导出内容')
  })

  it('NoteEditor shows slider for long content and collapses by default', async () => {
    const save = vi.fn().mockResolvedValue(undefined)
    const longContent = Array.from({ length: 12 }, (_, i) => `第${i}行`).join('\n')
    const wrapper = mount(NoteEditor, {
      props: { docId: 'doc1', initialContent: longContent, save },
    })
    expect(wrapper.find('[data-testid="note-slider"]').exists()).toBe(true)
    expect((wrapper.find('[data-testid="note-slider"]').element as HTMLInputElement).value).toBe('8')
    expect(wrapper.find('[data-testid="note-textarea"]').attributes('rows')).toBe('8')
    const btn = wrapper.findAll('button').find((b) => b.text().includes('全部展开'))
    expect(btn).toBeTruthy()
    await btn!.trigger('click')
    expect((wrapper.find('[data-testid="note-slider"]').element as HTMLInputElement).value).toBe('12')
  })
})
