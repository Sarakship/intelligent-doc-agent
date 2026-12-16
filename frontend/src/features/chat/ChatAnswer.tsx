import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { ElementContent, Root } from 'hast'
import { validationStatus } from '../validation/validationStatus'
import '../validation/FindingStatus.css'
import type { Source, Turn } from './chatModel'

function markCitations(sources: ReadonlyMap<number, Source>) {
  function markChildren(children: ElementContent[]) {
    return children.flatMap<ElementContent>((child) => {
      if (child.type === 'element' && !['a', 'pre', 'code'].includes(child.tagName)) {
        child.children = markChildren(child.children)
      }
      if (child.type !== 'text') return [child]
      return child.value.split(/(\[\d+(?:,\s*\d+)*\])/).filter(Boolean).flatMap<ElementContent>((part) => {
        const match = /^\[(\d+(?:,\s*\d+)*)\]$/.exec(part)
        if (!match) return [{ type: 'text', value: part }]
        const numbers = match[1].split(/,\s*/).map(Number)
        if (!numbers.every((number) => sources.has(number))) return [{ type: 'text', value: part }]
        return numbers.map((number) => ({
          type: 'element', tagName: 'a', properties: { href: `#chat-source-${number}` },
          children: [{ type: 'text', value: `[${number}]` }],
        }))
      })
    })
  }
  return () => (tree: Root) => {
    for (const node of tree.children) {
      if (node.type === 'element' && node.tagName !== 'pre') node.children = markChildren(node.children)
    }
  }
}

function Citation({ source, available, onSource }: {
  source: Source
  available: ReadonlySet<string>
  onSource: (source: Source) => void
}) {
  return (
    <sup className="chat__citation">
      <button type="button" aria-label={`Source ${source.number}: ${source.filename}, ${source.section}`}
        disabled={!available.has(source.document_id)} onClick={() => onSource(source)}>
        [{source.number}]
      </button>
    </sup>
  )
}

export function ChatAnswer({ answer, available, onSource }: {
  answer: Turn['answer']
  available: ReadonlySet<string>
  onSource: (source: Source) => void
}) {
  const sources = new Map(answer.sources.map((source) => [source.number, source]))
  const groups = new Map<string, Turn['answer']['findings']>()
  for (const finding of answer.findings) {
    const key = finding.reviewed_document_id ?? finding.reviewed_document ?? ''
    const group = groups.get(key)
    if (group) group.push(finding)
    else groups.set(key, [finding])
  }
  return (
    <div className="chat__bubble chat__bubble--answer">
      <span className="sr-only">Assistant: </span>
      <div className="chat__markdown">
        <Markdown skipHtml disallowedElements={['img']} remarkPlugins={[remarkGfm]} rehypePlugins={[markCitations(sources)]}
          components={{
            table: ({ node: _node, ...props }) => <div className="chat__table-scroll"><table {...props} /></div>,
            a: ({ node: _node, href, children, ...props }) => {
              const match = /^#chat-source-(\d+)$/.exec(href ?? '')
              const source = match ? sources.get(Number(match[1])) : undefined
              return source ? <Citation source={source} available={available} onSource={onSource} />
                : <a href={href} {...props}>{children}</a>
            },
          }}>{answer.text}</Markdown>
      </div>
      {answer.findings.length > 0 && (
        <div className="chat__findings" role="group" aria-label="Findings">
          {[...groups].map(([key, findings]) => (
            <section className="chat__finding-group" key={key}>
              {findings[0].reviewed_document && <h3>{findings[0].reviewed_document}</h3>}
              <ul aria-label={findings[0].reviewed_document ?? 'Findings'}>
                {findings.map((finding, index) => (
                  <li key={index}>
                    <div className="chat__finding-heading">
                      <strong>{finding.check}</strong>
                      <span className={`finding-status finding-status--${finding.status}`}>{validationStatus[finding.status]}</span>
                    </div>
                    <p>{finding.message}{finding.citations.map((number) => {
                      const source = sources.get(number)
                      return source ? <Citation key={number} source={source} available={available} onSource={onSource} /> : null
                    })}</p>
                    {finding.review_action && <p><strong>What to review</strong> {finding.review_action}</p>}
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
      {answer.sources.length > 0 && (
        <details className="chat__references">
          <summary>Sources · {answer.sources.length}</summary>
          <ul className="chat__sources">
            {answer.sources.map((source) => (
              <li key={source.number}>
                <button type="button" className="button button--subtle" disabled={!available.has(source.document_id)}
                  title={source.excerpt} onClick={() => onSource(source)}>
                  <sup>[{source.number}]</sup> {source.filename} · {source.section}
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
      {answer.tools.length > 0 && (
        <p className="chat__tools">Tools used · {answer.tools.map((tool) => tool.replaceAll('_', ' ')).join(', ')}</p>
      )}
    </div>
  )
}
