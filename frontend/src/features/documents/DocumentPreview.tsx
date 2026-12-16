import { useEffect, useRef, useState } from 'react'
import { Download, ExternalLink, Pencil, RotateCw, Trash2, X } from 'lucide-react'
import { request } from '../../lib/api'
import { categories, dateFormat, sizeLabel } from './documentModel'
import { CategoryBadge } from './CategoryBadge'
import type { DocumentDetail, DocumentSummary, ReviewDetails } from './documentModel'
import { FindingCard } from '../validation/Findings'
import type { Finding } from '../validation/Findings'
import { Tabs } from '../../components/Tabs'

const reviewTab = ['review', 'Review required'] as const
const analysisTabs = [['analysis', 'Analysis'], ['missing', 'Missing information']] as const
const detailTabs = [...analysisTabs, ['findings', 'Findings & evidence']] as const
type DetailTab = (typeof detailTabs)[number][0] | typeof reviewTab[0]

function DocumentFindings({ id, onDocument }: { id: string; onDocument: (id: string) => void }) {
  const [findings, setFindings] = useState<Finding[]>()
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    request<{ findings: Finding[] }>(`/api/dashboard?document_id=${encodeURIComponent(id)}`, { signal: controller.signal })
      .then((result) => setFindings(result.findings))
      .catch((failure: Error) => {
        if (!controller.signal.aborted) setError(failure.message)
      })
    return () => controller.abort()
  }, [id])

  if (error) return <p className="feedback feedback--error" role="alert">{error}</p>
  if (!findings) return <p role="status">Checking this document…</p>
  if (!findings.length) return <p>No issues found in the checks run on this document.</p>
  return (
    <ul className="finding-list document-findings">
      {findings.map((finding) => <FindingCard key={finding.check} finding={finding} onDocument={onDocument} />)}
    </ul>
  )
}

