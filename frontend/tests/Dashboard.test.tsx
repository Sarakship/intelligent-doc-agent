import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import App from '../src/App'
import type { Overview } from '../src/features/dashboard/dashboardModel'
import type { DocumentDetail } from '../src/features/documents/documentModel'
import { request } from '../src/lib/api'

vi.mock('../src/lib/api', () => ({ request: vi.fn() }))

Object.assign(HTMLDialogElement.prototype, {
  showModal(this: HTMLDialogElement) { this.open = true },
  close(this: HTMLDialogElement) {
    this.open = false
    this.dispatchEvent(new Event('close'))
  },
})

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
})

test('dashboard shows the analysis above review and stays open after viewing findings', async () => {
  // The modal belongs to the current dashboard view, including after it closes.
  const invoice: DocumentDetail = {
    id: 'invoice', filename: 'Invoice.pdf', file_type: 'pdf', size_bytes: 100, uploaded_at: '2026-12-13',
    status: 'ready', ai_status: 'ready', search_status: 'ready', error: null, category: 'invoice', summary: 'Invoice.',
    attribute_labels: { invoice_date: 'Invoice date' },
    attribute_purposes: { invoice_date: 'check when the invoice was issued' },
    intelligence: { category: 'invoice', summary: 'Invoice.', attributes: {}, missing_information: [] },
  }
  const overview: Overview = {
    total_documents: 1, categories: { invoice: 1 }, processing: { ready: 1 }, analysis: { ready: 1 },
    review: [{ document_id: invoice.id, filename: invoice.filename, action: 'findings', reasons: ['Payment terms differ.'] }],
    findings: [{
      document_id: invoice.id, filename: invoice.filename, check: 'Payment terms', status: 'verified_discrepancy',
      message: 'Payment terms differ.', review_action: 'Please check the agreed payment terms.', sources: [],
    }],
  }
  vi.mocked(request).mockImplementation(async (url) => {
    if (url === '/api/documents') return [invoice]
    if (url === '/api/documents/invoice') return invoice
    if (url.startsWith('/api/dashboard')) return overview
    return { turns: [] }
  })
  render(<App />)

  const dashboard = screen.getByRole('button', { name: 'Dashboard' })
  fireEvent.click(dashboard)
  const findingsButton = await screen.findByRole('button', { name: 'View findings for Invoice.pdf (1)' })
  const processing = screen.getByRole('heading', { name: 'Processing status' })
  expect(screen.getByText('Invoices', { selector: '.category-badge' }).getAttribute('data-category')).toBe('invoice')
  expect(within(screen.getByRole('table', { name: 'Documents to review' }))
    .getByText('Invoice', { selector: '.category-badge' })).toBeTruthy()
  expect(processing.compareDocumentPosition(findingsButton) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  fireEvent.click(findingsButton)

  const dialog = await screen.findByRole('dialog', { name: 'Invoice.pdf' })
  expect(within(dialog).getByText('Category')).toBeTruthy()
  expect(within(dialog).getByText('Invoice', { selector: '.category-badge' })).toBeTruthy()
  await within(dialog).findByText('Please check the agreed payment terms.')
  fireEvent.click(within(dialog).getByRole('tab', { name: 'Missing information' }))
  expect(within(dialog).getByText(/Needed to check when the invoice was issued/)).toBeTruthy()
  fireEvent.click(within(dialog).getByRole('button', { name: 'Close document' }))
  await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Invoice.pdf' })).toBeNull())
  expect(dashboard.getAttribute('aria-current')).toBe('page')
  expect(screen.getByRole('button', { name: 'View findings for Invoice.pdf (1)' })).toBeTruthy()
})
