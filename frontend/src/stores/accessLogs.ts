import { ref } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'
import type { AccessLogItem } from '@/types/models'

export const useAccessLogsStore = defineStore('accessLogs', () => {
  const items = ref<AccessLogItem[]>([])
  const total = ref(0)
  const page = ref(1)
  const filters = ref<{ date_from?: string; date_to?: string; mode?: string }>({})

  async function load(p = 1, pageSize = 20) {
    const res = await api.listAccessLogs({ ...filters.value, page: p, page_size: pageSize })
    items.value = res.items
    total.value = res.total
    page.value = res.page
  }

  return { items, total, page, filters, load }
})
