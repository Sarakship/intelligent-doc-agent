import { useId, useState } from 'react'
import { ArrowUpRight, ChevronDown } from 'lucide-react'
import { validationStatus } from './validationStatus'
import './FindingStatus.css'
import './Findings.css'
import type { FindingStatus } from './validationStatus'

type Evidence = { document_id: string; filename: string; section: string; excerpt: string }
export type Finding = {
  document_id: string
  filename: string
  check: string
  status: FindingStatus
  message: string
  review_action?: string | null
  sources: Evidence[]
}

export function FindingCard({ finding, onDocument }: {
  finding: Finding
  onDocument: (id: string) => void
}) {
  const [expanded, setExpanded] = useState(false)
  const evidenceId = useId()
  const sourceCount = finding.sources.length
  return (
    <li className="finding-row">
      <div className="finding-heading">
        <h3>{finding.check}</h3>
        <small className={`finding-status finding-status--${finding.status}`}>{validationStatus[finding.status]}</small>
      </div>
      <p className="finding-explanation">
        <strong>{finding.status === 'cannot_validate' ? 'What’s missing' : 'What we found'}</strong> {finding.message}
      </p>
      {finding.review_action && (
        <p className="finding-explanation"><strong>What to review</strong> {finding.review_action}</p>
      )}
      {sourceCount > 0 && <>
        <button className="button button--subtle evidence-toggle" type="button" aria-expanded={expanded}
          aria-controls={evidenceId} onClick={() => setExpanded(!expanded)}>
          {expanded ? 'Hide evidence' : 'View evidence'}
          <ChevronDown size={15} aria-hidden="true" />
        </button>
        <div id={evidenceId} className="finding-evidence" hidden={!expanded}>
          {finding.sources.map((source, index) => (
            <div className="evidence-card" key={`${source.document_id}-${source.section}-${index}`}>
              <span className="review-label">{source.document_id === finding.document_id ? 'Document checked' : 'Compared with'}</span>
              {source.document_id !== finding.document_id
                ? <button className="finding-document" type="button" onClick={() => onDocument(source.document_id)}>
                  {source.filename} <ArrowUpRight size={14} aria-hidden="true" />
                </button>
                : <strong>{source.filename}</strong>}
              <span className="evidence-section">{source.section}</span>
              <blockquote>{source.excerpt}</blockquote>
            </div>
          ))}
        </div>
      </>}
    </li>
  )
}
