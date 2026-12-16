import type { FindingStatus } from '../validation/validationStatus'

export type Source = {
  number: number
  document_id: string
  filename: string
  section: string
  excerpt: string
}

export type Turn = {
  id: number
  question: string
  document_ids: string[]
  answer: {
    text: string
    sources: Source[]
    findings: {
      check: string
      status: FindingStatus
      message: string
      review_action?: string | null
      reviewed_document?: string | null
      reviewed_document_id?: string | null
      citations: number[]
    }[]
    tools: string[]
  }
}
