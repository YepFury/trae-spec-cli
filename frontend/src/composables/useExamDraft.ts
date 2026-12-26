import { ref } from 'vue'
import { STORAGE_KEYS, getLocal, removeLocal, setLocal } from '@/utils/storage'

export function useExamDraft(attemptId: string) {
  const key = `${STORAGE_KEYS.examDraftPrefix}${attemptId}`
  const restored = ref(false)
  const answers = ref<Record<string, string | null>>({})

  const raw = getLocal(key)
  if (raw) {
    try {
      const parsed = JSON.parse(raw) as Record<string, string | null>
      if (parsed && typeof parsed === 'object') {
        answers.value = parsed
        restored.value = true
      }
    } catch {
      /* ignore invalid draft */
    }
  }

  function save(next: Record<string, string | null>) {
    answers.value = next
    setLocal(key, JSON.stringify(next))
  }

  function setAnswer(questionId: string, value: string | null) {
    save({ ...answers.value, [questionId]: value })
  }

  function clear() {
    answers.value = {}
    removeLocal(key)
    restored.value = false
  }

  return { answers, restored, save, setAnswer, clear }
}
