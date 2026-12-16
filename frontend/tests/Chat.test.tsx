import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Chat } from '../src/features/chat/Chat'
import type { Turn } from '../src/features/chat/chatModel'
import { request } from '../src/lib/api'

vi.mock('../src/lib/api', () => ({ request: vi.fn() }))

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
})

const documentIds = ['invoice']
const turn: Turn = {
  id: 1,
  question: 'What did you find?',
  document_ids: [],
  answer: {
    text: '### Summary\n\n- The invoice is **unpaid**. [1]',
    findings: [],
    sources: [{ number: 1, document_id: 'invoice', filename: 'Invoice.pdf', section: 'Page 1', excerpt: 'Unpaid.' }],
    tools: [],
  },
}

test('chat sends a question across the library without a document picker', async () => {
  // An earlier scoped turn must not limit new questions now the picker is gone.
  vi.mocked(request).mockResolvedValueOnce({ turns: [], document_ids: ['invoice'] }).mockResolvedValueOnce(turn)
  render(<Chat open documentIds={documentIds} onClose={vi.fn()} onSource={vi.fn()} />)

  await screen.findByText('Hello, I’m Quill, your document assistant.')
  expect(screen.queryByRole('checkbox')).toBeNull()
  fireEvent.change(screen.getByRole('textbox', { name: 'Question' }), { target: { value: turn.question } })
  fireEvent.click(screen.getByRole('button', { name: 'Send message' }))

  await screen.findByRole('heading', { name: 'Summary' })
  expect(request).toHaveBeenLastCalledWith('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question: turn.question }),
  })
})

test('chat renders formatted replies and lets the user open a source', async () => {
  // A Markdown list becomes visible markup, and clicking a citation opens its document.
  vi.mocked(request).mockResolvedValue({ turns: [turn] })
  const onSource = vi.fn()
  render(<Chat open documentIds={documentIds} onClose={vi.fn()} onSource={onSource} />)

  await screen.findByRole('heading', { name: 'Summary' })
  expect(screen.getByText('unpaid').tagName).toBe('STRONG')
  const citation = screen.getByRole('button', { name: 'Source 1: Invoice.pdf, Page 1' })
  expect(citation.closest('sup')).not.toBeNull()
  fireEvent.click(citation)
  const sourceToggle = screen.getByText('Sources · 1')
  expect(sourceToggle.closest('details')?.open).toBe(false)
  fireEvent.click(sourceToggle)
  fireEvent.click(screen.getByRole('button', { name: /\[1\].*Invoice\.pdf.*Page 1/ }))
  expect(onSource).toHaveBeenCalledTimes(2)
  expect(onSource).toHaveBeenLastCalledWith(turn.answer.sources[0])
})

test('a grouped citation links to each library source', async () => {
  // Library answers sometimes cite several documents in one set of brackets.
  vi.mocked(request).mockResolvedValue({ turns: [{
    ...turn,
    answer: {
      ...turn.answer,
      text: 'Payment terms differ [1, 2].',
      sources: [
        ...turn.answer.sources,
        { number: 2, document_id: 'contract', filename: 'Contract.pdf', section: 'Page 1', excerpt: 'Net 30.' },
      ],
    },
  }] })
  const onSource = vi.fn()
  render(<Chat open documentIds={['invoice', 'contract']} onClose={vi.fn()} onSource={onSource} />)

  expect((await screen.findByRole('button', { name: 'Source 1: Invoice.pdf, Page 1' })).closest('sup')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Source 2: Contract.pdf, Page 1' }))
  expect(onSource).toHaveBeenCalledWith(expect.objectContaining({ document_id: 'contract' }))
})

test('library findings link only their own evidence', async () => {
  // An information gap identifies the reviewed file without borrowing another finding's source.
  vi.mocked(request).mockResolvedValue({ turns: [{
    ...turn,
    answer: {
      ...turn.answer,
      text: 'Review checks flagged two items.',
      findings: [
        { check: 'Payment terms', status: 'verified_discrepancy', message: 'The terms differ.',
          reviewed_document: 'Invoice.pdf', reviewed_document_id: 'invoice', citations: [1] },
        { check: 'Contract approval', status: 'cannot_validate', message: 'The approval limit is missing.',
          reviewed_document: 'Contract.pdf', reviewed_document_id: 'contract', citations: [] },
        { check: 'Invoice amount', status: 'verified_discrepancy', message: 'The amount exceeds the limit.',
          reviewed_document: 'Invoice.pdf', reviewed_document_id: 'invoice', citations: [] },
      ],
    },
  }] })
  const onSource = vi.fn()
  render(<Chat open documentIds={documentIds} onClose={vi.fn()} onSource={onSource} />)

  const findings = within(await screen.findByRole('group', { name: 'Findings' }))
  const supported = findings.getByRole('list', { name: 'Invoice.pdf' })
  const missing = findings.getByRole('list', { name: 'Contract.pdf' })
  expect(within(supported).getAllByRole('listitem')).toHaveLength(2)
  fireEvent.click(within(supported).getByRole('button', { name: 'Source 1: Invoice.pdf, Page 1' }))
  expect(onSource).toHaveBeenCalledWith(turn.answer.sources[0])
  expect(within(missing).getByText('The approval limit is missing.')).toBeTruthy()
  expect(within(missing).queryByRole('button')).toBeNull()
})

test('restart chat starts a fresh conversation after the server confirms it', async () => {
  // Restart resets server context and clears the visible messages and draft.
  vi.mocked(request).mockResolvedValueOnce({ turns: [turn] }).mockResolvedValueOnce(undefined)
  render(<Chat open documentIds={documentIds} onClose={vi.fn()} onSource={vi.fn()} />)

  await screen.findByText(turn.question)
  const draft = screen.getByRole('textbox', { name: 'Question' }) as HTMLTextAreaElement
  fireEvent.change(draft, { target: { value: 'Another question' } })
  fireEvent.click(screen.getByRole('button', { name: 'Restart chat' }))

  await waitFor(() => expect(screen.queryByText(turn.question)).toBeNull())
  expect(draft.value).toBe('')
  expect(request).toHaveBeenLastCalledWith('/api/chat/restart', { method: 'POST' })
})

test('saved Markdown tables render as cells with clickable citations', async () => {
  vi.mocked(request).mockResolvedValue({ turns: [{
    ...turn,
    answer: {
      ...turn.answer,
      text: '| Filename | Payment Terms | Citation |\n| :--- | :--- | :--- |\n| Invoice.pdf | Net 45 | [1] |',
    },
  }] })
  const onSource = vi.fn()
  render(<Chat open documentIds={documentIds} onClose={vi.fn()} onSource={onSource} />)

  const table = within(await screen.findByRole('table'))
  expect(table.getByRole('columnheader', { name: 'Payment Terms' })).toBeTruthy()
  expect(table.getByRole('cell', { name: 'Net 45' })).toBeTruthy()
  fireEvent.click(table.getByRole('button', { name: 'Source 1: Invoice.pdf, Page 1' }))
  expect(onSource).toHaveBeenCalledWith(turn.answer.sources[0])
})
