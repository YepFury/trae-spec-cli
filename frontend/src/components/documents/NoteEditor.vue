<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useNoteAutosave } from '@/composables/useNoteAutosave'
import { COPY } from '@/utils/copy'

const props = defineProps<{
  docId: string
  initialContent: string
  save: (content: string) => Promise<void>
}>()

const autosave = useNoteAutosave({
  docId: props.docId,
  initialContent: props.initialContent,
  save: props.save,
})

const visibleLines = ref(8)
const content = autosave.content
const status = autosave.status
const restored = autosave.restored

const lineCount = computed(() => Math.max(1, content.value.split('\n').length))
const showSlider = computed(() => lineCount.value > 8)
const sliderMax = computed(() => Math.max(8, lineCount.value))

const statusText = computed(() => {
  if (status.value === 'saving') return COPY.msg_note_saving
  if (status.value === 'saved') return COPY.msg_note_saved
  return COPY.msg_note_failed
})

function expandAll() {
  visibleLines.value = sliderMax.value
}

function collapse() {
  visibleLines.value = 8
}

watch(
  () => props.docId,
  () => {
    visibleLines.value = 8
  },
)

onMounted(() => {
  if (restored.value) visibleLines.value = 8
})
</script>

<template>
  <div class="note-editor">
    <div class="row">
      <strong>资料笔记（{{ props.docId.slice(0, 8) }}）</strong>
      <span class="muted" data-testid="note-status">{{ statusText }}</span>
      <button v-if="status === 'failed'" type="button" class="btn" @click="autosave.retry">
        重试
      </button>
    </div>
    <p v-if="restored" class="muted">{{ COPY.msg_note_draft_restored }}</p>
    <textarea
      v-model="content"
      class="textarea"
      :rows="showSlider ? Math.min(visibleLines, lineCount) : Math.max(3, lineCount)"
      aria-label="资料笔记"
      data-testid="note-textarea"
    />
    <div v-if="showSlider" class="row">
      <label :for="`note-slider-${props.docId}`">显示行数</label>
      <input
        :id="`note-slider-${props.docId}`"
        v-model.number="visibleLines"
        type="range"
        min="8"
        :max="sliderMax"
        step="1"
        data-testid="note-slider"
      />
      <span>{{ visibleLines }}</span>
      <button v-if="visibleLines < sliderMax" type="button" class="btn" @click="expandAll">
        全部展开
      </button>
      <button v-else type="button" class="btn" @click="collapse">收起</button>
    </div>
  </div>
</template>
