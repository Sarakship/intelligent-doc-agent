import { useEffect, useRef, useState } from 'react'
import { CircleAlert, Files, MessageCircle } from 'lucide-react'
import './App.css'
import { request } from './lib/api'
import { Chat } from './features/chat/Chat'
import { Dashboard } from './features/dashboard/Dashboard'
import { DocumentLibrary } from './features/documents/DocumentLibrary'
import type { LibraryTab } from './features/documents/DocumentLibrary'
import { DocumentPreview } from './features/documents/DocumentPreview'
import { DocumentUpload } from './features/documents/DocumentUpload'
import type { DocumentDetail, DocumentSummary, ReviewDetails } from './features/documents/documentModel'

function App() {
  const [view, setView] = useState<'documents' | 'dashboard'>('documents')
  const [dashboardVersion, setDashboardVersion] = useState(0)
  const [documents, setDocuments] = useState<DocumentSummary[]>([])
  const [selection, setSelection] = useState<{ id: string; review?: ReviewDetails; startInFindings?: boolean }>()
  const [library, setLibrary] = useState<{ tab: LibraryTab; version: number }>({ tab: 'all', version: 0 })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [chatOpen, setChatOpen] = useState(false)
  const chatDialog = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const controller = new AbortController()
    request<DocumentSummary[]>('/api/documents', { signal: controller.signal })
      .then((items) => {
        setDocuments(items)
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setError(error.message)
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [])

  function openDocument(id: string, review?: ReviewDetails) {
    chatDialog.current?.close()
    setSelection({ id, review })
  }

  function updateDocument(updated: DocumentDetail) {
    setDocuments((previous) => previous.map((item) => item.id === updated.id
      ? { ...item, category: updated.category, summary: updated.summary, ai_status: updated.ai_status }
      : item))
    setDashboardVersion((version) => version + 1)
  }

  function removeDocument(id: string) {
    setDocuments((previous) => previous.filter((item) => item.id !== id))
    setDashboardVersion((version) => version + 1)
    setSelection(undefined)
    setNotice('Document deleted.')
  }

  function resetLibrary(tab: LibraryTab) {
    setLibrary(({ version }) => ({ tab, version: version + 1 }))
  }

  function addDocuments(uploaded: DocumentSummary[]) {
    setDocuments((previous) => [...uploaded].reverse().concat(previous))
    setDashboardVersion((version) => version + 1)
    resetLibrary('all')
  }

  const selected = documents.find((item) => item.id === selection?.id)

  return (
    <>
      <header className="topbar">
        <div className="topbar__inner">
          <div className="brand"><span className="brand__icon"><Files size={19} /></span>Document Intelligence</div>
          <nav className="primary-nav" aria-label="Workspace">
            <button type="button" aria-current={view === 'documents' ? 'page' : undefined}
              onClick={() => setView('documents')}>Documents</button>
            <button type="button" aria-current={view === 'dashboard' ? 'page' : undefined}
              onClick={() => setView('dashboard')}>Dashboard</button>
          </nav>
          <button className="button button--primary chat-launcher" type="button" aria-haspopup="dialog"
            onClick={() => {
              chatDialog.current?.showModal()
              setChatOpen(true)
            }}>
            <MessageCircle size={17} /> Ask your documents
          </button>
        </div>
      </header>

      <main className="workspace">
        {view === 'dashboard' && (
          <Dashboard documents={documents} loadingDocuments={loading} refreshVersion={dashboardVersion}
            onDocument={openDocument} onFindings={(id) => {
              setSelection({ id, startInFindings: true })
            }} onCategory={(key) => {
              resetLibrary(key)
              setView('documents')
            }} />
        )}
        <div hidden={view !== 'documents'}>
          <div className="page-heading">
            <h1>Documents</h1>
            <p>Browse and summarize your PDF and Word documents.</p>
          </div>

          <DocumentUpload loading={loading} onUploaded={addDocuments} onNotice={setNotice} />
          {error && <p className="feedback feedback--error" role="alert"><CircleAlert size={16} /> {error}</p>}
          {notice && <p className="feedback" role="status">{notice}</p>}
          <DocumentLibrary key={library.version} documents={documents} loading={loading}
            initialTab={library.tab} onDocument={openDocument} />
        </div>
      </main>

      {selected && <DocumentPreview key={selected.id} item={selected} review={selection?.review}
        startInFindings={selection?.startInFindings} onClose={() => setSelection(undefined)}
        onUpdated={updateDocument} onDeleted={removeDocument} onDocument={openDocument} />}

      <dialog ref={chatDialog} className="modal modal--chat panel" aria-labelledby="chat-title"
        onClose={() => setChatOpen(false)}>
        <Chat open={chatOpen} documentIds={documents.filter((item) => item.status === 'ready').map((item) => item.id)}
          onClose={() => chatDialog.current?.close()} onSource={(item) => openDocument(item.document_id)} />
      </dialog>
    </>
  )
}

export default App
