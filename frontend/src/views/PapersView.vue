<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import * as api from '@/api'
import { usePapersStore } from '@/stores/papers'
import { usePolling } from '@/composables/usePolling'
import { ApiError } from '@/api/client'
import StatusTag from '@/components/common/StatusTag.vue'
import type { LearningDocument } from '@/types/models'
import { COPY } from '@/utils/copy'
import { formatBeijing } from '@/utils/datetime'
import { STORAGE_KEYS, getLocal } from '@/utils/storage'
import { toast } from '@/utils/toast'

const router = useRouter()
const store = usePapersStore()
const documents = ref<LearningDocument[]>([])
const selectedDocs = ref<string[]>([])
const questionCount = ref(10)
const typeCounts = ref({ single_choice: 5, true_false: 3, short_answer: 2 })
const formError = ref('')
const creating = ref(false)

function defaultCounts(total: number) {
  const weights = [
    ['single_choice', 0.5],
    ['true_false', 0.3],
    ['short_answer', 0.2],
  ] as const
  const raw = weights.map(([k, w]) => [k, total * w] as const)
  const floors: Record<string, number> = {}
  let used = 0
  for (const [k, v] of raw) {
    floors[k] = Math.floor(v)
    used += floors[k]
  }
  let remainder = total - used
  const order = [...weights].sort((a, b) => {
    const ra = (total * a[1]) % 1
    const rb = (total * b[1]) % 1
    if (rb !== ra) return rb - ra
    return weights.findIndex((w) => w[0] === a[0]) - weights.findIndex((w) => w[0] === b[0])
  })
  for (const [k] of order) {
    if (remainder <= 0) break
    floors[k] += 1
    remainder -= 1
  }
  return floors as { single_choice: number; true_false: number; short_answer: number }
}

watch(questionCount, (n) => {
  if (Number.isFinite(n) && n >= 1 && n <= 50) {
    typeCounts.value = defaultCounts(n)
  }
})

const sumCounts = computed(
  () => typeCounts.value.single_choice + typeCounts.value.true_false + typeCounts.value.short_answer,
)
const countsValid = computed(
  () =>
    Number.isInteger(questionCount.value) &&
    questionCount.value >= 1 &&
    questionCount.value <= 50 &&
    typeCounts.value.single_choice >= 0 &&
    typeCounts.value.true_false >= 0 &&
    typeCounts.value.short_answer >= 0 &&
    sumCounts.value === questionCount.value,
)

function isActive(status: string) {
  return status === 'generating' || status === 'grading'
}

function lastAttemptId(paperId: string): string | null {
  return getLocal(`${STORAGE_KEYS.lastAttemptPrefix}${paperId}`)
}

function viewResult(paperId: string) {
  const attemptId = lastAttemptId(paperId)
  if (attemptId) {
    void router.push({ path: `/papers/${paperId}/result`, query: { attempt: attemptId } })
  }
}

const poller = usePolling(async () => {
  const active = store.items.filter((p) => isActive(p.status))
  if (!active.length) return true
  for (const p of active) await store.refreshOne(p.id)
  return !store.items.some((p) => isActive(p.status))
})

function maybePoll() {
  if (store.items.some((p) => isActive(p.status))) poller.start()
}

