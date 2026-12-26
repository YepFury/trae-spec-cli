import { afterEach, describe, expect, it, vi } from 'vitest'
import { formatBeijing, formatDuration, todayBeijing } from '@/utils/datetime'
import { STORAGE_KEYS, getLocal, getSession, removeLocal, removeSession, setLocal, setSession } from '@/utils/storage'
import { toast, useToastState } from '@/utils/toast'

describe('utils', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('formats Beijing time and duration', () => {
    expect(formatBeijing('2026-12-26T00:00:00.000Z')).toContain('2026')
    expect(formatBeijing(null)).toBe('--')
    expect(formatBeijing('not-a-date')).toBe('not-a-date')
    expect(formatDuration(65000)).toBe('1:05')
    expect(formatDuration(null)).toBe('0:00')
    expect(todayBeijing()).toMatch(/^\d{4}-\d{2}-\d{2}$/)
  })

  it('storage helpers read/write/remove', () => {
    setLocal('k1', 'v1')
    expect(getLocal('k1')).toBe('v1')
    removeLocal('k1')
    expect(getLocal('k1')).toBe(null)
    setSession('k2', 'v2')
    expect(getSession('k2')).toBe('v2')
    removeSession('k2')
    expect(getSession('k2')).toBe(null)
    expect(STORAGE_KEYS.noteDraftPrefix).toBe('la_note_draft_')
  })

  it('toast adds and auto removes items', () => {
    vi.useFakeTimers()
    toast.success('ok')
    toast.error('bad')
    const state = useToastState()
    expect(state.items.length).toBe(2)
    expect(state.items[1].type).toBe('error')
    vi.advanceTimersByTime(4000)
    expect(state.items.length).toBe(0)
  })
})
