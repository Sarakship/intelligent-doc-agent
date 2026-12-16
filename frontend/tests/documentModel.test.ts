import { expect, test } from 'vitest'
import { filterDocuments, groupDocumentsByCategory } from '../src/features/documents/documentModel'
import type { DocumentSummary } from '../src/features/documents/documentModel'

const invoice: DocumentSummary = {
  id: 'invoice', filename: 'Invoice.pdf', status: 'ready', file_type: 'pdf',
  uploaded_at: '2026-12-13', size_bytes: 1024, category: 'invoice', summary: 'Net 30',
  ai_status: 'ready', search_status: 'ready', error: null,
}

test('matches library search terms across the filename and summary', () => {
  // Search terms can match different fields, regardless of case or spacing.
  expect(filterDocuments([invoice], '  INVOICE  Net 30  ')).toEqual([invoice])
  expect(filterDocuments([invoice], 'invoice net 45')).toEqual([])
})

test('groups failed and unclassified uploads independently of their filenames', () => {
  // Upload status takes precedence over category, and absent categories have their own tab.
  const failed = { ...invoice, id: 'failed', status: 'failed' as const }
  const unclassified = { ...invoice, id: 'unclassified', category: null }
  const groups = groupDocumentsByCategory([invoice, failed, unclassified])
  expect(groups.get('invoice')).toEqual([invoice])
  expect(groups.get('failed')).toEqual([failed])
  expect(groups.get('unclassified')).toEqual([unclassified])
})
