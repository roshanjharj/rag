import { Fragment, useCallback, useEffect, useState } from 'react'
import { Area, AreaChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ChevronRight, RefreshCw } from 'lucide-react'
import { api, type LogEntry, type Summary } from '../api'
import { compact, ms, timeAgo } from '../format'

const axis = { stroke: '#5d6478', fontSize: 11, tickLine: false, axisLine: false }
const tooltipStyle = {
  contentStyle: { background: '#171b24', border: '1px solid #2a3040', borderRadius: 10, fontSize: 12 },
  labelStyle: { color: '#9aa2b5' },
}

const shortDay = (d: string) => new Date(d + 'T00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' })

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {sub && <div className="stat-sub">{sub}</div>}
    </div>
  )
}

export default function MonitoringPage() {
  const [days, setDays] = useState(7)
  const [summary, setSummary] = useState<Summary | null>(null)
  const [logs, setLogs] = useState<LogEntry[]>([])
  const [filter, setFilter] = useState('')
  const [open, setOpen] = useState<number | null>(null)

  const load = useCallback(() => {
    api.summary(days).then(setSummary)
    api.logs(filter || undefined).then(setLogs)
  }, [days, filter])

  useEffect(() => {
    load()
    const t = setInterval(load, 20000)
    return () => clearInterval(t)
  }, [load])

  const s = summary
  const rated = s ? s.thumbs_up + s.thumbs_down : 0

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Monitoring</h1>
          <p className="muted">Usage, latency and errors for every question asked.</p>
        </div>
        <div className="head-actions">
          <div className="segmented">
            {[1, 7, 30].map((d) => (
              <button key={d} className={days === d ? 'on' : ''} onClick={() => setDays(d)}>
                {d === 1 ? '24h' : `${d}d`}
              </button>
            ))}
          </div>
          <button className="icon-btn" onClick={load} title="Refresh">
            <RefreshCw size={15} />
          </button>
        </div>
      </header>

      {s && (
        <>
          <div className="stats">
            <Stat label="Questions" value={compact(s.queries)} sub={`${s.errors} failed`} />
            <Stat label="Error rate" value={`${(s.error_rate * 100).toFixed(1)}%`} />
            <Stat label="Avg latency" value={ms(s.avg_latency_ms)} sub={`retrieval ${ms(s.avg_retrieval_ms)}`} />
            <Stat label="p95 latency" value={ms(s.p95_latency_ms)} />
            <Stat
              label="Tokens"
              value={compact(s.prompt_tokens + s.completion_tokens)}
              sub={`${compact(s.prompt_tokens)} in · ${compact(s.completion_tokens)} out`}
            />
            <Stat
              label="Helpful"
              value={rated ? `${Math.round((s.thumbs_up / rated) * 100)}%` : '—'}
              sub={`${s.thumbs_up} up · ${s.thumbs_down} down`}
            />
          </div>

          <div className="charts">
            <section className="card">
              <h3>Questions per day</h3>
              <ResponsiveContainer width="100%" height={220}>
                <AreaChart data={s.series} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                  <defs>
                    <linearGradient id="q" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#8b7cff" stopOpacity={0.45} />
                      <stop offset="100%" stopColor="#8b7cff" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="#222837" vertical={false} />
                  <XAxis dataKey="day" tickFormatter={shortDay} {...axis} />
                  <YAxis allowDecimals={false} {...axis} />
                  <Tooltip {...tooltipStyle} labelFormatter={(d) => shortDay(String(d))} />
                  <Area type="monotone" dataKey="queries" name="Questions" stroke="#8b7cff" strokeWidth={2} fill="url(#q)" />
                  <Area type="monotone" dataKey="errors" name="Errors" stroke="#f0717a" strokeWidth={1.5} fill="transparent" />
                </AreaChart>
              </ResponsiveContainer>
            </section>

            <section className="card">
              <h3>Average latency</h3>
              <ResponsiveContainer width="100%" height={220}>
                <LineChart data={s.series} margin={{ top: 8, right: 8, left: -10, bottom: 0 }}>
                  <CartesianGrid stroke="#222837" vertical={false} />
                  <XAxis dataKey="day" tickFormatter={shortDay} {...axis} />
                  <YAxis {...axis} tickFormatter={(v) => `${(v / 1000).toFixed(1)}s`} />
                  <Tooltip {...tooltipStyle} labelFormatter={(d) => shortDay(String(d))} formatter={(v) => ms(Number(v))} />
                  <Line
                    type="monotone"
                    dataKey="avg_latency_ms"
                    name="Latency"
                    stroke="#3ccfb4"
                    strokeWidth={2}
                    dot={{ r: 2.5, strokeWidth: 0, fill: '#3ccfb4' }}
                    connectNulls
                  />
                </LineChart>
              </ResponsiveContainer>
            </section>
          </div>

          {s.models.length > 0 && (
            <section className="card table-card">
              <h3 className="table-title">By model</h3>
              <table className="table">
                <thead>
                  <tr>
                    <th>Model</th>
                    <th className="num">Questions</th>
                    <th className="num">Avg latency</th>
                    <th className="num">Tokens</th>
                  </tr>
                </thead>
                <tbody>
                  {s.models.map((m) => (
                    <tr key={m.provider + m.model}>
                      <td>
                        <span className="muted">{m.provider} /</span> {m.model}
                      </td>
                      <td className="num">{m.queries}</td>
                      <td className="num">{ms(m.avg_latency_ms)}</td>
                      <td className="num">{compact(m.tokens)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}
        </>
      )}

      <section className="card table-card">
        <div className="card-title-row table-title">
          <h3>Recent questions</h3>
          <select className="select-small" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">All</option>
            <option value="ok">Successful</option>
            <option value="error">Errors</option>
            <option value="cancelled">Cancelled</option>
          </select>
        </div>
        {logs.length === 0 ? (
          <div className="table-empty muted">Nothing logged yet. Ask something on the Chat page.</div>
        ) : (
          <table className="table logs">
            <thead>
              <tr>
                <th />
                <th>Question</th>
                <th>Model</th>
                <th>Status</th>
                <th className="num">Latency</th>
                <th className="num">Tokens</th>
                <th>When</th>
              </tr>
            </thead>
            <tbody>
              {logs.map((l) => (
                <Fragment key={l.id}>
                  <tr className="clickable" onClick={() => setOpen(open === l.id ? null : l.id)}>
                    <td className="chev">
                      <ChevronRight size={14} className={open === l.id ? 'rot' : ''} />
                    </td>
                    <td className="ellipsis">{l.question}</td>
                    <td className="muted nowrap">{l.model}</td>
                    <td>
                      <span className={`badge badge-${l.status}`}>{l.status}</span>
                      {l.rating === 1 && <span className="rating up">▲</span>}
                      {l.rating === -1 && <span className="rating down">▼</span>}
                    </td>
                    <td className="num">{ms(l.latency_ms)}</td>
                    <td className="num">{l.prompt_tokens != null ? (l.prompt_tokens ?? 0) + (l.completion_tokens ?? 0) : '—'}</td>
                    <td className="muted nowrap">{timeAgo(l.created_at)}</td>
                  </tr>
                  {open === l.id && (
                    <tr className="detail">
                      <td />
                      <td colSpan={6}>
                        <div className="detail-grid">
                          <div>
                            <div className="detail-label">Answer</div>
                            <div className="detail-text">{l.answer || <span className="muted">(none)</span>}</div>
                            {l.error && (
                              <>
                                <div className="detail-label">Error</div>
                                <div className="detail-text error-text">{l.error}</div>
                              </>
                            )}
                          </div>
                          <div>
                            <div className="detail-label">Timing</div>
                            <div className="detail-text">
                              retrieval {ms(l.retrieval_ms)} · total {ms(l.latency_ms)}
                            </div>
                            <div className="detail-label">Sources</div>
                            {l.sources?.length ? (
                              l.sources.map((src, i) => (
                                <div key={i} className="detail-text small">
                                  {src.filename}
                                  {src.page ? `, p.${src.page}` : ''} <span className="muted">({Math.round(src.score * 100)}%)</span>
                                </div>
                              ))
                            ) : (
                              <div className="detail-text muted small">none</div>
                            )}
                          </div>
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  )
}
