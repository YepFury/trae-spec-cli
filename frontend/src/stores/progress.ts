import { ref } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'
import type { NoteData, ProgressOverview } from '@/types/models'

export const useProgressStore = defineStore('progress', () => {
  const overview = ref<ProgressOverview | null>(null)
  const notes = ref<Record<string, NoteData>>({})

  async function loadOverview() {
    overview.value = await api.getProgressOverview()
    return overview.value
  }

  async function loadNote(docId: string) {
    const note = await api.getNote(docId)
    notes.value = { ...notes.value, [docId]: note }
    return note
  }

  async function saveNote(docId: string, content: string) {
    const note = await api.putNote(docId, content)
    notes.value = { ...notes.value, [docId]: note }
    return note
  }

  async function removeNote(docId: string) {
    await api.deleteNote(docId)
    notes.value = { ...notes.value, [docId]: { document_id: docId, content: '', updated_at: null } }
  }

  return { overview, notes, loadOverview, loadNote, saveNote, removeNote }
})
