<script setup lang="ts">
import { ref } from 'vue'

export interface FeedbackPayload {
  field_name: string
  reason: string
  corrected_value: string
}

const props = withDefaults(
  defineProps<{
    title?: string
    fields?: string[]
    submit: (payload: FeedbackPayload) => Promise<void>
  }>(),
  {
    title: '反馈与纠错',
    fields: () => ['answer', 'citation', 'ai_comment'],
  },
)

const emit = defineEmits<{ (e: 'close'): void }>()

const fieldName = ref(props.fields[0] || 'answer')
const reason = ref('')
const correctedValue = ref('')
const error = ref('')
const submitting = ref(false)

async function onSubmit() {
  error.value = ''
  submitting.value = true
  try {
    await props.submit({
      field_name: fieldName.value,
      reason: reason.value.trim(),
      corrected_value: correctedValue.value.trim(),
    })
    emit('close')
  } catch (err) {
    error.value = err instanceof Error ? err.message : '提交失败，请稍后重试'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="modal-mask" role="dialog" aria-modal="true" :aria-label="title">
    <div class="modal">
      <h2>{{ title }}</h2>
      <form class="stack" @submit.prevent="onSubmit">
        <label :for="`feedback-field-${title}`">错误字段</label>
        <select :id="`feedback-field-${title}`" v-model="fieldName" class="select" data-testid="feedback-field">
          <option v-for="f in props.fields" :key="f" :value="f">{{ f }}</option>
        </select>
        <label :for="`feedback-reason-${title}`">原因</label>
        <textarea
          :id="`feedback-reason-${title}`"
          v-model="reason"
          class="textarea"
          placeholder="请描述哪里不准确"
          data-testid="feedback-reason"
        />
        <label :for="`feedback-corrected-${title}`">用户修正答案（可选）</label>
        <textarea
          :id="`feedback-corrected-${title}`"
          v-model="correctedValue"
          class="textarea"
          data-testid="feedback-corrected"
        />
        <p v-if="error" class="flash" role="alert">{{ error }}</p>
        <div class="row">
          <button type="submit" class="btn primary" :disabled="submitting" data-testid="feedback-submit">
            提交反馈
          </button>
          <button type="button" class="btn" @click="emit('close')">取消</button>
        </div>
      </form>
    </div>
  </div>
</template>
