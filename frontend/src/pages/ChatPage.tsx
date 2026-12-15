import { useEffect, useRef, useState, type Dispatch, type SetStateAction } from 'react'
import { useNavigate } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { ArrowUp, FileText, RotateCcw, Square, ThumbsDown, ThumbsUp } from 'lucide-react'
import { api, streamChat, type Source } from '../api'
import { ms } from '../format'

export type Message = {
  id: string
  role: 'user' | 'assistant'
  content: string
  sources?: Source[]
  logId?: number
  latency?: number
  tokens?: number | null
  rating?: 1 | -1 | 0
  error?: string
  streaming?: boolean
}

const suggestions = [
  'Summarise the main points of the latest document',
  'What are the key dates or deadlines mentioned?',
  'List any risks or open questions',
]

const newId = () => Math.random().toString(36).slice(2, 10)

function Sources({ sources }: { sources: Source[] }) {
  const [open, setOpen] = useState<number | null>(null)
  if (!sources.length) return null

  return (
    <div className="sources">
      <div className="sources-chips">
        {sources.map((s, i) => (
          <button key={i} className={`chip ${open === i ? 'chip-on' : ''}`} onClick={() => setOpen(open === i ? null : i)}>
            <FileText size={13} />
            <span className="chip-name">{s.filename}</span>
            {s.page && <span className="chip-meta">p.{s.page}</span>}
            <span className="chip-meta">{Math.round(s.score * 100)}%</span>
          </button>
        ))}
      </div>
      {open !== null && <blockquote className="source-text">{sources[open].text}</blockquote>}
    </div>
  )
}

type Props = {
  messages: Message[]
  setMessages: Dispatch<SetStateAction<Message[]>>
}

export default function ChatPage({ messages, setMessages }: Props) {
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const abortRef = useRef<AbortController | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const navigate = useNavigate()

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages])

  useEffect(() => () => abortRef.current?.abort(), [])

  const patch = (id: string, fn: (m: Message) => Partial<Message>) =>
    setMessages((prev) => prev.map((m) => (m.id === id ? { ...m, ...fn(m) } : m)))

  async function send(text: string) {
    const question = text.trim()
    if (!question || busy) return

    const history = messages
      .filter((m) => !m.error && m.content)
      .map(({ role, content }) => ({ role, content }))
    const answerId = newId()

    setMessages((prev) => [
      ...prev,
      { id: newId(), role: 'user', content: question },
      { id: answerId, role: 'assistant', content: '', streaming: true },
    ])
    setInput('')
    setBusy(true)

    const controller = new AbortController()
    abortRef.current = controller

    try {
      await streamChat(
        question,
        history,
        (e) => {
          if (e.type === 'sources') patch(answerId, () => ({ sources: e.sources }))
          else if (e.type === 'token') patch(answerId, (m) => ({ content: m.content + e.text }))
          else if (e.type === 'done')
            patch(answerId, () => ({
              logId: e.log_id,
              latency: e.latency_ms,
              tokens: e.prompt_tokens != null ? (e.prompt_tokens ?? 0) + (e.completion_tokens ?? 0) : null,
            }))
          else if (e.type === 'error') patch(answerId, () => ({ error: e.message, logId: e.log_id }))
        },
        controller.signal,
      )
    } catch (err) {
      if ((err as Error).name !== 'AbortError') patch(answerId, () => ({ error: (err as Error).message }))
    } finally {
      patch(answerId, () => ({ streaming: false }))
      setBusy(false)
      abortRef.current = null
      inputRef.current?.focus()
    }
  }

  async function rate(m: Message, value: 1 | -1) {
    if (!m.logId) return
    const next = m.rating === value ? 0 : value
    patch(m.id, () => ({ rating: next }))
    await api.feedback(m.logId, next).catch(() => patch(m.id, () => ({ rating: m.rating })))
  }

  return (
    <div className="chat">
      <header className="page-head chat-head">
        <div>
          <h1>Chat</h1>
          <p className="muted">Ask questions about your uploaded documents.</p>
        </div>
        {messages.length > 0 && (
          <button className="btn btn-ghost" onClick={() => setMessages([])} disabled={busy}>
            <RotateCcw size={15} /> New chat
          </button>
        )}
      </header>

      <div className="chat-scroll">
        {messages.length === 0 ? (
          <div className="empty-chat">
            <div className="empty-orb" />
            <h2>What would you like to know?</h2>
            <p className="muted">
              Answers come from your documents, with sources. Nothing uploaded yet?{' '}
              <button className="link" onClick={() => navigate('/documents')}>
                Add some files
              </button>
              .
            </p>
            <div className="suggestions">
              {suggestions.map((s) => (
                <button key={s} className="suggestion" onClick={() => send(s)}>
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="thread">
            {messages.map((m) =>
              m.role === 'user' ? (
                <div key={m.id} className="msg msg-user">
                  {m.content}
                </div>
              ) : (
                <div key={m.id} className="msg msg-ai">
                  {m.sources && <Sources sources={m.sources} />}

                  {m.content ? (
                    <div className="prose">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content}</ReactMarkdown>
                    </div>
                  ) : (
                    m.streaming && !m.error && <div className="typing"><span /><span /><span /></div>
                  )}

                  {m.error && <div className="msg-error">{m.error}</div>}

                  {!m.streaming && m.logId && (
                    <div className="msg-foot">
                      <button className={`icon-btn ${m.rating === 1 ? 'on' : ''}`} onClick={() => rate(m, 1)} title="Good answer">
                        <ThumbsUp size={14} />
                      </button>
                      <button className={`icon-btn ${m.rating === -1 ? 'on bad' : ''}`} onClick={() => rate(m, -1)} title="Bad answer">
                        <ThumbsDown size={14} />
                      </button>
                      {m.latency != null && <span className="muted small">{ms(m.latency)}</span>}
                      {m.tokens != null && <span className="muted small">· {m.tokens} tokens</span>}
                    </div>
                  )}
                </div>
              ),
            )}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault()
          send(input)
        }}
      >
        <textarea
          ref={inputRef}
          value={input}
          rows={1}
          placeholder="Ask about your documents…"
          onChange={(e) => {
            setInput(e.target.value)
            e.target.style.height = 'auto'
            e.target.style.height = `${Math.min(e.target.scrollHeight, 180)}px`
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              send(input)
            }
          }}
        />
        {busy ? (
          <button type="button" className="send stop" onClick={() => abortRef.current?.abort()} title="Stop">
            <Square size={14} fill="currentColor" />
          </button>
        ) : (
          <button type="submit" className="send" disabled={!input.trim()} title="Send">
            <ArrowUp size={18} />
          </button>
        )}
      </form>
      <div className="composer-hint muted small">
        Enter to send · Shift+Enter for a new line
      </div>
    </div>
  )
}
