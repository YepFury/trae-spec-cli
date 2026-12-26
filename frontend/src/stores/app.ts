import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'
import type { PublicContext } from '@/types/models'
import { STORAGE_KEYS, getLocal, setLocal } from '@/utils/storage'

export const useAppStore = defineStore('app', () => {
  const context = ref<PublicContext | null>(null)
  const initialized = ref(false)
  const consentAccepted = ref(false)

  const consentRequired = computed(() => {
    if (!context.value) return false
    return context.value.privacy.consent_required && !consentAccepted.value
  })

  async function bootstrap() {
    if (initialized.value) return
    context.value = await api.getContext()
    const localVersion = getLocal(STORAGE_KEYS.privacyConsentVersion)
    if (localVersion === context.value.privacy.notice_version) {
      consentAccepted.value = true
    }
    initialized.value = true
  }

  async function acceptConsent() {
    if (!context.value) return
    await api.consent(context.value.privacy.notice_version)
    consentAccepted.value = true
    setLocal(STORAGE_KEYS.privacyConsentVersion, context.value.privacy.notice_version)
  }

  async function reportVisit(path: string) {
    await api.visit(path)
  }

  return { context, initialized, consentAccepted, consentRequired, bootstrap, acceptConsent, reportVisit }
})
