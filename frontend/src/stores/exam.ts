import { ref } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'
import type { AttemptView, ExamResult } from '@/types/models'

export const useExamStore = defineStore('exam', () => {
  const attempt = ref<AttemptView | null>(null)
  const answers = ref<Record<string, string | null>>({})
  const result = ref<ExamResult | null>(null)
  const submitting = ref(false)

  async function start(paperId: string) {
    attempt.value = await api.startAttempt(paperId)
    answers.value = {}
    for (const q of attempt.value.questions) {
      answers.value[q.id] = null
    }
    return attempt.value
  }

  async function loadAttempt(attemptId: string) {
    attempt.value = await api.getAttempt(attemptId)
    for (const q of attempt.value.questions) {
      if (!(q.id in answers.value)) answers.value[q.id] = null
    }
    return attempt.value
  }

  function setAnswer(questionId: string, value: string | null) {
    answers.value = { ...answers.value, [questionId]: value }
  }

  async function submit() {
    if (!attempt.value) return
    submitting.value = true
    try {
      const payload = Object.entries(answers.value).map(([question_id, user_answer]) => ({
        question_id,
        user_answer,
      }))
      return await api.submitAttempt(attempt.value.id, payload)
    } finally {
      submitting.value = false
    }
  }

  async function abandon() {
    if (!attempt.value) return
    return api.abandonAttempt(attempt.value.id)
  }

  async function loadResult(attemptId: string) {
    result.value = await api.getResult(attemptId)
    return result.value
  }

  async function regrade(attemptId: string) {
    return api.regradeAttempt(attemptId)
  }

  return { attempt, answers, result, submitting, start, loadAttempt, setAnswer, submit, abandon, loadResult, regrade }
})
