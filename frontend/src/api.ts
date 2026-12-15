export type AIConfig = {
  chat_provider: string
  chat_model: string
  temperature: number
  max_tokens: number
  embedding_provider: string
  embedding_model: string
  chunk_size: number
  chunk_overlap: number
  top_k: number
  system_prompt: string
  updated_at?: string
}

export type Provider = {
  provider: string
  label: string
  needs_key: boolean
  has_key: boolean
  key_preview: string | null
  base_url: string | null
  api_version: string | null
  chat_models: string[]
  embedding_models: string[]
}

export type TestResult = {
  chat_ok: boolean
  chat_ms: number | null
  chat_reply: string | null
  chat_error: string | null
  embedding_ok: boolean
  embedding_ms: number | null
  embedding_dims: number | null
  embedding_error: string | null
}

export type Doc = {
  id: number
  filename: string
  size_bytes: number
  status: 'processing' | 'ready' | 'failed'
  error: string | null
  chunk_count: number
  collection: string | null
  created_at: string
}

export type DocList = { items: Doc[]; active_collection: string; stale_count: number }

export type Source = {
  document_id: number
  filename: string
  page: number | null
  text: string
  score: number
}

export type ChatEvent =
  | { type: 'sources'; sources: Source[] }
  | { type: 'token'; text: string }
  | { type: 'done'; log_id: number; latency_ms: number; prompt_tokens: number | null; completion_tokens: number | null }
  | { type: 'error'; message: string; log_id?: number }

export type Summary = {
  days: number
  queries: number
  errors: number
  error_rate: number
  avg_latency_ms: number | null
  p95_latency_ms: number | null
  avg_retrieval_ms: number | null
  prompt_tokens: number
  completion_tokens: number
  thumbs_up: number
  thumbs_down: number
  series: { day: string; queries: number; errors: number; avg_latency_ms: number | null }[]
  models: { provider: string; model: string; queries: number; avg_latency_ms: number | null; tokens: number }[]
}

export type LogEntry = {
  id: number
  created_at: string
  question: string
  answer: string | null
  provider: string
  model: string
  prompt_tokens: number | null
  completion_tokens: number | null
  retrieval_ms: number | null
  latency_ms: number | null
  status: string
  error: string | null
  sources: Source[] | null
  rating: number | null
}

export type Health = {
  database: string
  vector_store: string
  chat: string
  embeddings: string
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {}
  if (init.body && !(init.body instanceof FormData)) headers['Content-Type'] = 'application/json'

  const res = await fetch(`/api${path}`, { ...init, headers })
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') message = body.detail
      else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join(', ')
    } catch {
      // not JSON, keep the status text
    }
    throw new Error(message)
  }
  if (res.status === 204 || res.status === 202) return undefined as T
  return res.json()
}

const json = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) })

export const api = {
  health: () => request<Health>('/health'),

  config: () => request<AIConfig>('/settings'),
  saveConfig: (cfg: AIConfig) => request<AIConfig>('/settings', json('PUT', cfg)),
  providers: () => request<Provider[]>('/settings/providers'),
  saveProvider: (name: string, body: { api_key?: string | null; base_url?: string | null; api_version?: string | null }) =>
    request<Provider>(`/settings/providers/${name}`, json('PUT', body)),
  testConnection: () => request<TestResult>('/settings/test', { method: 'POST' }),

  documents: () => request<DocList>('/documents'),
  upload: (files: File[]) => {
    const form = new FormData()
    files.forEach((f) => form.append('files', f))
    return request<Doc[]>('/documents', { method: 'POST', body: form })
  },
  deleteDocument: (id: number) => request<void>(`/documents/${id}`, { method: 'DELETE' }),
  reindex: () => request<void>('/documents/reindex', { method: 'POST' }),

  feedback: (logId: number, rating: 1 | -1 | 0) => request<void>(`/chat/${logId}/feedback`, json('POST', { rating })),

  summary: (days: number) => request<Summary>(`/monitoring/summary?days=${days}`),
  logs: (status?: string) => request<LogEntry[]>(`/monitoring/logs?limit=50${status ? `&status=${status}` : ''}`),
}

// The chat endpoint streams server-sent events over a POST, which EventSource
// can't do, so this reads the body by hand.
export async function streamChat(
  question: string,
  history: { role: 'user' | 'assistant'; content: string }[],
  onEvent: (e: ChatEvent) => void,
  signal: AbortSignal,
) {
  const res = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, history }),
    signal,
  })
  if (!res.ok || !res.body) throw new Error(`Chat request failed (${res.status})`)

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    let split
    while ((split = buffer.indexOf('\n\n')) !== -1) {
      const raw = buffer.slice(0, split)
      buffer = buffer.slice(split + 2)
      const line = raw.split('\n').find((l) => l.startsWith('data: '))
      if (line) onEvent(JSON.parse(line.slice(6)))
    }
  }
}
