import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'
import type { ChatMessage, ChatSession, LearningDocument } from '@/types/models'
import { COPY } from '@/utils/copy'

export const useLearningStore = defineStore('learning', () => {
  const documents = ref<LearningDocument[]>([])
  const sessions = ref<ChatSession[]>([])
  const currentSession = ref<ChatSession | null>(null)
  const messages = ref<ChatMessage[]>([])
  const selectedDocumentId = ref<string>('')
  const apiEnabled = ref(false)
  const sending = ref(false)
  const streamingText = ref('')
  const lockNotice = ref('')

  const isLocked = computed(() => Boolean(lockNotice.value))

  async function loadDocuments() {
    documents.value = await api.learningDocuments()
  }

  async function loadSessions() {
    const page = await api.listSessions(1, 50)
    sessions.value = page.items
  }

  async function createSession() {
    if (!currentSession.value) {
      // guest must choose a document; admin may leave empty for ordinary chat
      const payload = {
        selected_document_id: selectedDocumentId.value || null,
        api_enabled: selectedDocumentId.value ? apiEnabled.value : false,
      }
      const created = await api.createSession(payload)
      currentSession.value = created
      messages.value = []
      lockNotice.value = ''
      await loadSessions()
      return created
    }
    const payload = {
      selected_document_id: selectedDocumentId.value || null,
      api_enabled: selectedDocumentId.value ? apiEnabled.value : false,
    }
    const created = await api.createSession(payload)
    currentSession.value = created
    messages.value = []
    lockNotice.value = ''
    await loadSessions()
    return created
  }

  async function switchSession(id: string) {
    const detail = await api.getSession(id)
    currentSession.value = detail
    messages.value = detail.messages
    selectedDocumentId.value = detail.selected_document_id || ''
    apiEnabled.value = detail.api_enabled
    lockNotice.value = detail.source_deleted ? COPY.msg_source_deleted : ''
  }

  function onDocumentChange(newDocId: string) {
    selectedDocumentId.value = newDocId
    if (currentSession.value && currentSession.value.selected_document_id !== (newDocId || null)) {
      lockNotice.value = COPY.msg_switch_doc
    } else if (currentSession.value && newDocId === currentSession.value.selected_document_id) {
      lockNotice.value = ''
    }
  }

  async function send(question: string, streamFn?: (q: string) => Promise<ChatMessage>) {
    if (!currentSession.value) throw new Error('no session')
    sending.value = true
    streamingText.value = ''
    try {
      if (streamFn) {
        const msg = await streamFn(question)
        messages.value.push(msg)
        await loadSessions()
        return msg
      }
      const res = await api.sendMessage(
        currentSession.value.id,
        question,
        selectedDocumentId.value || undefined,
      )
      const msg: ChatMessage = {
        id: res.message_id,
        question,
        answer: res.answer,
        citations: res.citations,
        confidence: res.confidence,
        versions: res.versions,
        fallback_used: res.fallback_used,
        draft_flag: res.draft_flag,
        created_at: new Date().toISOString(),
      }
      messages.value.push(msg)
      await loadSessions()
      return msg
    } finally {
      sending.value = false
      streamingText.value = ''
    }
  }

  async function patchApiEnabled(value: boolean) {
    if (!currentSession.value) return
    const updated = await api.patchSession(currentSession.value.id, { api_enabled: value })
    apiEnabled.value = value
    currentSession.value = updated
  }

  return {
    documents,
    sessions,
    currentSession,
    messages,
    selectedDocumentId,
    apiEnabled,
    sending,
    streamingText,
    lockNotice,
    isLocked,
    loadDocuments,
    loadSessions,
    createSession,
    switchSession,
    onDocumentChange,
    send,
    patchApiEnabled,
  }
})
