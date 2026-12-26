export interface PageResult<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface ErrorEnvelope {
  error: {
    code: string
    message: string
    details: unknown[]
    request_id: string
  }
}

export interface Citation {
  chunk_id: string
  document_id: string
  document_name: string
  page_or_section: string | null
  chunk_index: number
  excerpt: string
}

export interface Versions {
  model_version: string | null
  prompt_version: string | null
  knowledge_version: string | null
  rule_version: string | null
}

export interface SseDonePayload {
  message_id: string
  confidence: number
  versions: Versions
  fallback_used: boolean
  draft_flag: boolean
}
