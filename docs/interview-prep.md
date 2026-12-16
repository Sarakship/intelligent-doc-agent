# Document Intelligence interview prep

Start with the 60-second explanation and rehearse the demo once. Use the question bank when you want to practice one area in more depth.

## 1. The 60-second explanation

> I built a small document intelligence app for reviewing invoices, contracts, and policies. Users upload PDFs or Word files and get a summary, extracted business fields, and review findings. FastAPI parses the text, Gemini returns structured analysis, and SQLite stores it. For chat, one Gemini agent can retrieve relevant passages from FAISS, look up metadata, or run Python validation rules. Python checks the evidence and decides the outcome. In the demo, the app can show a confirmed policy violation, a payment-term mismatch, and a missing contract reference.

[One-day backend walkthrough](backend-study-guide.md) · [Architecture diagram](architecture.md) · [Local setup](../README.md#run-locally)

## 2. Walk through the code in four steps

| Step | What to say | Where to point |
| --- | --- | --- |
| **UI** | React renders the upload form, category tabs, searchable library, document preview, review dashboard, and chat. The app shell coordinates navigation. Chat shows formatted replies, findings, and clickable sources. New chat questions use the full ready-document library. | [App.tsx](../frontend/src/App.tsx), [feature folders](../frontend/src/features), [HTTP helper](../frontend/src/lib/api.ts) |
| **API and upload** | FastAPI groups endpoints by feature. It checks file size and type, extracts labeled sections, stores the original on disk, and records parsing, analysis, and indexing outcomes separately. A document can remain readable while its analysis needs a retry. Re-analysis uses saved text and replaces the prior result after success. | [Documents router](../backend/app/routers/documents.py), [Parsers](../backend/app/services/parsing.py), [Structured extraction](../backend/app/services/intelligence.py), [SQLite setup](../backend/app/storage/database.py) |
| **RAG and agent** | At upload time, MiniLM embeds document sections. At question time, FAISS compares normalized vectors and returns up to four relevant passages to the agent’s search tool. SQLite supplies the passage text and page or section label. Gemini gets the selected tool results and can cite them. Chat also has metadata and validation tools and a route for library-wide summaries and reviews. | [Search](../backend/app/services/search.py), [Agent](../backend/app/services/agent.py), [Library review](../backend/app/services/library_review.py) |
| **Validation and evidence** | Python matches an invoice to its contract by contract ID, compares payment terms and amounts, and checks approval rules when a policy applies. It looks for supporting source text and returns separate outcomes for a mismatch, a confirmed violation, approval needed, or an incomplete check. Chat and the dashboard share this logic. | [Validation rules](../backend/app/services/validation.py), [Dashboard router](../backend/app/routers/dashboard.py) |

### APIs worth knowing

| API | Purpose |
| --- | --- |
| `POST /api/documents`, `GET /api/documents` | Upload a multipart batch or list documents and processing status. |
| `GET /api/documents/{id}`, `GET /api/documents/{id}/original` | Read saved analysis and sections, or open the original file. |
| `POST /api/documents/{id}/analysis?refresh=true`, `PATCH /api/documents/{id}/category`, `DELETE /api/documents/{id}` | Re-run analysis, correct a category and re-extract, or delete a document. |
| `GET /api/chat`, `POST /api/chat` | Read saved turns or send a question. The response contains answer text, sources, findings, and tools used. |
| `GET /api/dashboard`, `GET /api/search?q=...` | Return review results or run standalone semantic search. The dashboard also accepts a `document_id` filter. |
| `DELETE /api/chat/history`, `POST /api/chat/restart`, `GET /api/health` | Hide saved turns, start a fresh conversation, or check whether a Gemini key is configured. |

You can show the API schemas at [FastAPI Swagger UI](http://127.0.0.1:8001/docs) when the backend is running.

## 3. A three-minute demo

Upload the five files from the [simple demo pack](../output/Simple-Document-Intelligence-Demo.zip) into a fresh demo library so there is one approval policy.

1. **Show extraction.** Open the contract. Point out the summary, category, stored contract ID, invoice cap, and payment terms.
2. **Show a decision with evidence.** In the dashboard, open **View findings** for DEMO-I101. The policy requires approval before paying invoices over USD 1,000. The invoice totals USD 1,200 and explicitly says it was paid without approval. Expand the invoice and policy excerpts.
3. **Show two other outcomes.** DEMO-I102 has a Net 45 versus Net 30 mismatch. DEMO-I103 needs manual review because the contract reference is missing. A missing reference prevents the comparison.
4. **Show clarification and RAG.** Ask “Does the contract comply with its invoice?” and then reply “DEMO-I102” when it asks you to choose. To demonstrate semantic retrieval separately, ask “What does the company policy say about approving payments? Find the relevant text and cite it.” Look for a source citation and the search tool in the response.

## 4. What the tests prove

| Suite | What to describe |
| --- | --- |
| **Frontend** | Vitest component tests check document filtering, dashboard navigation, chat submission and restart, and clickable sources. Unit tests cover library filtering, grouping, and review priority. Component tests run in jsdom and mock HTTP where needed. |
| **Backend unit tests** | Unit tests cover extraction schemas, legacy invoice fields, invoice clarification, Net-day terms, invalid monetary values, exact amount evidence, and contradictory payment statements. |
| **Backend API tests** | FastAPI’s test client and temporary SQLite databases exercise startup, clarification, chat restart, library review citations, upload failures, re-analysis, dashboard evidence, and search. Gemini is stubbed and search uses fixture vectors. There are 46 backend tests in total, including the unit tests. |

```bash
# From the project root
(cd backend && .venv/bin/python -m unittest discover -v)
(cd frontend && npm test)
```

If asked how you know the agent honors the clarification, point to the test that sends the ambiguous request, verifies that it returns no findings, then sends the invoice ID and checks that the answer cites the right documents. [Chat tests](../backend/tests/test_chat.py)

## 5. Likely follow-up questions

| Question | A short answer you can give |
| --- | --- |
| **Why an agent? Is it really one agent?** | There is one chat agent whose model can choose from three read-only tools. Upload extraction is a separate structured Gemini request. The agent assesses the question before starting up to two tool rounds and a final response. |
| **What exactly is RAG here?** | We embed sections and the search query using the same model, rank similar sections with FAISS, then put the corresponding text into Gemini’s context. Filenames and page or section labels are the source references. The validation tool handles business checks separately. |
| **Why SQLite and FAISS?** | SQLite gives me local, durable records and transactions without a separate database server. FAISS gives me local vector similarity search. SQLite persists the original vectors, and the in-memory FAISS index is rebuilt from them. |
| **Can the model make up a policy violation?** | The dashboard’s decision comes from Python. Chat receives the same structured findings and cites the source text. For the demo rule, the amount, the policy wording, and the invoice’s payment statement support the outcome. The chat narrative is still model output, so I review the evidence and structured finding. |
| **How do you keep library findings and citations together?** | Python creates the finding and its evidence links together. The library review renders those results directly. If a rule is missing, the result explains what is needed and has no evidence link. |
| **How do you handle ambiguity and memory?** | Python handles common missing details directly. For other requests, Gemini does a structured assessment before the agent can run tools. A clarification gets saved with the question so a short reply can continue the task. The UI can load up to 30 turns, and a new request uses matching-scope turns from up to four recent ones. |
| **What happens if Gemini fails?** | A readable document stays available for retry. Failed re-analysis preserves the last good result. Chat reports a provider error if the request fails. When validation succeeds but Gemini returns no text, chat can summarize the completed findings. |
| **How do you handle untrusted document text?** | The prompt treats documents and tool output as data, tool names and inputs are checked in Python, and the available tools are read-only. A shared production system would also need authenticated access and document-level authorization enforced by the backend. |
| **What would you change for production?** | I’d first add user and document isolation. I’d then move ingestion to durable background jobs, use shared storage and a shared search index for multiple workers, and monitor extraction, latency, and validation failures. |
| **What’s limited today?** | PDF support assumes selectable text. Retrieval is section-based and uses a small exact vector index. The checks cover specific invoice and contract cases and expect one applicable policy. The app has no UI for defining arbitrary rules or thresholds. The original-file link and evidence excerpts are available, and a full extracted-text preview is still an open requirement. |

If time is short, practice **how a document gets indexed**, **what happens when chat calls a tool**, and **why a finding is backed by evidence**, in that order.
