import { expect, test } from 'vitest'
import { buildReviewRows } from '../src/features/dashboard/dashboardModel'
import type { DocumentSummary } from '../src/features/documents/documentModel'

test('uses the most important finding and skips deleted documents', () => {
  // A confirmed violation takes priority even when a mismatch was listed first.
  const document: DocumentSummary = {
    id: 'invoice', filename: 'Invoice.pdf', status: 'ready', file_type: 'pdf',
    uploaded_at: '2026-12-13', size_bytes: 1024, category: 'invoice', summary: null,
    ai_status: 'ready', search_status: 'ready', error: null,
  }
  const finding = { document_id: document.id, filename: document.filename, check: 'Invoice check', message: '', sources: [] }
  const result = buildReviewRows([document], {
    findings: [
      { ...finding, status: 'verified_discrepancy' },
      { ...finding, status: 'policy_violation' },
    ],
    review: [
      { document_id: 'deleted', filename: 'Deleted.pdf', action: 'upload', reasons: [] },
      { document_id: document.id, filename: document.filename, action: 'findings', reasons: [] },
    ],
  })
  expect(result.reviewDocuments).toEqual([document])
  expect(result.reviewByDocument.get(document.id)).toMatchObject({ label: 'Policy violation', findingCount: 2 })
})
