import { Suspense, lazy, useEffect, useState } from 'react'
import { NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { Activity, FileText, MessageSquare, SlidersHorizontal } from 'lucide-react'
import { api, type Health } from './api'
import ChatPage, { type Message } from './pages/ChatPage'
import DocumentsPage from './pages/DocumentsPage'
import SettingsPage from './pages/SettingsPage'

// recharts is most of the bundle, so only load it when the dashboard is opened.
const MonitoringPage = lazy(() => import('./pages/MonitoringPage'))

const nav = [
  { to: '/chat', label: 'Chat', icon: MessageSquare },
  { to: '/documents', label: 'Documents', icon: FileText },
  { to: '/settings', label: 'AI settings', icon: SlidersHorizontal },
  { to: '/monitoring', label: 'Monitoring', icon: Activity },
]

function StatusDot({ ok }: { ok: boolean }) {
  return <span className={`dot ${ok ? 'dot-ok' : 'dot-bad'}`} />
}

export default function App() {
  // Lives here so the conversation survives switching pages.
  const [messages, setMessages] = useState<Message[]>([])
  const [health, setHealth] = useState<Health | null>(null)

  useEffect(() => {
    const load = () => api.health().then(setHealth).catch(() => setHealth(null))
    load()
    const t = setInterval(load, 15000)
    return () => clearInterval(t)
  }, [])

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <img src="/favicon.svg" alt="" width={28} height={28} />
          <div>
            <div className="brand-name">Kestrel</div>
            <div className="brand-sub">Document Q&amp;A</div>
          </div>
        </div>

        <nav className="nav">
          {nav.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
              <Icon size={17} strokeWidth={1.8} />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-foot">
          {health ? (
            <>
              <div className="foot-row">
                <StatusDot ok={health.database === 'ok'} /> Postgres
              </div>
              <div className="foot-row">
                <StatusDot ok={health.vector_store === 'ok'} /> Chroma
              </div>
              <div className="foot-model" title="Active chat model">
                {health.chat}
              </div>
            </>
          ) : (
            <div className="foot-row">
              <StatusDot ok={false} /> API unreachable
            </div>
          )}
        </div>
      </aside>

      <main className="main">
        <Routes>
          <Route path="/" element={<Navigate to="/chat" replace />} />
          <Route path="/chat" element={<ChatPage messages={messages} setMessages={setMessages} />} />
          <Route path="/documents" element={<DocumentsPage />} />
          <Route path="/settings" element={<SettingsPage onSaved={() => api.health().then(setHealth)} />} />
          <Route
            path="/monitoring"
            element={
              <Suspense fallback={<div className="page muted">Loading…</div>}>
                <MonitoringPage />
              </Suspense>
            }
          />
          <Route path="*" element={<Navigate to="/chat" replace />} />
        </Routes>
      </main>
    </div>
  )
}