export function DocumentPreview({ item, review, startInFindings, onClose, onUpdated, onDeleted, onDocument }: {
  item: DocumentSummary
  review?: ReviewDetails
  startInFindings?: boolean
  onClose: () => void
  onUpdated: (item: DocumentDetail) => void
  onDeleted: (id: string) => void
  onDocument: (id: string) => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const categorySelect = useRef<HTMLSelectElement>(null)
  const [detail, setDetail] = useState<DocumentDetail>()
  const [loadError, setLoadError] = useState('')
  const [error, setError] = useState('')
  const [tab, setTab] = useState<DetailTab>(review ? 'review' : startInFindings ? 'findings' : 'analysis')
  const [draftCategory, setDraftCategory] = useState<string>()
  const [busy, setBusy] = useState<'analysis' | 'delete'>()
  const editing = draftCategory !== undefined
  const intelligence = detail?.intelligence
  const labels = detail?.attribute_labels ?? {}
  const purposes = detail?.attribute_purposes ?? {}
  const attributes = intelligence?.attributes ?? {}
  const present = [...new Set([...Object.keys(labels), ...Object.keys(attributes)])]
    .filter((key) => attributes[key] != null && attributes[key] !== '')
  const missing = Object.entries(labels).filter(([key]) => attributes[key] == null || attributes[key] === '')
  const notes = (intelligence?.missing_information ?? []).filter((note) => !missing.some(([key]) => key === note))
  const tabs = review ? (item.status === 'failed' ? [reviewTab] : [reviewTab, ...analysisTabs]) : detailTabs

  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal()
  }, [])

  useEffect(() => {
    if (editing && tab === 'analysis') categorySelect.current?.focus()
  }, [editing, tab])

  useEffect(() => {
    if (item.status === 'failed') return
    const controller = new AbortController()
    request<DocumentDetail>(`/api/documents/${encodeURIComponent(item.id)}`, { signal: controller.signal })
      .then(setDetail)
      .catch((failure: Error) => {
        if (!controller.signal.aborted) setLoadError(failure.message)
      })
    return () => controller.abort()
  }, [item.id, item.status])

  async function analyze(category?: string) {
    setBusy('analysis')
    setError('')
    try {
      const endpoint = `/api/documents/${encodeURIComponent(item.id)}`
      const updated = category
        ? await request<DocumentDetail>(`${endpoint}/category`, {
          method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ category }),
        })
        : await request<DocumentDetail>(`${endpoint}/analysis${intelligence ? '?refresh=true' : ''}`, { method: 'POST' })
      setDetail(updated)
      setDraftCategory(undefined)
      onUpdated(updated)
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(undefined)
    }
  }

  async function remove() {
    if (!window.confirm(`Delete “${item.filename}”?`)) return
    setBusy('delete')
    setError('')
    try {
      await request<void>(`/api/documents/${encodeURIComponent(item.id)}`, { method: 'DELETE' })
      onDeleted(item.id)
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setBusy(undefined)
    }
  }

  return (
    <dialog ref={dialog} className="modal modal--document panel" aria-labelledby="summary-title"
      onClose={onClose} onCancel={(event) => { if (busy) event.preventDefault() }}>
      <div className="panel__header">
        <h2 id="summary-title">{item.filename}</h2>
        <button className="button button--icon" type="button" aria-label="Close document"
          disabled={Boolean(busy)} onClick={() => dialog.current?.close()}><X size={20} /></button>
      </div>
      <div className="preview__body">
        <div className="preview__meta">
          <span className="preview__category">
            <strong>Category</strong>
            <CategoryBadge category={detail?.category ?? item.category} />
          </span>
          <span>{item.file_type.toUpperCase() || 'File'} · {sizeLabel(item.size_bytes)}</span>
          <span>{dateFormat.format(new Date(item.uploaded_at))}</span>
        </div>
        <div className="document-actions">
          {item.status === 'ready' && <a className="button button--subtle original-link"
            href={`/api/documents/${encodeURIComponent(item.id)}/original`}
            target={item.file_type === 'pdf' ? '_blank' : undefined} rel="noopener">
            {item.file_type === 'pdf' ? <ExternalLink size={15} aria-hidden="true" /> : <Download size={15} aria-hidden="true" />}
            {item.file_type === 'pdf' ? 'Open original PDF' : 'Download Word document'}
          </a>}
          {intelligence && <button className="button button--subtle" type="button" disabled={Boolean(busy)}
            onClick={() => { setTab('analysis'); setDraftCategory(intelligence.category); setError('') }}>
            <Pencil size={15} aria-hidden="true" /> Edit category
          </button>}
          <button className="button button--delete" type="button" disabled={Boolean(busy)} onClick={() => void remove()}>
            <Trash2 size={15} aria-hidden="true" /> {busy === 'delete' ? 'Deleting…' : 'Delete document'}
          </button>
        </div>
        {error && <p className="feedback feedback--error" role="alert">{error}</p>}
        {item.status === 'failed' && !review ? (
          <p className="feedback feedback--error" role="alert">{item.error ?? 'Upload failed.'}</p>
        ) : tab !== 'review' && !detail ? (
          <p className={`feedback${loadError ? ' feedback--error' : ''}`} role={loadError ? 'alert' : 'status'}>{loadError || 'Loading document…'}</p>
        ) : (
          <>
            <Tabs id="document-detail" label="Document details" items={tabs} active={tab} onChange={setTab} />
            <div className="document-tab-panel" id="document-detail-panel" role="tabpanel" aria-labelledby={`document-detail-tab-${tab}`} tabIndex={0}>
              {tab === 'review' && review && <>
                <h3>{review.label}</h3>
                <ul>{review.reasons.map((reason, index) => <li key={index}>{reason}</li>)}</ul>
              </>}
              {tab === 'analysis' && detail && <>
                {draftCategory !== undefined && <form className="category-editor" onSubmit={(event) => {
                  event.preventDefault()
                  void analyze(draftCategory)
                }}>
                  <label htmlFor="category">Document category</label>
                  <select ref={categorySelect} id="category" value={draftCategory} disabled={Boolean(busy)} onChange={(event) => setDraftCategory(event.target.value)}>
                    {categories.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
                  </select>
                  <button className="button button--primary" type="submit" disabled={Boolean(busy)}>
                    {busy === 'analysis' ? 'Re-extracting…' : 'Save and re-extract'}
                  </button>
                  <button className="button" type="button" disabled={Boolean(busy)} onClick={() => { setDraftCategory(undefined); setError('') }}>Cancel</button>
                </form>}
                {intelligence ? <>
                  <div className="analysis-cards">
                    <section className="analysis-card analysis-card--summary" aria-labelledby="analysis-summary">
                      <div className="analysis-card__header">
                        <h3 id="analysis-summary">Summary</h3>
                        <button className="button button--subtle" type="button" disabled={Boolean(busy)}
                          onClick={() => void analyze()}>
                          <RotateCw size={15} aria-hidden="true" /> {busy === 'analysis' ? 'Analyzing…' : 'Re-run analysis'}
                        </button>
                      </div>
                      <p className="document-summary">{intelligence.summary}</p>
                    </section>
                    <section className="analysis-card" aria-labelledby="analysis-classification">
                      <div className="analysis-card__header">
                        <h3 id="analysis-classification">Classification</h3>
                        <CategoryBadge category={intelligence.category} />
                      </div>
                      {intelligence.rationale && <p>{intelligence.rationale}</p>}
                      {intelligence.entities?.length ? <p><strong>Entities</strong> {intelligence.entities.join(', ')}</p> : null}
                    </section>
                  </div>
                  {present.length > 0 && <section className="extracted-fields" aria-labelledby="extracted-fields-title">
                    <h3 id="extracted-fields-title">Extracted information</h3>
                    <dl>{present.map((key) => (
                      <div key={key}><dt>{labels[key] ?? key.replaceAll('_', ' ')}</dt>
                        <dd>{typeof attributes[key] === 'boolean' ? (attributes[key] ? 'Yes' : 'No') : attributes[key]}</dd></div>
                    ))}</dl>
                  </section>}
                </> : <>
                  <p>{detail.ai_status === 'failed' ? 'Analysis failed. Try again to extract a summary and fields.' : 'Analyze this document to extract its summary and fields.'}</p>
                  <button className="button button--primary analysis-retry" type="button" disabled={Boolean(busy)} onClick={() => void analyze()}>
                    {busy === 'analysis' ? 'Analyzing…' : detail.ai_status === 'failed' ? 'Retry analysis' : 'Analyze document'}
                  </button>
                </>}
              </>}
              {tab === 'missing' && (
                !intelligence ? <p>Run analysis to see which fields are missing.</p> : missing.length || notes.length ? (
                  <>
                    {missing.length > 0 && <><h3>Missing from the extracted details</h3><ul>{missing.map(([key, label]) => (
                      <li key={key}><strong>{label}</strong>{purposes[key] && `. Needed to ${purposes[key]}.`}</li>
                    ))}</ul></>}
                    {notes.length > 0 && <><h3>Extraction notes</h3><ul>
                      {notes.map((note, index) => <li key={index}>{labels[note] ?? note.replaceAll('_', ' ')}</li>)}
                    </ul></>}
                  </>
                ) : <p>No missing or ambiguous fields were flagged.</p>
              )}
              {tab === 'findings' && (
                !intelligence ? <p>Run analysis before checking this document.</p>
                  : intelligence.category === 'contract' || intelligence.category === 'invoice'
                    ? <DocumentFindings id={item.id} onDocument={(id) => { if (!busy) onDocument(id) }} />
                    : <p>Validation checks apply to invoices and contracts.</p>
              )}
            </div>
          </>
        )}
      </div>
    </dialog>
  )
}
