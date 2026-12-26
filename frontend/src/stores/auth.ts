import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'
import { STORAGE_KEYS, getSession, removeSession, setSession } from '@/utils/storage'

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string | null>(getSession(STORAGE_KEYS.token))
  const username = ref<string | null>(null)
  const expiresAt = ref<string | null>(null)
  const ready = ref(false)

  const isAdmin = computed(() => Boolean(token.value))

  async function login(name: string, password: string) {
    const res = await api.login(name, password)
    token.value = res.token
    expiresAt.value = res.expires_at
    username.value = name
    ready.value = true
    setSession(STORAGE_KEYS.token, res.token)
  }

  async function ensureLoaded() {
    if (ready.value) return
    if (!token.value) {
      ready.value = true
      return
    }
    try {
      const res = await api.me()
      username.value = res.username
      expiresAt.value = res.expires_at
    } catch {
      clear()
    } finally {
      ready.value = true
    }
  }

  async function logout() {
    try {
      if (token.value) await api.logout()
    } finally {
      clear()
    }
  }

  function clear() {
    token.value = null
    username.value = null
    expiresAt.value = null
    removeSession(STORAGE_KEYS.token)
  }

  return { token, username, expiresAt, ready, isAdmin, login, logout, ensureLoaded, clear }
})
