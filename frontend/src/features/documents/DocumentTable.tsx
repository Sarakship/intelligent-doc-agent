import { CircleAlert, CircleCheck, FileText } from 'lucide-react'
import { CategoryBadge } from './CategoryBadge'
import { dateFormat, sizeLabel } from './documentModel'
import type { DocumentSummary, ReviewDetails } from './documentModel'

export function DocumentTable({ items, onDocument, label = 'Uploaded documents', reviews, onFindings }: {
  items: DocumentSummary[]
  onDocument: (id: string) => void
  label?: string
  reviews?: ReadonlyMap<string, ReviewDetails>
  onFindings?: (id: string) => void
}) {
  return (
    <div className="document-table-wrap" role="region" aria-label={label} tabIndex={0}>
      <table className="document-table" aria-label={label}>
        <thead><tr>
          <th scope="col">Document name</th><th scope="col">Status</th><th scope="col">Category</th>
          {reviews && <><th scope="col">Review</th><th scope="col">Findings</th></>}
          <th scope="col">File details</th><th scope="col">Uploaded</th>
        </tr></thead>
        <tbody>
          {items.map((item) => {
            const review = reviews?.get(item.id)
            const ready = item.status === 'ready'
            const StatusIcon = ready ? CircleCheck : CircleAlert
            return (
              <tr key={item.id}>
                <th scope="row">
                  <div className="document-name-cell">
                    <span className="file-icon"><FileText size={17} aria-hidden="true" /></span>
                    <button className="document-name" type="button" aria-haspopup="dialog" onClick={() => onDocument(item.id)}>
                      {item.filename}
                    </button>
                  </div>
                </th>
                <td>
                  <span className={`status status--${item.status}`}>
                    <StatusIcon size={13} aria-hidden="true" /> {ready ? 'Ready' : 'Failed'}
                  </span>
                  {ready && item.ai_status !== 'ready' && <small className="document-analysis-status">
                    {item.ai_status === 'failed' ? 'Analysis failed' : 'Analysis pending'}
                  </small>}
                </td>
                <td>{ready ? <CategoryBadge category={item.category} /> : '—'}</td>
                {reviews && <>
                  <td>{review && <span className="finding-status">{review.label}</span>}</td>
                  <td>
                    {review && review.findingCount > 0 && onFindings ? (
                      <button className="document-name" type="button" aria-haspopup="dialog"
                        aria-label={`View findings for ${item.filename} (${review.findingCount})`}
                        onClick={() => onFindings(item.id)}>
                        View findings ({review.findingCount})
                      </button>
                    ) : review?.findingCount ?? 0}
                  </td>
                </>}
                <td>{item.file_type.toUpperCase() || 'File'} · {sizeLabel(item.size_bytes)}</td>
                <td className="document-upload-date">{dateFormat.format(new Date(item.uploaded_at))}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
