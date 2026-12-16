# Learn the backend in one day

This guide follows the current FastAPI backend. Read it in order, then use the function tables when you want to know what an individual method does.

[Function-by-function guide](backend-lld.md) · [Architecture diagram](architecture.md) · [Backend test map](backend-test-map.md) · [Interview questions](interview-prep.md)

## The 60-second explanation

> When someone uploads a PDF or Word file, FastAPI extracts labeled pieces of text, such as pages or table rows, and keeps the original file on disk. Gemini classifies the document and returns a summary and business fields in JSON. SQLite stores that analysis, the extracted text, the search vectors, and the chat history. MiniLM turns text into vectors so FAISS can find relevant passages by meaning. One chat agent uses those passages, saved fields, and Python validation checks. Python checks invoices against contracts and policies and attaches the source excerpts that support its findings. The dashboard uses those same checks. A library overview summarizes the saved document data, while a library review displays the Python findings directly.

## Your study plan

| Time | Trace this first | Say it back before moving on |
| --- | --- | --- |
| 45 min | Startup and storage | Where would I look for an original PDF, its extracted text, and its summary? |
| 60 min | Upload, extraction, and retry | What happens if parsing works but Gemini fails? |
| 45 min | Search and RAG | What does FAISS return, and how does that become a citation? |
| 75 min | Chat routing and memory | Which code runs first when a question is ambiguous? What does Restart chat do? |
| 60 min | Validation, dashboard, and library review | What evidence changes approval needed into a confirmed violation? |
| 45 min | Tests and demo rehearsal | Which test proves that a missing field receives no citation? |

## 1. Startup and storage

