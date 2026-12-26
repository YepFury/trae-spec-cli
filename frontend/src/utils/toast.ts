import { reactive } from 'vue'

export interface ToastItem {
  id: number
  type: 'info' | 'error'
  message: string
}

const state = reactive<{ items: ToastItem[] }>({ items: [] })
let seq = 0

function push(type: ToastItem['type'], message: string) {
  const id = ++seq
  state.items.push({ id, type, message })
  setTimeout(() => {
    const idx = state.items.findIndex((i) => i.id === id)
    if (idx >= 0) state.items.splice(idx, 1)
  }, 3500)
}

export const toast = {
  success: (message: string) => push('info', message),
  info: (message: string) => push('info', message),
  error: (message: string) => push('error', message),
}

export function useToastState() {
  return state
}
