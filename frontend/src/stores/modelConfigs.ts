import { ref } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'
import type { ModelConfigItem } from '@/types/models'

export const useModelConfigsStore = defineStore('modelConfigs', () => {
  const items = ref<ModelConfigItem[]>([])
  const testingId = ref<string | null>(null)

  async function load() {
    items.value = await api.listModelConfigs()
  }

  async function create(payload: Record<string, unknown>) {
    const created = await api.createModelConfig(payload)
    await load()
    return created
  }

  async function update(id: string, payload: Record<string, unknown>) {
    const updated = await api.updateModelConfig(id, payload)
    await load()
    return updated
  }

  async function test(id: string) {
    testingId.value = id
    try {
      const res = await api.testModelConfig(id)
      await load()
      return res
    } finally {
      testingId.value = null
    }
  }

  async function activate(id: string) {
    const res = await api.activateModelConfig(id)
    await load()
    return res
  }

  async function deactivate(id: string) {
    const res = await api.deactivateModelConfig(id)
    await load()
    return res
  }

  return { items, testingId, load, create, update, test, activate, deactivate }
})