async function loadAll() {
  try {
    const [docs, _papers] = await Promise.all([api.learningDocuments(), store.load(1)])
    documents.value = docs
    void _papers
    maybePoll()
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

async function submit() {
  formError.value = ''
  if (!selectedDocs.value.length) {
    formError.value = '请至少选择 1 份完成资料'
    return
  }
  if (!countsValid.value) {
    formError.value = COPY.msg_type_counts_sum
    return
  }
  creating.value = true
  try {
    await store.create({
      document_ids: selectedDocs.value,
      question_count: questionCount.value,
      type_counts: typeCounts.value,
    })
    toast.success('已创建试卷，正在生成题目')
    maybePoll()
  } catch (err) {
    formError.value = err instanceof ApiError ? err.message : COPY.msg_network_error
  } finally {
    creating.value = false
  }
}

async function regenerate(id: string) {
  try {
    await store.regenerate(id)
    maybePoll()
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

function toggleDoc(id: string) {
  selectedDocs.value = selectedDocs.value.includes(id)
    ? selectedDocs.value.filter((d) => d !== id)
    : [...selectedDocs.value, id]
}

onMounted(loadAll)
</script>

<template>
  <div>
    <div class="card">
      <h2>创建试卷</h2>
      <p v-if="!documents.length" class="muted">{{ COPY.msg_no_document }}</p>
      <div class="stack">
        <div class="row">
          <strong>选择资料（仅完成）：</strong>
          <label v-for="d in documents" :key="d.id" class="option">
            <input
              type="checkbox"
              :checked="selectedDocs.includes(d.id)"
              :data-testid="`paper-doc-${d.id}`"
              @change="toggleDoc(d.id)"
            />
            {{ d.file_name }}
          </label>
        </div>
        <div class="row">
          <label for="paper-count">题数（1–50）</label>
          <input
            id="paper-count"
            v-model.number="questionCount"
            class="input"
            type="number"
            min="1"
            max="50"
            style="width: 90px"
            data-testid="paper-count"
          />
          <label>选择</label>
          <input
            v-model.number="typeCounts.single_choice"
            class="input"
            type="number"
            min="0"
            style="width: 80px"
            aria-label="选择题数量"
            data-testid="type-single"
          />
          <label>判断</label>
          <input
            v-model.number="typeCounts.true_false"
            class="input"
            type="number"
            min="0"
            style="width: 80px"
            aria-label="判断题数量"
            data-testid="type-truefalse"
          />
          <label>简答</label>
          <input
            v-model.number="typeCounts.short_answer"
            class="input"
            type="number"
            min="0"
            style="width: 80px"
            aria-label="简答题数量"
            data-testid="type-short"
          />
          <span class="muted">合计 {{ sumCounts }} / {{ questionCount }}</span>
        </div>
        <p v-if="formError" class="flash" role="alert">{{ formError }}</p>
        <div>
          <button type="button" class="btn primary" :disabled="creating || !countsValid" @click="submit">
            创建试卷
          </button>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="row">
        <h3>试卷列表</h3>
        <button type="button" class="btn" @click="loadAll">刷新</button>
        <span v-if="poller.errorMessage.value" class="flash">{{ poller.errorMessage.value }}</span>
      </div>
      <p v-if="!store.items.length" class="muted">暂无试卷，请先创建。</p>
      <table v-else class="table">
        <thead>
          <tr>
            <th>试卷</th>
            <th>资料数</th>
            <th>题数</th>
            <th>状态</th>
            <th>分数</th>
            <th>创建时间</th>
            <th>失败原因</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in store.items" :key="p.id">
            <td>试卷 {{ p.id.slice(0, 8) }}</td>
            <td>{{ p.document_count ?? p.requested_question_count }}</td>
            <td>{{ p.question_count ?? p.requested_question_count }}</td>
            <td><StatusTag :status="p.status" kind="paper" /></td>
            <td>{{ p.status === 'completed' && p.score !== null ? p.score : '--' }}</td>
            <td>{{ formatBeijing(p.created_at) }}</td>
            <td>{{ p.fail_reason || '--' }}</td>
            <td class="row">
              <button
                v-if="p.status === 'generated' || p.status === 'completed'"
                type="button"
                class="btn primary"
                data-testid="start-exam"
                @click="router.push(`/papers/${p.id}/exam`)"
              >
                进入考试
              </button>
              <button
                v-if="p.status === 'generation_failed' || p.status === 'generated'"
                type="button"
                class="btn"
                @click="regenerate(p.id)"
              >
                重新生成
              </button>
              <button
                v-if="p.status === 'completed' && lastAttemptId(p.id)"
                type="button"
                class="btn"
                data-testid="view-result"
                @click="viewResult(p.id)"
              >
                查看结果
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
