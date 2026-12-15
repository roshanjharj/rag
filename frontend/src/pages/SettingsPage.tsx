import { useEffect, useMemo, useState } from 'react'
import { CircleCheck, CircleX, KeyRound, LoaderCircle, PlugZap, Save } from 'lucide-react'
import { api, type AIConfig, type Provider, type TestResult } from '../api'
import { ms } from '../format'

const URL_LABEL: Record<string, string> = {
  openai: 'Base URL (optional, for proxies or compatible APIs)',
  azure_openai: 'Endpoint, e.g. https://my-resource.openai.azure.com',
  anthropic: 'Base URL (optional)',
  ollama: 'Server URL (default http://ollama:11434)',
}

function ProviderCard({ p, onSaved }: { p: Provider; onSaved: (p: Provider) => void }) {
  const [key, setKey] = useState('')
  const [baseUrl, setBaseUrl] = useState(p.base_url ?? '')
  const [apiVersion, setApiVersion] = useState(p.api_version ?? '')
  const [saving, setSaving] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)

  async function save(clearKey = false) {
    setSaving(true)
    setMsg(null)
    try {
      const updated = await api.saveProvider(p.provider, {
        api_key: clearKey ? '' : key || null,
        base_url: baseUrl,
        api_version: apiVersion,
      })
      setKey('')
      onSaved(updated)
      setMsg('Saved')
    } catch (e) {
      setMsg((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="provider">
      <div className="provider-head">
        <span className="provider-name">{p.label}</span>
        {p.needs_key &&
          (p.has_key ? (
            <span className="badge badge-ready">key set</span>
          ) : (
            <span className="badge badge-muted">no key</span>
          ))}
      </div>

      {p.needs_key && (
        <label className="field">
          <span>API key</span>
          <input
            type="password"
            autoComplete="off"
            value={key}
            placeholder={p.key_preview ?? 'Paste a key'}
            onChange={(e) => setKey(e.target.value)}
          />
        </label>
      )}
      <label className="field">
        <span>{URL_LABEL[p.provider]}</span>
        <input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} />
      </label>
      {p.provider === 'azure_openai' && (
        <label className="field">
          <span>API version</span>
          <input value={apiVersion} placeholder="2024-10-21" onChange={(e) => setApiVersion(e.target.value)} />
        </label>
      )}

      <div className="provider-actions">
        {msg && <span className="muted small">{msg}</span>}
        {p.has_key && (
          <button className="btn btn-ghost btn-small" onClick={() => save(true)} disabled={saving}>
            Remove key
          </button>
        )}
        <button className="btn btn-small" onClick={() => save()} disabled={saving}>
          Save
        </button>
      </div>
    </div>
  )
}

export default function SettingsPage({ onSaved }: { onSaved: () => void }) {
  const [saved, setSaved] = useState<AIConfig | null>(null)
  const [form, setForm] = useState<AIConfig | null>(null)
  const [providers, setProviders] = useState<Provider[]>([])
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [testing, setTesting] = useState(false)
  const [test, setTest] = useState<TestResult | null>(null)

  useEffect(() => {
    api.config().then((c) => {
      setSaved(c)
      setForm(c)
    })
    api.providers().then(setProviders)
  }, [])

  const dirty = useMemo(() => JSON.stringify(saved) !== JSON.stringify(form), [saved, form])

  if (!form) return <div className="page muted">Loading…</div>

  const set = <K extends keyof AIConfig>(k: K, v: AIConfig[K]) => setForm({ ...form, [k]: v })
  const byName = (name: string) => providers.find((p) => p.provider === name)
  const chatProviders = providers
  const embedProviders = providers.filter((p) => p.provider !== 'anthropic')

  const embeddingChanged =
    saved && (saved.embedding_provider !== form.embedding_provider || saved.embedding_model !== form.embedding_model)

  function pickProvider(kind: 'chat' | 'embedding', name: string) {
    const p = byName(name)
    const models = kind === 'chat' ? p?.chat_models : p?.embedding_models
    const model = models?.[0] ?? ''
    if (kind === 'chat') setForm({ ...form!, chat_provider: name, chat_model: model })
    else setForm({ ...form!, embedding_provider: name, embedding_model: model })
  }

  async function save() {
    setSaving(true)
    setError(null)
    try {
      const c = await api.saveConfig(form!)
      setSaved(c)
      setForm(c)
      setTest(null)
      onSaved()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSaving(false)
    }
  }

  async function runTest() {
    setTesting(true)
    setTest(null)
    try {
      setTest(await api.testConnection())
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setTesting(false)
    }
  }

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>AI settings</h1>
          <p className="muted">Pick the models, tune retrieval and manage provider keys. Changes apply to the next question.</p>
        </div>
        <button className="btn btn-primary" onClick={save} disabled={!dirty || saving}>
          {saving ? <LoaderCircle className="spin" size={15} /> : <Save size={15} />}
          Save changes
        </button>
      </header>

      {error && <div className="alert">{error}</div>}

      <div className="settings-grid">
        <div className="stack">
          <section className="card">
            <h3>Chat model</h3>
            <div className="row-2">
              <label className="field">
                <span>Provider</span>
                <select value={form.chat_provider} onChange={(e) => pickProvider('chat', e.target.value)}>
                  {chatProviders.map((p) => (
                    <option key={p.provider} value={p.provider}>
                      {p.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>{form.chat_provider === 'azure_openai' ? 'Deployment name' : 'Model'}</span>
                <input list="chat-models" value={form.chat_model} onChange={(e) => set('chat_model', e.target.value)} />
                <datalist id="chat-models">
                  {byName(form.chat_provider)?.chat_models.map((m) => <option key={m} value={m} />)}
                </datalist>
              </label>
            </div>
            <div className="row-2">
              <label className="field">
                <span>
                  Temperature <b>{form.temperature.toFixed(1)}</b>
                </span>
                <input
                  type="range"
                  min={0}
                  max={1.5}
                  step={0.1}
                  value={form.temperature}
                  onChange={(e) => set('temperature', Number(e.target.value))}
                />
              </label>
              <label className="field">
                <span>Max output tokens</span>
                <input
                  type="number"
                  min={16}
                  max={16000}
                  value={form.max_tokens}
                  onChange={(e) => set('max_tokens', Number(e.target.value))}
                />
              </label>
            </div>
          </section>

          <section className="card">
            <h3>Retrieval</h3>
            <div className="row-2">
              <label className="field">
                <span>Embedding provider</span>
                <select value={form.embedding_provider} onChange={(e) => pickProvider('embedding', e.target.value)}>
                  {embedProviders.map((p) => (
                    <option key={p.provider} value={p.provider}>
                      {p.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>{form.embedding_provider === 'azure_openai' ? 'Deployment name' : 'Embedding model'}</span>
                <input
                  list="embed-models"
                  value={form.embedding_model}
                  onChange={(e) => set('embedding_model', e.target.value)}
                />
                <datalist id="embed-models">
                  {byName(form.embedding_provider)?.embedding_models.map((m) => <option key={m} value={m} />)}
                </datalist>
              </label>
            </div>
            {embeddingChanged && (
              <p className="hint warn">Changing the embedding model means re-indexing your documents afterwards.</p>
            )}
            <div className="row-3">
              <label className="field">
                <span>Chunk size</span>
                <input type="number" value={form.chunk_size} onChange={(e) => set('chunk_size', Number(e.target.value))} />
              </label>
              <label className="field">
                <span>Overlap</span>
                <input
                  type="number"
                  value={form.chunk_overlap}
                  onChange={(e) => set('chunk_overlap', Number(e.target.value))}
                />
              </label>
              <label className="field">
                <span>Chunks per answer</span>
                <input type="number" min={1} max={20} value={form.top_k} onChange={(e) => set('top_k', Number(e.target.value))} />
              </label>
            </div>
            <p className="hint">Chunk size and overlap only affect documents indexed after you save.</p>
          </section>

          <section className="card">
            <h3>System prompt</h3>
            <textarea
              className="prompt-box"
              rows={7}
              value={form.system_prompt}
              onChange={(e) => set('system_prompt', e.target.value)}
            />
            <p className="hint">The retrieved chunks are added after this text under a "Context:" heading.</p>
          </section>
        </div>

        <div className="stack">
          <section className="card">
            <div className="card-title-row">
              <h3>Connection test</h3>
              <button className="btn btn-small" onClick={runTest} disabled={testing || dirty}>
                {testing ? <LoaderCircle className="spin" size={14} /> : <PlugZap size={14} />}
                Run test
              </button>
            </div>
            <p className="hint">
              {dirty ? 'Save first, the test uses the saved settings.' : 'Sends one short prompt and one embedding request.'}
            </p>
            {test && (
              <div className="test-results">
                <div className={`test-row ${test.chat_ok ? 'ok' : 'bad'}`}>
                  {test.chat_ok ? <CircleCheck size={16} /> : <CircleX size={16} />}
                  <div>
                    <div>
                      Chat <span className="muted">{test.chat_ok && ms(test.chat_ms)}</span>
                    </div>
                    <div className="small muted">{test.chat_ok ? `Replied: ${test.chat_reply}` : test.chat_error}</div>
                  </div>
                </div>
                <div className={`test-row ${test.embedding_ok ? 'ok' : 'bad'}`}>
                  {test.embedding_ok ? <CircleCheck size={16} /> : <CircleX size={16} />}
                  <div>
                    <div>
                      Embeddings <span className="muted">{test.embedding_ok && ms(test.embedding_ms)}</span>
                    </div>
                    <div className="small muted">
                      {test.embedding_ok ? `${test.embedding_dims} dimensions` : test.embedding_error}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </section>

          <section className="card">
            <h3>
              <KeyRound size={16} /> Providers
            </h3>
            <p className="hint">Keys are encrypted before they're stored. Leave the key empty to keep the current one.</p>
            {providers
              .filter((p) => p.provider !== 'demo')
              .map((p) => (
                <ProviderCard
                  key={p.provider}
                  p={p}
                  onSaved={(u) => setProviders((all) => all.map((x) => (x.provider === u.provider ? u : x)))}
                />
              ))}
          </section>
        </div>
      </div>
    </div>
  )
}
