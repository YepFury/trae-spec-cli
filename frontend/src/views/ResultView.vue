<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useExamStore } from '@/stores/exam'
import { ApiError } from '@/api/client'
import { feedbackAnswer } from '@/api'
import ResultDonut from '@/components/papers/ResultDonut.vue'
import FeedbackDialog, { type FeedbackPayload } from '@/components/learning/FeedbackDialog.vue'
import type { QuestionResult } from '@/types/models'
import { formatDuration } from '@/utils/datetime'
import { COPY } from '@/utils/copy'
import { toast } from '@/utils/toast'

const route = useRoute()
const router = useRouter()
const exam = useExamStore()
const loading = ref(true)
const grading = ref(false)
const error = ref('')
const expanded = ref<Record<string, boolean>>({})
const feedbackTarget = ref<QuestionResult | null>(null)
let pollTimer: ReturnType<typeof setInterval> | null = null

function toggle(qid: string) {
  expanded.value = { ...expanded.value, [qid]: !expanded.value[qid] }
}

async function submitQuestionFeedback(payload: FeedbackPayload) {
  if (!feedbackTarget.value || !attemptId.value) return
  await feedbackAnswer(attemptId.value, feedbackTarget.value.id, {
    field_name: payload.field_name,
    reason: payload.reason || undefined,
    corrected_value: payload.corrected_value || undefined,
  })
  toast.success('反馈已提交')
}

const paperId = computed(() => String(route.params.paperId))
const attemptId = computed(() => {
  const q = route.query.attempt
  return (typeof q === 'string' && q) || exam.attempt?.id || ''
})

async function loadResult() {
  if (!attemptId.value) {
    error.value = '缺少作答记录，请重新进入考试'
    loading.value = false
    return
  }
  try {
    await exam.loadResult(attemptId.value)
    grading.value = false
    loading.value = false
    error.value = ''
    if (pollTimer) {
      clearInterval(pollTimer)
      pollTimer = null
    }
  } catch (err) {
    if (err instanceof ApiError && err.status === 409) {
      grading.value = true
      loading.value = false
      if (!pollTimer) {
        pollTimer = setInterval(loadResult, 1000)
      }
    } else {
      loading.value = false
      error.value = err instanceof ApiError ? err.message : COPY.msg_network_error
    }
  }
}

function startAgain() {
  void router.push(`/papers/${paperId.value}/exam`)
}

onMounted(loadResult)
onUnmounted(() => {
  if (pollTimer) clearInterval(pollTimer)
})
</script>

<template>
  <div>
    <div class="row" style="margin-bottom: 12px">
      <h2>考试结果</h2>
      <RouterLink to="/papers" class="btn">返回测评列表</RouterLink>
      <button type="button" class="btn" @click="startAgain">重新考试</button>
    </div>
    <div v-if="loading" class="muted">加载中…</div>
    <div v-if="grading" class="card" data-testid="grading-state">
      <p>{{ COPY.msg_generation_failed.includes('生成') ? '判卷中，请稍候…' : '判卷中' }}</p>
    </div>
    <p v-if="error" class="flash" role="alert">{{ error }}</p>

    <template v-if="exam.result">
      <div class="card row">
        <ResultDonut :score="exam.result.score" />
        <div class="stack">
          <p>答对：<strong>{{ exam.result.correct_count }}</strong> 题</p>
          <p>答错：<strong>{{ exam.result.wrong_count }}</strong> 题</p>
          <p>作答耗时：<strong>{{ formatDuration(exam.result.duration_ms) }}</strong></p>
          <p v-if="exam.result.abandoned" class="badge">放弃作答</p>
          <p v-if="exam.result.timeout_flag" class="badge">超时自动提交</p>
        </div>
      </div>

      <div class="card">
        <h3>逐题解析与 AI 点评</h3>
        <div v-for="q in exam.result.questions" :key="q.id" class="question-card" :data-question-id="q.id">
          <div class="row">
            <strong>{{ q.order_index + 1 }}. {{ q.content }}</strong>
            <span class="badge">{{ q.is_correct ? '正确' : '错误' }}</span>
            <span class="badge">得分 {{ q.score ?? 0 }} / {{ q.max_score }}</span>
            <span v-if="q.ai_comment?.review_required" class="badge gold">需人工复核</span>
            <button
              type="button"
              class="btn"
              :aria-expanded="Boolean(expanded[q.id])"
              data-testid="toggle-answer"
              @click="toggle(q.id)"
            >
              {{ expanded[q.id] ? '收起' : '展开解析' }}
            </button>
          </div>
          <div v-if="expanded[q.id]" data-testid="answer-detail">
            <p>我的答案：{{ q.user_answer ?? '未作答' }}</p>
            <p>正确答案：{{ q.standard_answer }}</p>
            <div v-if="q.ai_comment" class="citation">
              <p>得分：{{ q.ai_comment.score }} / {{ q.ai_comment.max_score }}</p>
              <p>正确点：{{ q.ai_comment.correct_points.join('；') || '--' }}</p>
              <p>不足点：{{ q.ai_comment.weak_points.join('；') || '--' }}</p>
              <p>改进建议：{{ q.ai_comment.improvement || '--' }}</p>
            </div>
            <button
              type="button"
              class="btn"
              data-testid="question-feedback"
              @click="feedbackTarget = q"
            >
              反馈有误
            </button>
          </div>
        </div>
      </div>

      <div class="card">
        <h3>历史测评记录</h3>
        <table class="table">
          <thead>
            <tr>
              <th>时间</th>
              <th>状态</th>
              <th>分数</th>
              <th>耗时</th>
              <th>备注</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="h in exam.result.history" :key="h.id">
              <td>{{ h.submitted_at || h.created_at }}</td>
              <td>{{ h.status }}</td>
              <td>{{ h.status === 'completed' ? (h.score ?? '--') : '--' }}</td>
              <td>{{ formatDuration(h.duration_ms) }}</td>
              <td>
                <span v-if="h.abandoned" class="badge">放弃</span>
                <span v-if="h.timeout_flag" class="badge">超时</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <FeedbackDialog
      v-if="feedbackTarget"
      title="反馈逐题点评"
      :fields="['ai_comment', 'standard_answer']"
      :submit="submitQuestionFeedback"
      @close="feedbackTarget = null"
    />
  </div>
</template>
