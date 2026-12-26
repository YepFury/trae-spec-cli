import { ref } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'
import type { AttemptView, PaperItem } from '@/types/models'

export const usePapersStore = defineStore('papers', () => {
  const items = ref<PaperItem[]>([])
  const total = ref(0)
  const page = ref(1)

  async function load(p = 1, pageSize = 20) {
    const res = await api.listPapers(p, pageSize)
    items.value = res.items
    total.value = res.total
    page.value = res.page
  }

  async function create(payload: { document_ids: string[]; question_count: number; type_counts?: Record<string, number> }) {
    const created = await api.createPaper(payload)
    await load(1)
    return created
  }

  async function regenerate(id: string) {
    const created = await api.regeneratePaper(id)
    await load(1)
    return created
  }

  async function refreshOne(id: string) {
    const detail = await api.getPaper(id)
    const idx = items.value.findIndex((p) => p.id === id)
    if (idx >= 0) {
      items.value[idx] = { ...items.value[idx], ...detail }
    }
    return detail
  }

  async function startExam(paperId: string): Promise<AttemptView> {
    return api.startAttempt(paperId)
  }

  return { items, total, page, load, create, regenerate, refreshOne, startExam }
})
