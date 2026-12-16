import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { DocumentLibrary } from '../src/features/documents/DocumentLibrary'
import type { DocumentSummary } from '../src/features/documents/documentModel'
import { FindingCard } from '../src/features/validation/Findings'

afterEach(cleanup)

test('library search narrows the visible documents and opens the match', () => {
  // Search updates the table, and the selected row passes its own document ID.
  const invoice: DocumentSummary = {
    id: 'invoice', filename: 'Invoice.pdf', status: 'ready', file_type: 'pdf',
    uploaded_at: '2026-12-13', size_bytes: 1024, category: 'invoice', summary: null,
    ai_status: 'ready', search_status: 'ready', error: null,
  }
  const contract = { ...invoice, id: 'contract', filename: 'Contract.pdf', category: 'contract' }
  const onDocument = vi.fn()
  render(<DocumentLibrary documents={[invoice, contract]} initialTab="all" loading={false} onDocument={onDocument} />)

  expect(screen.getByText('Invoice', { selector: '.category-badge' }).getAttribute('data-category')).toBe('invoice')
  fireEvent.change(screen.getByRole('searchbox', { name: 'Find a document' }), { target: { value: 'contract' } })
  expect(screen.queryByRole('button', { name: 'Invoice.pdf' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Contract.pdf' }))
  expect(onDocument).toHaveBeenCalledWith('contract')
})

test('a finding separates the observation, review action, and evidence', () => {
  // The reviewer can see what to do before opening the source passage.
  render(<ul><FindingCard finding={{
    document_id: 'invoice', filename: 'Invoice.pdf', check: 'Payment terms',
    status: 'verified_discrepancy', message: 'Invoice terms are Net 45. Contract terms are Net 30.',
    review_action: 'Please check the agreed payment terms before scheduling payment.',
    sources: [{ document_id: 'contract', filename: 'Contract.pdf', section: 'Page 1', excerpt: 'Payment due in 30 days.' }],
  }} onDocument={vi.fn()} /></ul>)

  expect(screen.getByText('What we found')).toBeTruthy()
  expect(screen.getByText('What to review')).toBeTruthy()
  expect(screen.getByText('Please check the agreed payment terms before scheduling payment.')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'View evidence' }))
  expect(screen.getByRole('button', { name: 'Contract.pdf' })).toBeTruthy()
})
