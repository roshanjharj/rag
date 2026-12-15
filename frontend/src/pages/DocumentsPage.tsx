import { useCallback, useEffect, useRef, useState } from 'react'
import { FileText, LoaderCircle, RefreshCw, Trash2, TriangleAlert, UploadCloud } from 'lucide-react'
import { api, type DocList } from '../api'
import { bytes, timeAgo } from '../format'

const ACCEPT = '.pdf,.txt,.md,.docx'

export default function DocumentsPage() {
  const [data, setData] = useState<DocList | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [uploading, setUploading] = useState(false)
  const [dragging, setDragging] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)

  const load = useCallback(() => {
    api.documents().then(setData).catch((e) => setError(e.message))
  }, [])

  useEffect(load, [load])

  // Poll while anything is still being indexed.
  const processing = data?.items.some((d) => d.status === 'processing')
  useEffect(() => {
    if (!processing) return
    const t = setInterval(load, 1500)
    return () => clearInterval(t)
  }, [processing, load])

  async function upload(files: File[]) {
    if (!files.length) return
    setError(null)
    setUploading(true)
    try {
      await api.upload(files)
      load()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setUploading(false)
    }
  }

  async function remove(id: number, name: string) {
    if (!confirm(`Delete "${name}"? Its chunks will be removed from the index too.`)) return
    await api.deleteDocument(id).catch((e) => setError(e.message))
    load()
  }

  async function reindex() {
    await api.reindex().catch((e) => setError(e.message))
    load()
  }

  const docs = data?.items ?? []
  const totalChunks = docs.reduce((n, d) => n + d.chunk_count, 0)

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Documents</h1>
          <p className="muted">
            {docs.length} {docs.length === 1 ? 'file' : 'files'} · {totalChunks} chunks indexed
          </p>
        </div>
        <button className="btn btn-ghost" onClick={reindex} disabled={!docs.length || processing}>
          <RefreshCw size={15} /> Re-index all
        </button>
      </header>

      {data && data.stale_count > 0 && (
        <div className="banner">
          <TriangleAlert size={16} />
          <span>
            {data.stale_count} {data.stale_count === 1 ? 'document was' : 'documents were'} indexed with a different
            embedding model and won't show up in answers until you re-index.
          </span>
          <button className="btn btn-small" onClick={reindex}>
            Re-index now
          </button>
        </div>
      )}

      <div
        className={`dropzone ${dragging ? 'dragging' : ''}`}
        onClick={() => fileInput.current?.click()}
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragging(false)
          upload(Array.from(e.dataTransfer.files))
        }}
      >
        <input
          ref={fileInput}
          type="file"
          multiple
          accept={ACCEPT}
          hidden
          onChange={(e) => {
            upload(Array.from(e.target.files ?? []))
            e.target.value = ''
          }}
        />
        {uploading ? <LoaderCircle className="spin" size={26} /> : <UploadCloud size={26} strokeWidth={1.6} />}
        <div className="dz-title">{uploading ? 'Uploading…' : 'Drop files here or click to browse'}</div>
        <div className="muted small">PDF, DOCX, Markdown or plain text · up to 25 MB each</div>
      </div>

      {error && <div className="alert">{error}</div>}

      <div className="card table-card">
        {docs.length === 0 ? (
          <div className="table-empty muted">No documents yet.</div>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Status</th>
                <th className="num">Chunks</th>
                <th className="num">Size</th>
                <th>Added</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.id}>
                  <td>
                    <div className="file-cell">
                      <span className="file-icon">
                        <FileText size={15} />
                      </span>
                      <span className="file-name" title={d.filename}>
                        {d.filename}
                      </span>
                    </div>
                  </td>
                  <td>
                    <span className={`badge badge-${d.status}`} title={d.error ?? undefined}>
                      {d.status === 'processing' && <LoaderCircle className="spin" size={12} />}
                      {d.status}
                    </span>
                    {d.status === 'ready' && d.collection !== data?.active_collection && (
                      <span className="badge badge-stale">stale</span>
                    )}
                  </td>
                  <td className="num">{d.chunk_count || '—'}</td>
                  <td className="num">{bytes(d.size_bytes)}</td>
                  <td className="muted">{timeAgo(d.created_at)}</td>
                  <td className="actions">
                    <button className="icon-btn" onClick={() => remove(d.id, d.filename)} title="Delete">
                      <Trash2 size={15} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
