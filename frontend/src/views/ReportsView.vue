<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useReportsStore } from '@/stores/reports'
import { usePolling } from '@/composables/usePolling'
import { ApiError } from '@/api/client'
import StatusTag from '@/components/common/StatusTag.vue'
import { downloadReport, previewReport } from '@/api'
import { todayBeijing } from '@/utils/datetime'
import { COPY } from '@/utils/copy'
import { toast } from '@/utils/toast'

const store = useReportsStore()
const dateFrom = ref(todayBeijing())
const dateTo = ref(todayBeijing())
const error = ref('')
const creating = ref(false)

const poller = usePolling(async () => {
  const generating = store.items.filter((r) => r.status === 'generating')
  if (!generating.length) return true
  for (const r of generating) await store.refreshOne(r.id)
  return !store.items.some((r) => r.status === 'generating')
})

function maybePoll() {
  if (store.items.some((r) => r.status === 'generating')) poller.start()
}

async function load() {
  try {
    await store.load(1)
    maybePoll()
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : COPY.msg_network_error
  }
}

async function create() {
  error.value = ''
  if (!dateFrom.value || !dateTo.value) {
    error.value = '请选择日期范围'
    return
  }
  creating.value = true
  try {
    await store.create(dateFrom.value, dateTo.value)
    maybePoll()
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : COPY.msg_network_error
  } finally {
    creating.value = false
  }
}

async function retry(id: string) {
  try {
    await store.retry(id)
    maybePoll()
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

async function doPreview(id: string, fmt: 'md' | 'pdf') {
  try {
    await previewReport(id, fmt)
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

async function doDownload(id: string, fmt: 'md' | 'pdf') {
  try {
    await downloadReport(id, fmt)
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

onMounted(load)
</script>

<template>
  <div>
    <div class="card">
      <h2>学习报告</h2>
      <div class="row">
        <label for="report-from">开始日期</label>
        <input id="report-from" v-model="dateFrom" class="input" type="date" />
        <label for="report-to">结束日期</label>
        <input id="report-to" v-model="dateTo" class="input" type="date" />
        <button type="button" class="btn primary" :disabled="creating" data-testid="create-report" @click="create">
          生成报告
        </button>
        <button type="button" class="btn" @click="load">刷新</button>
      </div>
      <p class="muted">日期范围含首尾，按北京时间自然日；范围内无学习行为不可生成。</p>
      <p v-if="error" class="flash" role="alert">{{ error }}</p>
    </div>

    <div class="card">
      <h3>报告列表</h3>
      <p v-if="!store.items.length" class="muted">暂无报告</p>
      <table v-else class="table">
        <thead>
          <tr>
            <th>报告</th>
            <th>日期范围</th>
            <th>生成时间</th>
            <th>状态</th>
            <th>格式</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in store.items" :key="r.id">
            <td>{{ r.title }}（v{{ r.version }}）</td>
            <td>{{ r.date_from }} ~ {{ r.date_to }}</td>
            <td>{{ r.created_at }}</td>
            <td>
              <StatusTag :status="r.status" kind="report" />
              <span v-if="r.fail_reason" class="flash">（{{ r.fail_reason }}）</span>
            </td>
            <td>{{ r.has_md ? 'MD' : '' }} {{ r.has_pdf ? 'PDF' : '' }}</td>
            <td class="row">
              <template v-if="r.status === 'generated' || (r.status === 'generation_failed' && r.has_md)">
                <button type="button" class="btn" @click="doPreview(r.id, 'md')">预览 MD</button>
                <button type="button" class="btn" @click="doDownload(r.id, 'md')">下载 MD</button>
              </template>
              <template v-if="r.status === 'generated' && r.has_pdf">
                <button type="button" class="btn" @click="doPreview(r.id, 'pdf')">预览 PDF</button>
                <button type="button" class="btn" @click="doDownload(r.id, 'pdf')">下载 PDF</button>
              </template>
              <button
                v-if="r.status === 'generation_failed'"
                type="button"
                class="btn"
                @click="retry(r.id)"
              >
                重试
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
