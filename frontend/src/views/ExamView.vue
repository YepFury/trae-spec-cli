<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useExamStore } from '@/stores/exam'
import { ApiError } from '@/api/client'
import { COPY } from '@/utils/copy'
import { DIFFICULTY_LABELS, QUESTION_TYPE_LABELS } from '@/types/enums'
import type { QuestionType } from '@/types/enums'
import { STORAGE_KEYS, getLocal, removeLocal, setLocal } from '@/utils/storage'

import { formatDuration } from '@/utils/datetime'
import { toast } from '@/utils/toast'

const route = useRoute()
const router = useRouter()
const exam = useExamStore()
const paperId = computed(() => String(route.params.paperId))
const answers = ref<Record<string, string | null>>({})
const error = ref('')
const remainingMs = ref(0)
let timer: ReturnType<typeof setInterval> | null = null
let submittedAuto = false

const draftKey = computed(() => (exam.attempt ? `${STORAGE_KEYS.examDraftPrefix}${exam.attempt.id}` : ''))
const displayTime = computed(() => formatDuration(remainingMs.value))

function persistDraft() {
  if (draftKey.value) setLocal(draftKey.value, JSON.stringify(answers.value))
}

function setAnswer(qid: string, value: string | null) {
  answers.value = { ...answers.value, [qid]: value }
  persistDraft()
}

function updateRemaining() {
  if (!exam.attempt?.started_at) return
  const start = new Date(exam.attempt.started_at).getTime()
  const limit = 2 * 3600 * 1000
  remainingMs.value = Math.max(0, limit - (Date.now() - start))
  if (remainingMs.value <= 0 && !submittedAuto) {
    submittedAuto = true
    void submit(true)
  }
}

async function load() {
  try {
    const attempt = await exam.start(paperId.value)
    setLocal(`${STORAGE_KEYS.lastAttemptPrefix}${paperId.value}`, attempt.id)
    answers.value = { ...exam.answers }
    const raw = getLocal(`${STORAGE_KEYS.examDraftPrefix}${attempt.id}`)
    if (raw) {
      try {
        const parsed = JSON.parse(raw) as Record<string, string | null>
        answers.value = { ...answers.value, ...parsed }
      } catch {
        /* ignore invalid */
      }
    }
    updateRemaining()
    timer = setInterval(updateRemaining, 1000)
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : COPY.msg_network_error
  }
}

async function submit(auto = false) {
  if (!exam.attempt) return
  if (!auto && !window.confirm('确定提交本次作答吗？')) return
  try {
    exam.answers = { ...answers.value }
    await exam.submit()
    if (draftKey.value) removeLocal(draftKey.value)
    toast.success(auto ? '答题超时，已自动提交' : '已提交，正在判卷')
    await router.push('/papers')
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

async function abandon() {
  if (!exam.attempt) return
  if (!window.confirm(COPY.msg_abandon_confirm)) return
  try {
    await exam.abandon()
    if (draftKey.value) removeLocal(draftKey.value)
    await router.push({ path: `/papers/${paperId.value}/result`, query: { attempt: exam.attempt.id } })
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

watch(
  () => exam.attempt?.id,
  (id) => {
    if (id) exam.answers = { ...exam.answers, ...answers.value }
  },
)

onMounted(load)
onUnmounted(() => {
  if (timer) clearInterval(timer)
})
</script>

<template>
  <div>
    <div class="card row">
      <h2>考试</h2>
      <span>剩余时间：<strong data-testid="remaining-time">{{ displayTime }}</strong></span>
      <span v-if="exam.attempt" class="muted">开始时间：{{ exam.attempt.started_at }}</span>
    </div>

    <p v-if="error" class="flash" role="alert">{{ error }}</p>
    <div v-if="!exam.attempt && !error" class="muted">加载中…</div>

    <template v-if="exam.attempt">
      <div
        v-for="q in exam.attempt.questions"
        :key="q.id"
        class="question-card"
        :class="{ selected: q.type === 'short_answer' ? Boolean(answers[q.id]) : false }"
        :data-question-id="q.id"
      >
        <div class="row">
          <strong>{{ q.order_index + 1 }}.</strong>
          <span class="badge">{{ QUESTION_TYPE_LABELS[q.type as QuestionType] }}</span>
          <span class="badge">{{ DIFFICULTY_LABELS[q.difficulty] }}</span>
        </div>
        <p>{{ q.content }}</p>

        <template v-if="q.type === 'single_choice'">
          <label
            v-for="opt in q.options || []"
            :key="opt.key"
            class="option question-card"
            :class="{ selected: answers[q.id] === opt.key }"
            :aria-selected="answers[q.id] === opt.key"
          >
            <input
              type="radio"
              :name="q.id"
              :value="opt.key"
              :checked="answers[q.id] === opt.key"
              @change="setAnswer(q.id, opt.key)"
            />
            <span v-if="answers[q.id] === opt.key" aria-hidden="true">✓</span>
            <span>{{ opt.key }}. {{ opt.text }}</span>
          </label>
        </template>
        <template v-else-if="q.type === 'true_false'">
          <label
            v-for="opt in q.options || []"
            :key="opt.key"
            class="option question-card"
            :class="{ selected: answers[q.id] === opt.key }"
            :aria-selected="answers[q.id] === opt.key"
          >
            <input
              type="radio"
              :name="q.id"
              :value="opt.key"
              :checked="answers[q.id] === opt.key"
              @change="setAnswer(q.id, opt.key)"
            />
            <span v-if="answers[q.id] === opt.key" aria-hidden="true">✓</span>
            <span>{{ opt.text }}</span>
          </label>
        </template>
        <template v-else>
          <textarea
            class="textarea"
            :value="answers[q.id] ?? ''"
            aria-label="简答题作答"
            @input="setAnswer(q.id, ($event.target as HTMLTextAreaElement).value)"
          />
        </template>
      </div>

      <div class="card row">
        <button type="button" class="btn danger" data-testid="abandon-btn" @click="abandon">放弃</button>
        <button type="button" class="btn primary" data-testid="submit-btn" @click="submit(false)">提交</button>
      </div>
    </template>
  </div>
</template>
