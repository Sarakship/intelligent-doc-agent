import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowUp, LoaderCircle, MessageCircle, RotateCw, X } from 'lucide-react'
import { request } from '../../lib/api'
import { ChatAnswer } from './ChatAnswer'
import './Chat.css'
import type { Source, Turn } from './chatModel'

export function Chat({ open, documentIds, onClose, onSource }: {
  open: boolean
  documentIds: string[]
  onClose: () => void
  onSource: (source: Source) => void
}) {
  const [turns, setTurns] = useState<Turn[]>([])
  const [question, setQuestion] = useState('')
  const [loading, setLoading] = useState(true)
  const [restarting, setRestarting] = useState(false)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const conversation = useRef<HTMLDivElement>(null)
  const available = new Set(documentIds)
  const busy = loading || sending || restarting

  useEffect(() => {
    const controller = new AbortController()
    request<{ turns: Turn[] }>('/api/chat', { signal: controller.signal })
      .then((history) => {
        if (controller.signal.aborted) return
        setTurns(history.turns)
      })
      .catch((failure: Error) => {
        if (!controller.signal.aborted) setError(failure.message)
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (open && conversation.current) conversation.current.scrollTop = conversation.current.scrollHeight
  }, [open, turns, sending])

  async function restartChat() {
    setRestarting(true)
    setError('')
    try {
      await request<void>('/api/chat/restart', { method: 'POST' })
      setTurns([])
      setQuestion('')
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setRestarting(false)
    }
  }

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !question.trim()) return
    setSending(true)
    setError('')
    try {
      const turn = await request<Turn>('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question }),
      })
      setTurns((previous) => [...previous.slice(-29), turn])
      setQuestion('')
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setSending(false)
    }
  }

  return (
    <section className="chat" aria-labelledby="chat-title">
      <div className="panel__header chat__header">
        <h2 id="chat-title">Ask your documents</h2>
        <div className="chat__actions">
          <button className="button button--subtle" type="button" disabled={busy || turns.length === 0}
            title="Hide messages from this view" onClick={() => setTurns([])}>
            Clear chat
          </button>
          <button className="button button--subtle" type="button" disabled={busy}
            title="Start a new conversation" onClick={() => void restartChat()}>
            <RotateCw size={15} aria-hidden="true" /> {restarting ? 'Restarting…' : 'Restart chat'}
          </button>
          <button className="button button--icon" type="button" aria-label="Close chat" onClick={onClose}><X size={20} /></button>
        </div>
      </div>
      <div ref={conversation} className="chat__turns" role="log" aria-label="Conversation">
        {loading ? <p className="chat__loading" role="status">Loading conversation…</p> : (
          <div className="chat__welcome">
            <span className="chat__avatar"><MessageCircle size={18} aria-hidden="true" /></span>
            <div className="chat__bubble chat__bubble--answer">
              <p><strong>Hello, I’m Quill, your document assistant.</strong></p>
              <p>Ask me to summarize all uploaded documents, compare an invoice with its contract, or check a policy. I’ll point you to the sources I use.</p>
            </div>
          </div>
        )}
        {turns.map((turn) => (
          <article className="chat__turn" key={turn.id}>
            <p className="chat__bubble chat__bubble--question"><span className="sr-only">You: </span>{turn.question}</p>
            <ChatAnswer answer={turn.answer} available={available} onSource={onSource} />
          </article>
        ))}
        {sending && <div className="chat__turn">
          <p className="chat__bubble chat__bubble--question"><span className="sr-only">You: </span>{question}</p>
          <p className="chat__bubble chat__bubble--answer chat__waiting">
            <LoaderCircle className="spin" size={15} aria-hidden="true" /> Checking documents…
          </p>
        </div>}
      </div>
      <form className="chat__form" onSubmit={(event) => void send(event)}>
        <div className="chat__composer">
          <label className="sr-only" htmlFor="chat-question">Question</label>
          <textarea id="chat-question" value={sending ? '' : question} onChange={(event) => setQuestion(event.target.value)}
            rows={2} maxLength={2000} disabled={busy} placeholder="Ask about your documents…" />
          <button type="submit" className="button button--primary chat__send" aria-label="Send message" title="Send message"
            disabled={busy || !question.trim()}>
            <ArrowUp size={20} strokeWidth={2.5} aria-hidden="true" />
          </button>
        </div>
        {error && <p role="alert" className="feedback feedback--error">{error}</p>}
      </form>
    </section>
  )
}
