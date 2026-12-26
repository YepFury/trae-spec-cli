import { ref } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'
import type { ReportItem } from '@/types/models'

export const useReportsStore = defineStore('reports', () => {
  const items = ref<ReportItem[]>([])
  const total = ref(0)
  const page = ref(1)

  async function load(p = 1, pageSize = 20) {
    const res = await api.listReports(p, pageSize)
    items.value = res.items
    total.value = res.total
    page.value = res.page
  }

  async function create(dateFrom: string, dateTo: string) {
    const created = await api.createReport(dateFrom, dateTo)
    await load(1)
    return created
  }

  async function refreshOne(id: string) {
    const report = await api.getReport(id)
    const idx = items.value.findIndex((r) => r.id === id)
    if (idx >= 0) items.value[idx] = report
    return report
  }

  async function retry(id: string) {
    const report = await api.retryReport(id)
    await load(page.value)
    return report
  }

  return { items, total, page, load, create, refreshOne, retry }
})
