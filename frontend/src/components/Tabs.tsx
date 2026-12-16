import type { ReactNode } from 'react'
import './Tabs.css'

export function Tabs<Key extends string>({ id, label, items, active, onChange }: {
  id: string
  label: string
  items: readonly (readonly [Key, ReactNode])[]
  active: Key
  onChange: (key: Key) => void
}) {
  return (
    <div className="library-tabs" role="tablist" aria-label={label}>
      {items.map(([key, title], index) => (
        <button id={`${id}-tab-${key}`} key={key} type="button" role="tab" aria-selected={active === key}
          aria-controls={`${id}-panel`} tabIndex={active === key ? 0 : -1}
          onClick={() => onChange(key)} onKeyDown={(event) => {
            const next = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: items.length - 1 }[event.key]
            if (next === undefined) return
            event.preventDefault()
            const target = items[(next + items.length) % items.length][0]
            onChange(target)
            document.getElementById(`${id}-tab-${target}`)?.focus()
          }}>
          {title}
        </button>
      ))}
    </div>
  )
}
