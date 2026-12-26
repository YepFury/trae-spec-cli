<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useDocumentsStore } from '@/stores/documents'
import { usePolling } from '@/composables/usePolling'
import { ApiError } from '@/api/client'
import StatusTag from '@/components/common/StatusTag.vue'
import { COPY } from '@/utils/copy'
import { toast } from '@/utils/toast'

const store = useDocumentsStore()
const fileInput = ref<HTMLInputElement | null>(null)
const poller = usePolling(async () => {
  const parsing = store.items.filter((d) => d.status === 'parsing')
  if (!parsing.length) return true
  for (const doc of parsing) {
    await store.refreshOne(doc.id)
  }
  return !store.items.some((d) => d.status === 'parsing')
})

function maybePoll() {
  if (store.items.some((d) => d.status === 'parsing')) poller.start()
}

async function load() {
  try {
    await store.load(1)
    maybePoll()
  } catch (err) {
    toast.error(err instanceof ApiError ? err.message : COPY.msg_network_error)
  }
}

function validateFile(file: File): string | null {
  const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase()
  if (!['.pdf', '.ppt', '.pptx', '.md'].includes(ext)) return COPY.msg_file_type
  if (file.size === 0) return COPY.msg_file_empty
  if (file.size > 50 * 1024 * 1024) return COPY.msg_file_size
  return null
}

async function handleFiles(files: FileList | null) {
  if (!files || files.length === 0) return
  if (files.length > 1) {
    toast.error(COPY.msg_single_file)
    return
  }
  const file = files[0]
  const err = validateFile(file)
  if (err) {
    toast.error(err)
    return
  }
  try {
    await store.upload(file)
    toast.success(COPY.msg_upload_success)
    maybePoll()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : COPY.msg_network_error)
  }
}

function onPick(event: Event) {
  const input = event.target as HTMLInputElement
  void handleFiles(input.files)
  input.value = ''
}

function onDrop(event: DragEvent) {
  void handleFiles(event.dataTransfer?.files ?? null)
}

async function retry(id: string) {
  try {
    await store.retry(id)
    maybePoll()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : COPY.msg_network_error)
  }
}

async function remove(id: string) {
  if (!window.confirm(COPY.msg_delete_confirm)) return
  try {
    await store.remove(id)
    toast.success('已删除')
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : COPY.msg_network_error)
  }
}

onMounted(load)
</script>

<template>
  <div>
    <div class="card">
      <h2>资料库</h2>
      <div
        class="card"
        style="border-style: dashed; text-align: center"
        data-testid="upload-dropzone"
        @dragover.prevent
        @drop.prevent="onDrop"
      >
        <p>拖拽单个文件到此处，或点击选择文件（支持 PDF / PPT / PPTX / Markdown，≤50MB）</p>
        <input
          ref="fileInput"
          type="file"
          accept=".pdf,.ppt,.pptx,.md"
          style="display: none"
          data-testid="upload-input"
          @change="onPick"
        />
        <button type="button" class="btn primary" @click="fileInput?.click()">选择文件</button>
      </div>
      <p v-if="store.uploading" class="muted">上传中…</p>
    </div>

    <div class="card">
      <div class="row">
        <h3>资料列表</h3>
        <button type="button" class="btn" @click="load">刷新</button>
        <span v-if="poller.errorMessage.value" class="flash">{{ poller.errorMessage.value }}</span>
      </div>
      <p v-if="!store.items.length" class="muted">暂无资料，请先上传。</p>
      <table v-else class="table">
        <thead>
          <tr>
            <th>文件名</th>
            <th>类型</th>
            <th>大小</th>
            <th>状态</th>
            <th>失败原因</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="doc in store.items" :key="doc.id" :data-doc-id="doc.id">
            <td>{{ doc.file_name }}</td>
            <td>{{ doc.file_type }}</td>
            <td>{{ doc.size_bytes ?? '--' }}</td>
            <td><StatusTag :status="doc.status" kind="document" /></td>
            <td>{{ doc.fail_reason || '--' }}</td>
            <td class="row">
              <button
                v-if="doc.status === 'failed'"
                type="button"
                class="btn"
                data-testid="retry-doc"
                @click="retry(doc.id)"
              >
                重试
              </button>
              <button type="button" class="btn danger" data-testid="delete-doc" @click="remove(doc.id)">
                删除
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
