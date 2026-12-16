import { useRef, useState } from 'react'
import type { DragEvent } from 'react'
import { CircleAlert, CloudUpload, LoaderCircle, Upload, X } from 'lucide-react'
import { request } from '../../lib/api'
import './Documents.css'
import type { DocumentSummary } from './documentModel'

export function DocumentUpload({ loading, onUploaded, onNotice }: {
  loading: boolean
  onUploaded: (items: DocumentSummary[]) => void
  onNotice: (message: string) => void
}) {
  const [pending, setPending] = useState<File[]>([])
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState('')
  const fileInput = useRef<HTMLInputElement>(null)
  const dragDepth = useRef(0)

  function queueFiles(files: File[]) {
    if (!files.length || uploading) return
    onNotice('')
    if (files.length > 5) {
      setError('Choose up to five files at a time.')
      return
    }
    setError('')
    setPending(files)
  }

  function onDrop(event: DragEvent) {
    event.preventDefault()
    dragDepth.current = 0
    setDragging(false)
    queueFiles(Array.from(event.dataTransfer.files))
  }

  async function uploadPending() {
    if (!pending.length || uploading || loading) return
    const body = new FormData()
    pending.forEach((file) => body.append('files', file))
    setUploading(true)
    setError('')
    onNotice('')
    try {
      const results = await request<DocumentSummary[]>('/api/documents', { method: 'POST', body })
      onUploaded(results)
      setPending([])
      const ready = results.filter((item) => item.status === 'ready').length
      const failed = results.length - ready
      onNotice(`${ready} uploaded${failed ? `, ${failed} failed` : ''}.`)
    } catch (error) {
      setError((error as Error).message)
    } finally {
      setUploading(false)
    }
  }

  return (
    <>
      <section
        className={`dropzone${dragging ? ' dropzone--active' : ''}`}
        aria-label="Upload documents"
        aria-busy={uploading}
        onDragEnter={(event) => {
          event.preventDefault()
          dragDepth.current += 1
          if (!uploading) setDragging(true)
        }}
        onDragOver={(event) => event.preventDefault()}
        onDragLeave={(event) => {
          event.preventDefault()
          dragDepth.current -= 1
          if (dragDepth.current <= 0) setDragging(false)
        }}
        onDrop={onDrop}
      >
        <input
          ref={fileInput}
          type="file"
          multiple
          accept=".pdf,.docx"
          hidden
          onChange={(event) => {
            queueFiles(Array.from(event.currentTarget.files ?? []))
            event.currentTarget.value = ''
          }}
        />
        <div className="dropzone__intro">
          <span className="dropzone__icon"><CloudUpload size={23} aria-hidden="true" /></span>
          <div>
            <h2>{pending.length ? `${pending.length} ${pending.length === 1 ? 'file' : 'files'} selected` : 'Add documents'}</h2>
            <p>{pending.length ? pending.map((file) => file.name).join(', ') : 'Drag and drop up to 5 PDF or DOCX files, 10 MB each.'}</p>
          </div>
        </div>
        <div className="dropzone__actions">
          {pending.length > 0 && (
            <button className="button button--icon" type="button" disabled={uploading}
              aria-label="Clear selection" title="Clear selection" onClick={() => setPending([])}>
              <X size={17} />
            </button>
          )}
          {pending.length ? (
            <button className="button button--primary" type="button" disabled={uploading || loading}
              onClick={() => void uploadPending()}>
              {uploading ? <LoaderCircle className="spin" size={16} /> : <Upload size={16} />}
              {uploading ? 'Uploading…' : 'Upload files'}
            </button>
          ) : (
            <button className="button button--primary" type="button" onClick={() => fileInput.current?.click()}>
              <Upload size={16} /> Choose files
            </button>
          )}
        </div>
      </section>

      {error && <p className="feedback feedback--error" role="alert"><CircleAlert size={16} /> {error}</p>}
    </>
  )
}
