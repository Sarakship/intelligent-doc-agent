import type { DocumentSummary, ReviewDetails } from '../documents/documentModel'
import type { Finding } from '../validation/Findings'
import { validationStatus } from '../validation/validationStatus'

type ReviewItem = {
  document_id: string
  filename: string
  reasons: string[]
  action: 'upload' | 'analyze' | 'fields' | 'findings'
}
export type Overview = {
  total_documents: number
  categories: Record<string, number>
  processing: Record<string, number>
  analysis: Record<string, number>
  findings: Finding[]
  review: ReviewItem[]
}

const reviewLabels = {
  upload: 'Upload failed',
  analyze: 'Analysis needed',
  fields: 'Check document details',
  findings: 'Check results',
}
const findingPriority = ['policy_violation', 'verified_discrepancy', 'potential_risk', 'cannot_validate'] as const

export function buildReviewRows(documents: DocumentSummary[], overview: Pick<Overview, 'findings' | 'review'>) {
  const documentsById = new Map(documents.map((item) => [item.id, item]))
  const findingsByDocument = new Map<string, Finding[]>()
  for (const finding of overview.findings) {
    const findings = findingsByDocument.get(finding.document_id) ?? []
    findings.push(finding)
    findingsByDocument.set(finding.document_id, findings)
  }
  const reviewByDocument = new Map<string, ReviewDetails>()
  const reviewDocuments: DocumentSummary[] = []
  for (const review of overview.review) {
    const item = documentsById.get(review.document_id)
    if (!item) continue
    const findings = findingsByDocument.get(item.id) ?? []
    const topStatus = findingPriority.find((status) => findings.some((finding) => finding.status === status))
    reviewDocuments.push(item)
    reviewByDocument.set(item.id, {
      label: review.action === 'findings' && topStatus ? validationStatus[topStatus] : reviewLabels[review.action],
      reasons: review.reasons,
      findingCount: findings.length,
    })
  }
  return { reviewDocuments, reviewByDocument }
}
