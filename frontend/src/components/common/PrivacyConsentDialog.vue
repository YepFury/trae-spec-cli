<script setup lang="ts">
import { ref } from 'vue'
import { useAppStore } from '@/stores/app'
import { COPY } from '@/utils/copy'
import { toast } from '@/utils/toast'

const app = useAppStore()
const submitting = ref(false)

async function confirm() {
  submitting.value = true
  try {
    await app.acceptConsent()
  } catch {
    toast.error(COPY.msg_network_error)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div v-if="app.consentRequired" class="modal-mask" role="dialog" aria-modal="true" aria-label="隐私告知">
    <div class="modal">
      <h2>隐私告知</h2>
      <p>{{ app.context?.privacy.notice_text }}</p>
      <p class="muted">继续使用前请确认已知悉上述告知内容。</p>
      <button type="button" class="btn primary" :disabled="submitting" @click="confirm">
        {{ COPY.msg_privacy_confirm }}
      </button>
    </div>
  </div>
</template>
