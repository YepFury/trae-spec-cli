import { getCurrentScope, onScopeDispose, ref, watch } from 'vue'
import type { NoteSaveStatus } from '@/types/enums'
import { STORAGE_KEYS, getLocal, removeLocal, setLocal } from '@/utils/storage'

export interface NoteAutosaveOptions {
  docId: string
  initialContent?: string
  save: (content: string) => Promise<void>
  debounceMs?: number
}

export function useNoteAutosave(options: NoteAutosaveOptions) {
  const debounceMs = options.debounceMs ?? 1500
  const storageKey = `${STORAGE_KEYS.noteDraftPrefix}${options.docId}`
  const content = ref(options.initialContent ?? '')
  const status = ref<NoteSaveStatus>('saved')
  const restored = ref(false)
  let timer: ReturnType<typeof setTimeout> | null = null
  let suppressNext = false

  const draft = getLocal(storageKey)
  if (draft !== null && draft !== content.value) {
    content.value = draft
    restored.value = true
    status.value = 'failed'
  }

  function clearTimer() {
    if (timer) {
      clearTimeout(timer)
      timer = null
    }
  }

  async function flush() {
    clearTimer()
    if (!content.value && status.value === 'saved') return
    status.value = 'saving'
    const snapshot = content.value
    try {
      await options.save(snapshot)
      status.value = 'saved'
      removeLocal(storageKey)
    } catch {
      status.value = 'failed'
      setLocal(storageKey, snapshot)
    }
  }

  watch(
    content,
    (value) => {
      if (suppressNext) {
        suppressNext = false
        return
      }
      setLocal(storageKey, value)
      status.value = 'saving'
      clearTimer()
      timer = setTimeout(() => {
        void flush()
      }, debounceMs)
    },
    { flush: 'sync' },
  )

  function setContent(value: string) {
    content.value = value
  }

  function retry() {
    void flush()
  }

  if (getCurrentScope()) {
    onScopeDispose(() => {
      if (timer) {
        void flush()
      }
    })
  }

  return { content, status, restored, setContent, retry, flush, storageKey }
}
