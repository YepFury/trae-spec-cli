<script setup lang="ts">
import { ref } from 'vue'
import { EXPORT_DEFAULT, EXPORT_KEYS, exportMyData } from '@/api'
import { COPY } from '@/utils/copy'
import { toast } from '@/utils/toast'

const emit = defineEmits<{ (e: 'close'): void }>()

const labels: Record<string, string> = {
  documents: '资料原文件',
  notes: '笔记',
  assessments: '测评记录与分数',
  reports: '学习报告',
  chats: '对话记录（仅管理员会话）',
  access_logs: '脱敏访问日志',
  ai_logs: 'AI 调用日志',
}

const selected = ref<string[]>([...EXPORT_DEFAULT])
const error = ref('')
const exporting = ref(false)

function toggle(key: string) {
  if (selected.value.includes(key)) {
    selected.value = selected.value.filter((k) => k !== key)
  } else {
    selected.value = [...selected.value, key]
  }
}

async function submit() {
  if (!selected.value.length) {
    error.value = COPY.msg_export_none
    return
  }
  error.value = ''
  exporting.value = true
  try {
    const ordered = EXPORT_KEYS.filter((k) => selected.value.includes(k))
    await exportMyData([...ordered])
    toast.success('导出完成，开始下载')
    emit('close')
  } catch {
    toast.error(COPY.msg_network_error)
  } finally {
    exporting.value = false
  }
}
</script>

<template>
  <div class="modal-mask" role="dialog" aria-modal="true" aria-label="导出我的数据">
    <div class="modal">
      <h2>导出我的数据</h2>
      <p class="muted">请选择要打包的内容（可多选）。</p>
      <div class="stack">
        <label v-for="key in EXPORT_KEYS" :key="key" class="option">
          <input
            type="checkbox"
            :checked="selected.includes(key)"
            :data-testid="`export-${key}`"
            @change="toggle(key)"
          />
          <span>{{ labels[key] }}</span>
        </label>
      </div>
      <p class="muted">
        始终不包含：模型配置与 API Key、原始 IP、已删除资料、访客会话、审计日志；文本型内容会按 PII 占位符脱敏，资料原文件不改写。
      </p>
      <p v-if="error" class="flash" role="alert">{{ error }}</p>
      <div class="row">
        <button type="button" class="btn primary" :disabled="exporting" @click="submit">导出 ZIP</button>
        <button type="button" class="btn" @click="emit('close')">取消</button>
      </div>
    </div>
  </div>
</template>
