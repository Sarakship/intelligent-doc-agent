import { useEffect, useState } from 'react'
import { ArrowUpRight, ClipboardCheck, FileStack, FolderCheck, LoaderCircle } from 'lucide-react'
import { request } from '../../lib/api'
import { CategoryBadge } from '../documents/CategoryBadge'
import { DocumentTable } from '../documents/DocumentTable'
import type { DocumentSummary, ReviewDetails } from '../documents/documentModel'
import { buildReviewRows } from './dashboardModel'
import type { Overview } from './dashboardModel'
import '../validation/FindingStatus.css'
import './Dashboard.css'

const categories = [
  ['contract', 'Contracts'], ['invoice', 'Invoices'], ['purchase_order', 'Purchase orders'],
  ['business_policy', 'Policies'], ['other', 'Other'], ['unclassified', 'Unclassified'],
] as const
const PAGE_SIZE = 6

export function Dashboard({ documents, loadingDocuments, onDocument, onFindings, onCategory, refreshVersion }: {
  documents: DocumentSummary[]
  loadingDocuments: boolean
  onDocument: (id: string, review: ReviewDetails) => void
  onFindings: (id: string) => void
  onCategory: (category: (typeof categories)[number][0]) => void
  refreshVersion: number
}) {
  const [overview, setOverview] = useState<Overview>()
  const [error, setError] = useState('')
  const [reviewLimit, setReviewLimit] = useState(PAGE_SIZE)

  useEffect(() => {
    const controller = new AbortController()
    request<Overview>('/api/dashboard', { signal: controller.signal })
      .then((data) => {
        setOverview(data)
        setError('')
      })
      .catch((failure: Error) => {
        if (!controller.signal.aborted) setError(failure.message)
      })
    return () => controller.abort()
  }, [refreshVersion])

  const { reviewDocuments, reviewByDocument } = buildReviewRows(documents, overview ?? { findings: [], review: [] })

  return (
    <>
      <div className="page-heading">
        <h1>Dashboard</h1>
        <p>See which documents need attention and what triggered each finding.</p>
      </div>
      {error ? <p className="feedback feedback--error" role="alert">{error}</p> : !overview || loadingDocuments ? (
        <div className="empty" role="status"><LoaderCircle className="spin" size={22} /> Loading dashboard…</div>
      ) : (
        <div className="dashboard">
          <div className="dashboard-metrics">
            {[
              { label: 'Uploaded documents', value: overview.total_documents, Icon: FileStack },
              { label: 'Analyzed documents', value: overview.analysis.ready ?? 0, Icon: FolderCheck },
              { label: 'Documents to review', value: overview.review.length, Icon: ClipboardCheck },
            ].map(({ label, value, Icon }) => (
              <div className="panel dashboard-metric" key={label}>
                <Icon size={20} aria-hidden="true" />
                <strong>{value}</strong>
                <span>{label}</span>
              </div>
            ))}
          </div>

          <div className="dashboard-breakdown">
            <section className="panel" aria-labelledby="dashboard-categories">
              <div className="panel__header"><h2 id="dashboard-categories">Documents by category</h2></div>
              <ul className="dashboard-categories">
                {categories.map(([key, label]) => {
                  const count = overview.categories[key] ?? 0
                  return (
                    <li key={key}>
                      <button type="button" onClick={() => onCategory(key)}>
                        <CategoryBadge category={key} label={label} />
                        <span className="category-bar" aria-hidden="true">
                          <span style={{ width: `${count / Math.max(1, overview.processing.ready ?? 0) * 100}%` }} />
                        </span>
                        <strong>{count}</strong>
                        <ArrowUpRight size={14} aria-hidden="true" />
                      </button>
                    </li>
                  )
                })}
              </ul>
            </section>
            <section className="panel" aria-labelledby="dashboard-processing">
              <div className="panel__header"><h2 id="dashboard-processing">Processing status</h2></div>
              <dl className="dashboard-status">
                {[
                  ['Ready uploads', overview.processing.ready],
                  ['Failed uploads', overview.processing.failed],
                  ['Analysis pending', overview.analysis.pending],
                  ['Analysis failed', overview.analysis.failed],
                ].map(([label, count]) => <div key={label}><dt>{label}</dt><dd>{count ?? 0}</dd></div>)}
              </dl>
            </section>
          </div>

          <section className="panel" aria-labelledby="dashboard-review">
            <div className="panel__header">
              <h2 id="dashboard-review">Documents to review</h2>
              <span className="count">{reviewDocuments.length}</span>
            </div>
            {reviewDocuments.length === 0 ? <p className="dashboard-empty">No documents need review.</p> : (
              <DocumentTable items={reviewDocuments.slice(0, reviewLimit)} label="Documents to review"
                reviews={reviewByDocument} onFindings={onFindings} onDocument={(id) => {
                  const review = reviewByDocument.get(id)
                  if (review) onDocument(id, review)
                }} />
            )}
            {reviewLimit < reviewDocuments.length && (
              <button type="button" className="button button--subtle dashboard-more"
                onClick={() => setReviewLimit((limit) => limit + PAGE_SIZE)}>Show more documents</button>
            )}
          </section>
        </div>
      )}
    </>
  )
}
