<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useProgressStore } from '@/stores/progress'
import { ApiError } from '@/api/client'
import MasteryRadar from '@/components/progress/MasteryRadar.vue'
import NoteEditor from '@/components/documents/NoteEditor.vue'
import { LEVEL_LABELS } from '@/types/enums'
import { COPY } from '@/utils/copy'
import { toast } from '@/utils/toast'

const store = useProgressStore()
const error = ref('')
const selectedDocId = ref('')
const noteInitial = ref<string | null>(null)

const overview = computed(() => store.overview)
const radarPoints = computed(() => overview.value?.knowledge_points ?? [])

async function load() {
  try {
    await store.loadOverview()
    error.value = ''
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : COPY.msg_network_error
  }
}

async function openNote(docId: string) {
  selectedDocId.value = docId
  noteInitial.value = null
  try {
    const note = await store.loadNote(docId)
    noteInitial.value = note.content
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

async function saveNote(content: string) {
  await store.saveNote(selectedDocId.value, content)
}

onMounted(load)
</script>

<template>
  <div>
    <div class="row" style="margin-bottom: 12px">
      <h2>进度 · 学习统计</h2>
      <button type="button" class="btn" @click="load">刷新</button>
    </div>
    <p v-if="error" class="flash" role="alert">{{ error }}</p>
    <p class="muted">口径说明：掌握度按最近 3 次包含该知识点的测评得分率加权；掌握份数要求资料全部知识点掌握度 ≥80；薄弱点为掌握度 &lt;60。</p>

    <template v-if="overview">
      <div class="grid-5 card">
        <div class="stat-card">
          <div class="muted">资料总数</div>
          <strong data-testid="card-documents">{{ overview.cards.documents_total }}</strong>
        </div>
        <div class="stat-card">
          <div class="muted">掌握份数</div>
          <strong>{{ overview.cards.mastered_documents }}</strong>
        </div>
        <div class="stat-card">
          <div class="muted">学习次数</div>
          <strong>{{ overview.cards.learning_count }}</strong>
        </div>
        <div class="stat-card">
          <div class="muted">平均分</div>
          <strong>{{ overview.cards.average_score ?? '--' }}</strong>
        </div>
        <div class="stat-card">
          <div class="muted">薄弱点个数</div>
          <strong data-testid="card-weak">{{ overview.cards.weak_points_count }}</strong>
        </div>
      </div>

      <div class="row" style="align-items: flex-start">
        <div style="flex: 1; min-width: 280px">
          <MasteryRadar :points="radarPoints" />
        </div>
        <div class="card" style="flex: 1; min-width: 280px">
          <h3>知识点列表</h3>
          <p v-if="!overview.knowledge_points.length" class="muted">暂无知识点，请先完成资料解析与测评。</p>
          <table v-else class="table">
            <thead>
              <tr>
                <th>知识点</th>
                <th>掌握度</th>
                <th>等级</th>
                <th>所属资料</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="kp in overview.knowledge_points" :key="kp.normalized_name">
                <td>{{ kp.name }}</td>
                <td>
                  <progress :value="kp.mastery" max="100" /> {{ kp.mastery }}
                </td>
                <td>{{ LEVEL_LABELS[kp.level] }}</td>
                <td>{{ kp.document_names.join('、') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <h3>薄弱知识点</h3>
        <p v-if="!overview.weak_points.length" class="muted">暂无薄弱知识点</p>
        <ul v-else>
          <li v-for="wp in overview.weak_points" :key="wp.normalized_name">
            <strong>{{ wp.name }}</strong>（{{ wp.document_names.join('、') }}）：掌握度 {{ wp.mastery }} ——
            {{ wp.advice }}
          </li>
        </ul>
      </div>

      <div class="card">
        <h3>资料详情与笔记</h3>
        <div class="row">
          <button
            v-for="d in overview.documents"
            :key="d.id"
            type="button"
            class="btn"
            :class="{ primary: selectedDocId === d.id }"
            @click="openNote(d.id)"
          >
            {{ d.file_name }}
          </button>
          <span v-if="!overview.documents.length" class="muted">暂无资料</span>
        </div>
        <div v-if="selectedDocId && noteInitial !== null" style="margin-top: 12px">
          <NoteEditor :key="selectedDocId" :doc-id="selectedDocId" :initial-content="noteInitial" :save="saveNote" />
        </div>
      </div>
    </template>
  </div>
</template>
