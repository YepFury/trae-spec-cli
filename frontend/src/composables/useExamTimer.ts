import { computed, getCurrentScope, onScopeDispose, ref } from 'vue'
import { formatDuration } from '@/utils/datetime'

export function useExamTimer(startedAt: string | null, limitHours = 2) {
  const now = ref(Date.now())
  const limitMs = limitHours * 3600 * 1000
  let timer: ReturnType<typeof setInterval> | null = null

  const startMs = computed(() => {
    if (!startedAt) return now.value
    const t = new Date(startedAt).getTime()
    return Number.isNaN(t) ? now.value : t
  })
  const elapsedMs = computed(() => Math.max(0, now.value - startMs.value))
  const remainingMs = computed(() => Math.max(0, limitMs - elapsedMs.value))
  const expired = computed(() => remainingMs.value <= 0)
  const display = computed(() => formatDuration(remainingMs.value))

  function start() {
    stop()
    now.value = Date.now()
    timer = setInterval(() => {
      now.value = Date.now()
    }, 1000)
  }

  function stop() {
    if (timer) {
      clearInterval(timer)
      timer = null
    }
  }

  if (getCurrentScope()) {
    onScopeDispose(stop)
  }

  return { now, elapsedMs, remainingMs, expired, display, start, stop }
}
