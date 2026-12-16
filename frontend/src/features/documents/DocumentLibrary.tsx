import { useState } from 'react'
import { FolderOpen, LoaderCircle, Search } from 'lucide-react'
import { Tabs } from '../../components/Tabs'
import { DocumentTable } from './DocumentTable'
import { filterDocuments, groupDocumentsByCategory } from './documentModel'
import type { DocumentSummary } from './documentModel'

// The content search UI below is disabled. Its API remains available.
// import type { FormEvent } from 'react'
// import { request } from '../../lib/api'

/* Document content search is disabled for now.
type SearchResult = {
  document_id: string
  filename: string
  section: string
  text: string
  score: number
}
*/

const libraryTabs = [
  ['all', 'All documents'], ['contract', 'Contracts'], ['invoice', 'Invoices'],
  ['purchase_order', 'Purchase orders'], ['business_policy', 'Policies'], ['other', 'Other'],
  ['unclassified', 'Unclassified'], ['failed', 'Failed uploads'],
] as const

export type LibraryTab = (typeof libraryTabs)[number][0]
const PAGE_SIZE = 12

export function DocumentLibrary({ documents, loading, initialTab, onDocument }: {
  documents: DocumentSummary[]
  loading: boolean
  initialTab: LibraryTab
  onDocument: (id: string) => void
}) {
  const [activeTab, setActiveTab] = useState(initialTab)
  const [page, setPage] = useState(0)
  const [libraryQuery, setLibraryQuery] = useState('')
  // const [error, setError] = useState('')
  /*
  const [query, setQuery] = useState('')
  const [searching, setSearching] = useState(false)
  const [searchResults, setSearchResults] = useState<SearchResult[]>([])
  const [searched, setSearched] = useState(false)
  */

  /*
  async function runSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const searchQuery = query.trim()
    if (searchQuery.length < 2) {
      setError('Search for at least two characters.')
      return
    }
    setSearching(true)
    setError('')
    setSearched(false)
    try {
      setSearchResults(await request<SearchResult[]>(`/api/search?q=${encodeURIComponent(searchQuery)}`))
      setSearched(true)
    } catch (error) {
      setError((error as Error).message)
    } finally {
      setSearching(false)
    }
  }

  */

  const grouped = groupDocumentsByCategory(documents)
  const categoryDocuments = activeTab === 'all' ? documents : grouped.get(activeTab) ?? []
  const visibleDocuments = filterDocuments(categoryDocuments, libraryQuery)
  const pageCount = Math.max(1, Math.ceil(visibleDocuments.length / PAGE_SIZE))
  const currentPage = Math.min(page, pageCount - 1)

  function chooseTab(tab: LibraryTab) {
    setActiveTab(tab)
    setPage(0)
  }

  return (
    <>
      <section className="panel library" aria-labelledby="library-title">
        <div className="panel__header library-header">
          <div><h2 id="library-title">Document library</h2>
            <p className="library-count" aria-live="polite">
              {loading ? 'Loading documents…' : `${visibleDocuments.length} ${visibleDocuments.length === 1 ? 'document' : 'documents'}`}
            </p>
          </div>
          <label className="library-search">
            <Search size={17} aria-hidden="true" />
            <span className="sr-only">Find a document</span>
            <input type="search" value={libraryQuery} placeholder="Find by name or keyword" onChange={(event) => {
              setLibraryQuery(event.target.value)
              setPage(0)
            }} />
          </label>
        </div>
        <div className="library-category-tabs">
          <Tabs id="library" label="Document categories" active={activeTab} onChange={chooseTab}
            items={libraryTabs.map(([key, label]) => [key, <>
              {label} <span className="count">{key === 'all' ? documents.length : grouped.get(key)?.length ?? 0}</span>
            </>])} />
        </div>
        <div id="library-panel" role="tabpanel" aria-labelledby={`library-tab-${activeTab}`} tabIndex={0}>
          {loading ? (
            <div className="empty" role="status"><LoaderCircle className="spin" size={22} /> Loading documents…</div>
          ) : visibleDocuments.length ? (
            <DocumentTable items={visibleDocuments.slice(currentPage * PAGE_SIZE, (currentPage + 1) * PAGE_SIZE)}
              onDocument={onDocument} />
          ) : (
            <div className="empty">
              <span className="empty__icon"><FolderOpen size={22} aria-hidden="true" /></span>
              <p>{libraryQuery.trim() ? 'No documents match your search.' : activeTab === 'all' ? 'No documents uploaded' : 'No documents in this category'}</p>
            </div>
          )}
          {pageCount > 1 && <nav className="library-pagination" aria-label="Document pages">
            <button type="button" className="button button--subtle" disabled={currentPage === 0}
              onClick={() => setPage(currentPage - 1)}>Previous</button>
            <span>Page {currentPage + 1} of {pageCount}</span>
            <button type="button" className="button button--subtle" disabled={currentPage + 1 === pageCount}
              onClick={() => setPage(currentPage + 1)}>Next</button>
          </nav>}
        </div>
      </section>

      {/*
      <details className="search-box">
        <summary><Search size={17} aria-hidden="true" /> Search document content</summary>
        <form className="search-form" onSubmit={(event) => void runSearch(event)}>
          <label className="sr-only" htmlFor="search-query">Search documents</label>
          <input id="search-query" value={query} onChange={(event) => {
            setQuery(event.target.value)
            setSearched(false)
            setSearchResults([])
          }} placeholder="e.g. payment terms or approval threshold" />
          <button className="button button--primary" type="submit" disabled={searching}>
            {searching ? 'Searching…' : 'Search'}
          </button>
        </form>
        {searched && searchResults.length === 0 && <p className="search-empty" role="status">No matching documents.</p>}
        {searchResults.length > 0 && <div className="search-results">
          {searchResults.map((result) => (
            <button type="button" className="search-result" key={`${result.document_id}-${result.section}`}
              onClick={() => onDocument(result.document_id)}>
              <strong>{result.filename}</strong>
              <p>{result.text}</p>
            </button>
          ))}
        </div>}
      </details>
      */}
    </>
  )
}
