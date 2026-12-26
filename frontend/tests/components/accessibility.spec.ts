import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ResultDonut from '@/components/papers/ResultDonut.vue'
import MasteryRadar from '@/components/progress/MasteryRadar.vue'
import CitationList from '@/components/learning/CitationList.vue'

describe('accessibility contracts', () => {
  it('charts expose text alternatives', () => {
    const donut = mount(ResultDonut, { props: { score: 72 } })
    expect(donut.attributes('role')).toBe('img')
    expect(donut.attributes('aria-label')).toContain('72')
    const radar = mount(MasteryRadar, {
      props: {
        points: [
          {
            name: '注意力机制',
            normalized_name: '注意力机制',
            mastery: 80,
            level: 'mastered',
            assessed: true,
            document_names: ['a.md'],
          },
        ],
      },
    })
    expect(radar.find('svg').attributes('role')).toBe('img')
    expect(radar.find('table.sr-only').text()).toContain('注意力机制')
  })

  it('citation controls are accessible buttons with text', async () => {
    const wrapper = mount(CitationList, {
      props: {
        citations: [
          {
            chunk_id: 'c1',
            document_id: 'd1',
            document_name: '资料.md',
            page_or_section: 'p1',
            chunk_index: 0,
            excerpt: 'excerpt',
          },
        ],
      },
    })
    const btn = wrapper.find('button')
    expect(btn.text()).toContain('资料.md')
    expect(btn.attributes('type')).toBe('button')
  })

  it('exam options include non-color selected indicator and aria-selected', () => {
    const file = resolve(process.cwd(), 'src/views/ExamView.vue')
    const source = readFileSync(file, 'utf-8')
    expect(source).toContain(':aria-selected=')
    expect(source).toContain('✓')
    expect(source).toContain('selected')
  })
})
