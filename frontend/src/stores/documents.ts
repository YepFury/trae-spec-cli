import { ref } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'
import type { DocumentItem } from '@/types/models'

export const useDocumentsStore = defineStore('documents', () => {
  const items = ref<DocumentItem[]>([])
  const total = ref(0)
  const page = ref(1)
  const uploading = ref(false)

  async function load(p = 1, pageSize = 20) {
    const res = await api.listDocuments(p, pageSize)
    items.value = res.items
    total.value = res.total
    page.value = res.page
  }

  async function upload(file: File) {
    uploading.value = true
    try {
      const doc = await api.uploadDocument(file)
      await load(1)
      return doc
    } finally {
      uploading.value = false
    }
  }

  async function refreshOne(id: string) {
    const doc = await api.getDocument(id)
    const idx = items.value.findIndex((d) => d.id === id)
    if (idx >= 0) items.value[idx] = doc
    return doc
  }

  async function retry(id: string) {
    await api.retryDocument(id)
    await refreshOne(id)
  }

  async function remove(id: string) {
    await api.deleteDocument(id)
    await load(page.value)
  }

  return { items, total, page, uploading, load, upload, refreshOne, retry, remove }
})
