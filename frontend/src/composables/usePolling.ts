import { getCurrentScope, onScopeDispose, ref } from 'vue'

export interface PollingOptions {
  baseMs?: number
  maxMs?: number
  maxFailures?: number
  immediate?: boolean
}

export function usePolling(
  fn: () => Promise<boolean | void>,
  options: PollingOptions = {},
) {
  const baseMs = options.baseMs ?? 1000
  const maxMs = options.maxMs ?? 5000
  const maxFailures = options.maxFailures ?? 3
  const polling = ref(false)
  const failures = ref(0)
  const errorMessage = ref('')
  let timer: ReturnType<typeof setTimeout> | null = null
  let delay = baseMs
  let cancelled = false

  function stop() {
    cancelled = true
    polling.value = false
    if (timer) {
      clearTimeout(timer)
      timer = null
    }
  }

  async function tick() {
    if (cancelled) return
    try {
      const done = await fn()
      failures.value = 0
      errorMessage.value = ''
      if (done === true) {
        stop()
        return
      }
      delay = Math.min(delay * 1.5, maxMs)
    } catch {
      failures.value += 1
      if (failures.value >= maxFailures) {
        errorMessage.value = '加载失败，点击重试'
        polling.value = false
        return
      }
      delay = Math.min(delay * 1.5, maxMs)
    }
    if (!cancelled) {
      timer = setTimeout(tick, delay)
    }
  }

  function start() {
    stop()
    cancelled = false
    failures.value = 0
    errorMessage.value = ''
    delay = baseMs
    polling.value = true
    if (options.immediate) {
      void tick()
    } else {
      timer = setTimeout(tick, delay)
    }
  }

  if (getCurrentScope()) {
    onScopeDispose(stop)
  }

  return { polling, failures, errorMessage, start, stop }
}
