<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useAppStore } from '@/stores/app'
import { useLearningStore } from '@/stores/learning'
import { useSseChat } from '@/composables/useSseChat'
import { ApiError } from '@/api/client'
import { feedbackMessage, learningChunk } from '@/api'
import CitationList from '@/components/learning/CitationList.vue'
import FeedbackDialog, { type FeedbackPayload } from '@/components/learning/FeedbackDialog.vue'
import type { Citation, SseDonePayload } from '@/types/api'
import type { ChatMessage } from '@/types/models'
import { COPY } from '@/utils/copy'
import { toast } from '@/utils/toast'

const auth = useAuthStore()
const app = useAppStore()
const learning = useLearningStore()
const sse = useSseChat()

const question = ref('')
const pendingCitations = ref<Citation[]>([])
const sending = ref(false)
const feedbackTarget = ref<ChatMessage | null>(null)
const chunkView = ref<{
  documentId: string
  chunkId: string
  content: string
  pageOrSection: string | null
} | null>(null)

async function openChunk(documentId: string, chunkId: string) {
  try {
    const data = await learningChunk(documentId, chunkId)
    chunkView.value = {
      documentId,
      chunkId,
      content: data.content,
      pageOrSection: data.page_or_section,
    }
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

const messages = computed(() => learning.messages)
const hasDocuments = computed(() => learning.documents.length > 0)

async function init() {
  try {
    await app.bootstrap()
    await auth.ensureLoaded()
    await learning.loadDocuments()
    await learning.loadSessions()
    if (learning.selectedDocumentId === '' && learning.documents.length) {
      learning.selectedDocumentId = learning.documents[0].id
    }
    const chunkParam = new URLSearchParams(window.location.search).get('chunk')
    if (chunkParam && chunkParam.includes(':')) {
      const [docId, chunkId] = chunkParam.split(':')
      if (docId && chunkId) await openChunk(docId, chunkId)
    }
  } catch {
    toast.error(COPY.msg_network_error)
  }
}

async function newConversation() {
  try {
    if (!auth.isAdmin && !learning.selectedDocumentId) {
      toast.error(COPY.msg_no_document)
      return
    }
    if (auth.isAdmin && learning.selectedDocumentId === '' && learning.lockNotice) {
      learning.lockNotice = ''
    }
    await learning.createSession()
    if (learning.lockNotice) learning.lockNotice = ''
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

function onDocChange(event: Event) {
  const value = (event.target as HTMLSelectElement).value
  learning.onDocumentChange(value)
}

async function onApiToggle(event: Event) {
  const value = (event.target as HTMLInputElement).checked
  try {
    if (learning.currentSession) {
      await learning.patchApiEnabled(value)
    } else {
      learning.apiEnabled = value
    }
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

async function send() {
  const q = question.value.trim()
  if (!q || sending.value) return
  if (!learning.currentSession) {
    try {
      await newConversation()
    } catch {
      return
    }
  }
  if (!learning.currentSession) return
  sending.value = true
  pendingCitations.value = []
  try {
    const done = await sse.send(learning.currentSession.id, q, {
      onCitations: (c) => {
        pendingCitations.value = c
      },
      onError: (e) => {
        toast.error(e.message || COPY.msg_ai_unavailable)
      },
    })
    if (done) {
      const donePayload = done as SseDonePayload
      const msg: ChatMessage = {
        id: donePayload.message_id,
        session_id: learning.currentSession.id,
        question: q,
        answer: sse.streamedText.value || COPY.msg_no_hit,
        citations: pendingCitations.value,
        confidence: donePayload.confidence,
        versions: donePayload.versions,
        fallback_used: donePayload.fallback_used,
        draft_flag: donePayload.draft_flag,
        created_at: new Date().toISOString(),
      }
      learning.messages.push(msg)
      question.value = ''
      await learning.loadSessions()
    }
  } catch (err) {
    if ((err as Error).name !== 'AbortError') {
      toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
    }
  } finally {
    sending.value = false
  }
}

async function switchHistory(id: string) {
  try {
    await learning.switchSession(id)
  } catch {
    toast.error(COPY.msg_network_error)
  }
}

function openFeedback(message: ChatMessage) {
  feedbackTarget.value = message
}

async function submitFeedback(payload: FeedbackPayload) {
  if (!feedbackTarget.value) return
  await feedbackMessage(feedbackTarget.value.id, {
    field_name: payload.field_name,
    reason: payload.reason || undefined,
    corrected_value: payload.corrected_value || undefined,
  })
  toast.success('反馈已提交')
}

onMounted(init)
</script>

<template>
  <div>
    <div class="card row">
      <button type="button" class="btn primary" data-testid="new-conversation" @click="newConversation">
        新建对话
      </button>
      <label for="doc-select">资料</label>
      <select
        id="doc-select"
        class="select"
        :value="learning.selectedDocumentId"
        data-testid="document-select"
        @change="onDocChange"
      >
        <option v-if="auth.isAdmin" value="">普通对话</option>
        <option v-if="!auth.isAdmin && !learning.selectedDocumentId" value="">请选择资料</option>
        <option v-for="d in learning.documents" :key="d.id" :value="d.id">{{ d.file_name }}</option>
      </select>
      <label v-if="auth.isAdmin" class="option">
        <input
          type="checkbox"
          :checked="learning.apiEnabled"
          data-testid="api-switch"
          @change="onApiToggle"
        />
        接入大模型 API
      </label>
      <span v-if="!auth.isAdmin" class="muted">访客模式：仅支持已上传资料检索问答</span>
    </div>

    <div v-if="!hasDocuments && !auth.isAdmin" class="card">
      <p>{{ COPY.msg_no_document }}</p>
      <p class="muted">请联系管理员上传资料。</p>
    </div>
    <div v-else-if="!hasDocuments && auth.isAdmin" class="card">
      <p>{{ COPY.msg_no_document }}</p>
      <RouterLink to="/documents" class="btn">前往资料库上传</RouterLink>
    </div>

    <div v-else class="card">
      <div class="row" style="margin-bottom: 12px" data-testid="history-section">
        <strong>历史会话</strong>
        <button
          v-for="s in learning.sessions"
          :key="s.id"
          type="button"
          class="btn"
          :class="{ primary: learning.currentSession?.id === s.id }"
          data-testid="history-session"
          @click="switchHistory(s.id)"
        >
          {{ s.selected_document_name || '普通对话' }}（{{ s.message_count }}）
          <template v-if="s.source_deleted">· 来源已删除</template>
        </button>
        <span v-if="!learning.sessions.length" class="muted">暂无历史会话</span>
      </div>

      <div v-if="learning.lockNotice" class="flash" role="alert" data-testid="lock-notice">
        {{ learning.lockNotice }}
      </div>

      <div v-if="!learning.currentSession" class="muted">
        点击「新建对话」开始提问。
      </div>

      <div v-for="m in messages" :key="m.id" class="chat-message">
        <p><strong>问：</strong>{{ m.question }}</p>
        <p><strong>答：</strong>{{ m.answer }}</p>
        <p v-if="m.draft_flag" class="badge gold">{{ COPY.msg_draft }}</p>
        <p v-if="m.fallback_used" class="muted">已使用内置兜底模型</p>
        <CitationList :citations="m.citations" />
        <div class="row" style="margin-top: 6px">
          <button
            v-if="m.citations.length"
            type="button"
            class="btn"
            data-testid="view-citation"
            @click="openChunk(m.citations[0].document_id, m.citations[0].chunk_id)"
          >
            查看引用原文
          </button>
          <button type="button" class="btn" data-testid="feedback-btn" @click="openFeedback(m)">
            反馈有误
          </button>
        </div>
      </div>

      <div v-if="sse.streamedText.value && sending" class="chat-message">
        <p><strong>答（生成中）：</strong>{{ sse.streamedText.value }}</p>
      </div>

      <form class="row" style="margin-top: 12px" @submit.prevent="send">
        <input
          v-model="question"
          class="input"
          style="flex: 1; min-width: 240px"
          placeholder="请输入问题"
          aria-label="问题输入框"
          :disabled="learning.isLocked || sending"
          data-testid="question-input"
        />
        <button
          type="submit"
          class="btn primary"
          :disabled="learning.isLocked || sending || !question.trim()"
          data-testid="send-button"
        >
          发送
        </button>
      </form>
    </div>

    <div v-if="chunkView" class="modal-mask" role="dialog" aria-modal="true" aria-label="引用原文">
      <div class="modal" data-testid="chunk-viewer">
        <h2>引用原文</h2>
        <p class="muted">
          资料 {{ chunkView.documentId.slice(0, 8) }} · 片段 {{ chunkView.chunkId.slice(0, 8) }}
          <template v-if="chunkView.pageOrSection">· {{ chunkView.pageOrSection }}</template>
        </p>
        <p style="white-space: pre-wrap">{{ chunkView.content }}</p>
        <button type="button" class="btn primary" @click="chunkView = null">返回对话</button>
      </div>
    </div>

    <FeedbackDialog
      v-if="feedbackTarget"
      title="反馈回答问题"
      :submit="submitFeedback"
      @close="feedbackTarget = null"
    />
  </div>
</template>