Start with `main.py`. It creates the FastAPI app and registers the document, search, dashboard, and chat routers under `/api`. A **router** defines the URLs for a feature and calls the Python functions that do the work. At startup, `lifespan` creates the upload folder, initializes SQLite, and rebuilds FAISS from vectors already saved in SQLite. The health endpoint reports whether a Gemini key is configured. The separate `check_gemini.py` script makes a small live request. [App startup](../backend/app/main.py#L12) · [Database initialization](../backend/app/storage/database.py#L42) · [Gemini check](../backend/check_gemini.py#L12)

| Where it lives | What it holds |
| --- | --- |
| Local upload folder | Original PDF and DOCX bytes. The file on disk uses the generated document ID. SQLite keeps the original filename for display. |
| SQLite `documents` | The document ID, filename, processing statuses, and Gemini’s analysis JSON. |
| SQLite `sections` | Each page, paragraph, or table row with its text, label, and position. |
| SQLite `section_embeddings` | The number vectors for searchable sections. They are stored as binary data. |
| In-memory FAISS index | A searchable copy of the vectors. Python maps each FAISS result back to a document ID and section position. |
| SQLite `chat_sessions` and `chat_turns` | Saved questions and answers, the document scope of each turn, and the rules for which old turns remain visible or available as context. |

`database.py` loads `backend/.env`, enables foreign-key rules on SQLite connections, and upgrades older tables during startup. `analyzed_records` turns saved analysis JSON into `Record` objects. A record bundles the document ID, filename, and analysis so the agent and review code can use the same representation. [Database helpers](../backend/app/storage/database.py#L18) · [Record model](../backend/app/schemas/extraction.py#L78)

**Keep the IDs straight.** The app generates a unique ID for an uploaded file. A business ID such as `DEMO-I102` or `DEMO-C100` comes from the document text. The generated ID identifies the stored file. The business ID links documents and lets people refer to them by name in chat.

## 2. Follow one upload from file to extracted fields

1. `upload_documents` accepts up to five files in one request. `process_upload` handles each file, and `read_upload` checks the extension, the 10 MB file limit, and empty uploads.
2. `extract_sections` chooses the parser. PyMuPDF reads the selectable text on each PDF page. `python-docx` reads Word body paragraphs and table rows in order. Labels such as **Page 1** carry through to evidence. An unreadable file produces a failed-upload record the UI can show.
3. The router saves the original file and sends the labeled text to `classify_and_extract`. Gemini returns the category, summary, rationale, entities, extracted attributes, and missing-field notes. The Gemini request supplies a JSON schema. Pydantic parses the response, and Python discards fields from other categories and removes missing notes for values that were extracted.
4. SQLite saves the document record and its sections together. The search service then indexes the sections. Upload status, AI status, and search status track three separate outcomes.

[Upload flow](../backend/app/routers/documents.py#L121) · [PDF and DOCX parsing](../backend/app/services/parsing.py#L25) · [Gemini extraction](../backend/app/services/intelligence.py#L14) · [Extraction schema](../backend/app/schemas/extraction.py#L99)

**Example to explain.** An invoice can have an invoice ID, contract reference, issue date, total, currency, and payment terms. `invoice_date` means the date the invoice was issued. The prompt asks for an empty value when the issue date is unclear. `CATEGORY_FIELDS` controls the fields for each document type. `FIELD_PURPOSES` supplies the explanations shown under Missing information. [Category fields](../backend/app/schemas/extraction.py#L11) · [Document detail response](../backend/app/routers/documents.py#L182)

**Explain the failure path.** The original and extracted text remain available if Gemini fails on a readable upload. Re-run analysis reuses the saved sections. The existing analysis stays available until the refresh succeeds, and the update checks that the analysis has not changed while Gemini was working. Editing the category uses the same path with a category-specific schema. Deletion removes the original and linked database records, then rebuilds FAISS. [Re-analysis](../backend/app/routers/documents.py#L220) · [Deletion](../backend/app/routers/documents.py#L264)

## 3. Explain RAG using one source

**RAG means retrieval-augmented generation.** The chat agent retrieves passages first and sends those passages to Gemini as context for its answer. For example, a question about payment terms can retrieve the page that says **Net 30**, then cite that page in the reply.

1. **Indexing.** MiniLM converts the text of each extracted section into an embedding, which is a list of numbers that represents the text. The app saves those vectors in SQLite and builds an exact FAISS index in memory. Search can backfill vectors for older readable uploads.
2. **Retrieval.** The same MiniLM model embeds the user’s query. FAISS scores it against the saved vectors. Because the vectors are normalized, their inner product corresponds to cosine similarity. The chat search tool asks for up to four passages.
3. **Answer and evidence.** Python uses the FAISS result positions to retrieve the original text and source labels from SQLite. `DocumentTools.cite` assigns citation numbers to those excerpts. Gemini receives the passages and their numbers in the tool result.

**One sentence to remember.** FAISS finds similar sections. SQLite stores the actual words. Gemini uses the retrieved words to write a reply. [Semantic search service](../backend/app/services/search.py#L22) · [Search endpoint](../backend/app/routers/search.py#L23) · [Chat search and citations](../backend/app/services/agent.py#L69)

## 4. Trace one chat request

Start at `POST /api/chat`. The router checks that the Gemini key is configured, validates any selected document IDs, and loads up to four recent exchanges. It keeps exchanges from the same document scope and after the latest chat restart. With an empty selection, the browser’s chat questions use the full library. The router runs the agent, then saves the question and complete answer together. Before saving, it checks whether another message or restart changed the conversation. [Chat request](../backend/app/routers/chat.py#L105)

| Question type | What the agent does |
| --- | --- |
| **“Can you compare?”** | Python recognizes an incomplete request and asks what to compare. |
| **“Does the contract comply with its invoice?”** | The invoice resolver looks for linked invoices. If several fit, it asks which one. A reply such as **DEMO-I102** supplies the ID for the original comparison. |
| **“What does this document say about payment?”** | The agent checks that the requested document is clear. Gemini can ask to search for source text, look up saved metadata, or run a validation check. |
| **“Summarize all uploaded documents.”** | The library route gathers saved summaries, fields, previews, and coverage counts. Gemini can write an overview. The app can display the saved entries directly if the input is large or Gemini cannot synthesize it. |
| **“What issues stand out across the library?”** | Python runs the invoice and contract checks across the documents in scope. The response displays those findings with the exact citation numbers assigned by the checks. |

For questions that need a model decision, `assess_request` asks Gemini for structured routing JSON first. An unclear decision produces a follow-up. For ordinary tool-based chat, `generate_reply` allows up to two rounds of tool calls and one final response. The three tools are `search_documents`, `get_metadata`, and `validate_documents`. Python validates the tool name and input before running it. **There is one chat agent.** Upload extraction, request assessment, and library summaries are separate jobs within the same application. [Agent routing and tools](../backend/app/services/agent.py#L145) · [Clarification](../backend/app/services/clarification.py#L59) · [Invoice replies](../backend/app/services/invoice_requests.py#L44)

**Explain memory precisely.** The browser’s **Clear chat** button hides the current messages. The backend’s history-hide endpoint also supports hiding saved turns from view while keeping context. **Restart chat** sets both the visibility and conversation cutoffs so older turns are excluded from the next answer. These cutoffs are saved in SQLite, so restarting FastAPI still preserves that separation. The normal history endpoint returns up to 30 recent visible turns. [Chat history and restart](../backend/app/routers/chat.py#L55) · [Chat button behavior](../frontend/src/features/chat/Chat.tsx)

## 5. Explain findings, citations, and the dashboard

Validation starts from the saved fields so it knows which documents and amounts to inspect. It then checks the original text for evidence. `net_days` turns a value like **Net 30** into a number of days, `amount` reads a decimal amount, and `supporting_section` locates a phrase or amount in an original section. Python checks the currency before comparing money amounts. [Evidence helpers](../backend/app/services/validation.py#L31)

| Check | What Python looks for | What to say in the interview |
| --- | --- | --- |
| Contract match | The invoice’s contract reference matches exactly one analyzed contract ID. | Without a unique matching contract, the app explains what information is missing. |
| Payment terms | Both documents support the relationship and their stated Net-day terms. | Net 45 on the invoice and Net 30 on the contract produce a mismatch with evidence from both files. |
| Invoice amount | The invoice total and the contract’s per-invoice cap appear in source text and share a currency. | An invoice above the cap produces a mismatch. |
| Invoice approval | One analyzed business policy provides a limit and the invoice amount exceeds it. The confirmed violation branch additionally requires a supported before-payment rule and an explicit paid-without-approval statement. | The amount alone means approval needs verification. Conflicting payment statements leave it uncertain. |
| Contract approval | The contract total and the matching policy’s contract approval limit appear in the source text and share a currency. | Going over this threshold means the reviewer should check the approval record. |

[Invoice and contract checks](../backend/app/services/validation.py#L150)

### Why library review citations stay with the right finding

The validator returns a `Finding` containing the check name, outcome, message, and citation numbers. Each cited excerpt has a document ID, filename, section label, and text. For an explicit library review, `collect_library_findings` runs the same Python checks for invoices and contracts. The agent returns the findings as structured items and includes the sources those items actually reference. For a missing approval limit, the finding describes what is missing and has no citation numbers. The chat UI renders links from those numbers. [Library review collector](../backend/app/services/library_review.py#L86) · [Library reply](../backend/app/services/agent.py#L180) · [Finding rendering](../frontend/src/features/chat/ChatAnswer.tsx)

### Where the dashboard gets its results

`GET /api/dashboard` reads saved uploads and analysis from SQLite. It computes category and processing counts, reruns the shared validation checks, and assembles reasons to review a file. If the UI asks for one document’s findings, the outcome list is filtered to that document, but the backend can still look up the related contract or policy from the full library. The dashboard uses Python and SQLite for this request. [Dashboard router](../backend/app/routers/dashboard.py#L115)

## 6. Rehearse the demo and explain the tests

Use three distinct requests from the demo library. For each one, say **which code path runs**, **where its data comes from**, and **what the user can verify**.

1. **“Summarize all uploaded documents.”** Show the coverage count and explain how the overview uses saved analysis and previews.
2. **“What approval issues and discrepancies stand out across the library?”** Open the payment mismatch evidence for DEMO-I102. Show that a missing contract or approval rule is reported as an information gap with no evidence link.
3. **“Does the contract comply with its invoice?”** Reply **“DEMO-I102”** when the assistant asks which invoice you mean. Explain how the saved previous turn helps the invoice resolver continue that comparison.

| Evidence from the tests | What it proves |
| --- | --- |
| Upload and retry tests | A model failure leaves the readable original available. Failed re-analysis preserves the previous result. |
| Search and routing tests | Search results carry the original source label. An unclear question stops before document tools are used. |
| Chat history tests | Hiding messages preserves context. Restart chat gives the next question fresh context even after the app is reopened. |
| Validation and library tests | The app distinguishes an approval requirement from a proven violation. A missing approval rule cannot borrow another finding’s sources. |

From the project root, run the backend suite with `(cd backend && .venv/bin/python -m unittest discover -v)`. The API tests use temporary SQLite databases and stub Gemini. This tests how the app reacts to model output and errors without calling the live service. [Backend test map](backend-test-map.md)

### Three trade-offs you can explain

- **Parsing.** The PDF path expects selectable text, and the DOCX path reads body paragraphs and table rows. Scanned PDFs would need OCR.
- **Rules.** The app covers specific invoice, contract, and approval checks. It reports missing information or ambiguous policies so a reviewer can resolve them.
- **Deployment.** The demo runs as a local single-user app with local files, SQLite, an in-memory index, and synchronous upload processing. A shared deployment would need authentication, document isolation, and infrastructure that coordinates storage, indexing, and background jobs across workers.
