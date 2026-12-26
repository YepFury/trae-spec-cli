export const STORAGE_KEYS = {
  token: 'la_admin_token',
  privacyConsentVersion: 'la_privacy_consent_version',
  examDraftPrefix: 'la_exam_attempt_',
  noteDraftPrefix: 'la_note_draft_',
  lastAttemptPrefix: 'la_last_attempt_',
} as const

export function getSession(key: string): string | null {
  try {
    return window.sessionStorage.getItem(key)
  } catch {
    return null
  }
}

export function setSession(key: string, value: string): void {
  try {
    window.sessionStorage.setItem(key, value)
  } catch {
    /* ignore storage errors */
  }
}

export function removeSession(key: string): void {
  try {
    window.sessionStorage.removeItem(key)
  } catch {
    /* ignore storage errors */
  }
}

export function getLocal(key: string): string | null {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

export function setLocal(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value)
  } catch {
    /* ignore storage errors */
  }
}

export function removeLocal(key: string): void {
  try {
    window.localStorage.removeItem(key)
  } catch {
    /* ignore storage errors */
  }
}
