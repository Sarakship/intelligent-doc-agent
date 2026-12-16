export type ReviewDetails = {
  label: string
  reasons: string[]
  findingCount: number
}

export type DocumentSummary = {
  id: string
  filename: string
  file_type: string
  uploaded_at: string
  size_bytes: number
  status: 'ready' | 'failed'
  error: string | null
  ai_status: 'pending' | 'ready' | 'failed'
  search_status: 'pending' | 'ready' | 'failed'
  category: string | null
  summary: string | null
}

export type DocumentDetail = DocumentSummary & {
  attribute_labels: Record<string, string>
  attribute_purposes: Record<string, string>
  intelligence: {
    category: string
    summary: string
    attributes: Record<string, string | number | boolean | null>
    missing_information: string[]
    entities?: string[]
    rationale?: string
  } | null
}

export const categories = [
  ['contract', 'Contract'], ['invoice', 'Invoice'], ['purchase_order', 'Purchase order'],
  ['business_policy', 'Business policy'], ['other', 'Other'],
] as const

export function categoryLabel(category: string | null) {
  return categories.find(([key]) => key === category)?.[1] ?? 'Unclassified'
}

export function sizeLabel(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 ** 2).toFixed(1)} MB`
}

export const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })

export function groupDocumentsByCategory(documents: DocumentSummary[]) {
  const grouped = new Map<string, DocumentSummary[]>()
  for (const item of documents) {
    const key = item.status === 'failed' ? 'failed' : item.category ?? 'unclassified'
    const group = grouped.get(key) ?? []
    group.push(item)
    grouped.set(key, group)
  }
  return grouped
}

export function filterDocuments(documents: DocumentSummary[], query: string) {
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
  if (!terms.length) return documents
  return documents.filter((item) => {
    const searchable = [item.filename, item.category, categoryLabel(item.category), item.summary, item.file_type, item.status]
      .join(' ').toLowerCase()
    return terms.every((term) => searchable.includes(term))
  })
}
