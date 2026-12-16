# Document Intelligence

AI-powered document intelligence agent.

Upload text-based PDFs and Word documents and browse the document table by category. Use the search above the table to find a document by name or keyword. Select a filename to open its analysis, missing information, and findings, or select **Ask your documents** to open chat.

## Run locally

Use Python 3.12 and Node.js 24.15+ (24.x) or Node.js 26+ to run the frontend and its tests.

From the project root, set up and start the API:

```bash
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
cd backend
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

In a second terminal, from the project root:

```bash
cd frontend
npm ci
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). The Vite server proxies `/api` requests to FastAPI. API documentation is at [http://127.0.0.1:8001/docs](http://127.0.0.1:8001/docs).

To verify the backend independently, open `http://127.0.0.1:8001/api/health` or run:

```bash
curl http://127.0.0.1:8001/api/health
```

You should see `{"status":"ok","gemini_configured":true}`. This reports only whether a key is loaded, never the key itself.

## Project layout

See the [architecture diagram](docs/architecture.md) and the [interview walkthrough](docs/interview-prep.md).

- `frontend/src/App.tsx` coordinates the document library, dashboard, and chat dialog. Feature components live in `frontend/src/features/`. Shared tabs and the HTTP helper live in `components/` and `lib/`.
- `backend/app/main.py` creates the FastAPI app. `routers/` groups the API endpoints, `schemas/` defines shared extraction fields and records, `services/` contains parsing, extraction, search, validation, and the chat agent, and `storage/` owns SQLite setup.
- `frontend/tests/` and `backend/tests/` contain the component and backend tests.

## Upload and storage

- Select or drop up to five PDF or DOCX files, then select **Upload files**. Each file can be up to 10 MB. The backend processes the batch in the request and reports success or failure per file.
- For PDFs, text extraction supports up to 100 pages. Scanned and password-protected PDFs return a readable error. DOCX extraction covers body paragraphs and top-level table rows.
- SQLite stores filenames, processing results, and extracted sections. Original files are saved under generated names in `backend/data/uploads/`. Deleting a document removes both its stored file and its associated sections. Set `DOCUMENT_DATA_DIR` before starting the API to use an alternate local data directory.
- Copy `backend/.env.example` to `backend/.env` and set `GEMINI_API_KEY` for analysis. File storage, parsing, and embeddings run locally. AI analysis sends extracted text to Gemini.

## Classification and extraction

When `GEMINI_API_KEY` is present, a readable upload makes one Gemini request for its category, summary, entities, rationale, business fields, and missing or ambiguous information. The response is validated and stored as JSON in SQLite. Opening a document or the dashboard uses saved analysis. The same stored fields are available from `GET /api/documents/{id}`. Search and chat use the stored source sections as evidence.

In the document metadata, **Open original PDF in new tab** opens the uploaded PDF. **Download original Word document** retrieves the uploaded DOCX for opening in Word.

When the key is empty, the document is saved under **Unclassified**. After configuring the key and restarting FastAPI, open the document and select **Analyze document** or **Retry analysis**. For an analyzed document, **Re-run analysis** sends the saved text to Gemini again and refreshes its classification, summary, and fields. To set a specific category, choose **Edit category** and **Save and re-extract**. The previous analysis stays available until a new result succeeds.

To test the key directly without uploading a document, run this from the project root:

```bash
cd backend
.venv/bin/python check_gemini.py
```

The check uses one small request, has a 20-second timeout, and prints only the response or a masked-safe error. Billing is not part of the local setup. A free Gemini API key can be used within its quota. Billing increases limits and enables paid usage.

## Semantic search

Ready documents are indexed with `sentence-transformers/all-MiniLM-L6-v2` and FAISS using normalized cosine-similarity vectors. SQLite stores each section, its source label, and its embedding. The chat agent uses this index, and `GET /api/search?q=...` exposes the highest-scoring sections. The first indexed upload downloads the embedding model once, and later starts reuse the saved embeddings.

Upload and search backfill use the same indexing function. SQLite saves a document's embeddings and marks its search status `ready` in one transaction. FAISS refreshes after that transaction commits.

## Chat and document validation

Open **Ask your documents** with the backend running on port 8001 and `GEMINI_API_KEY` configured. Chat uses all ready documents. Name a document or invoice ID in your question when you want to refer to it directly. **Clear chat** hides messages from the current view while keeping the context. **Restart chat** starts a fresh conversation with fresh context.

One Gemini agent chooses from three Python functions:

- `search_documents` retrieves up to four passages from FAISS with source references.
- `get_metadata` looks up analyzed documents and their extracted fields.
- `validate_documents` checks one invoice or contract. For invoices, it uses the exact contract reference and compares explicit Net-day terms and a per-invoice cap. It checks the invoice amount or contract value against the matching rule in a single approval policy in scope. Python decides the outcome and the UI displays the result with links to supporting sections.

Python handles common incomplete prompts and ambiguous document references directly. For other questions, Gemini first checks whether the request is complete. If it needs more detail, chat asks a follow-up before running document tools. The reply is saved so the next turn can continue the original task.

Try **“Summarize all uploaded documents”** for a library overview or **“What issues stand out across all uploaded documents?”** for a review. The overview uses saved summaries and source previews. The review displays Python check results with citations attached by those checks, and lists missing details without an evidence link. The coverage count shows how many uploads were analyzed, have only readable text, or are unreadable.

### Three-case demo

Unzip the [simple demo pack](output/Simple-Document-Intelligence-Demo.zip) and upload its five PDFs together. Use a separate demo library so the approval checks have one company policy. Start the API with `DOCUMENT_DATA_DIR=./data/demo` in place of the default data directory for that session.

| Case | What the app shows | Question to ask |
| --- | --- | --- |
| Invoice DEMO-I101 | **Policy violation.** The policy requires approval before paying invoices over USD 1,000. This USD 1,200 invoice says it was paid without approval. | Why does DEMO-I101 violate the approval policy? |
| Invoice DEMO-I102 | **Mismatch found.** The invoice says Net 45 and the contract says Net 30. | What payment terms disagree on DEMO-I102? |
| Invoice DEMO-I103 | **Check document details.** The invoice has no contract ID. The next step is to check the original or ask the sender for the reference. | What information is missing from DEMO-I103? |

Open **View findings** to show the source text for the violation and mismatch. Ask a follow-up in the same chat, then reload the page to show the saved conversation.

For an interview, explain that the backend bounds Gemini calls, validates tool arguments, and saves whole turns in a SQLite transaction. This is a single-user local demo. A shared deployment would require authentication, per-user document and chat isolation, and durable processing and monitoring.

## Dashboard and manual review

Select **Dashboard** to see document counts and processing status above the **Documents to review** table. Each row shows the review status and the number of flagged checks. Click the document name to see **Review required**, **Analysis**, and **Missing information**. Failed uploads show their error in **Review required**. Select **View findings** to open the document’s **Findings & evidence** on the dashboard and expand its source excerpts. Category counts link to the filtered document library.

The dashboard and chat use the same validation rules. Each finding explains what the app found and what the reviewer should check. **Information needed** identifies a missing or unclear detail and explains why it matters. Use **View evidence** to see the source passages for supported findings. The dashboard reads saved SQLite data and applies the Python rules.

The [synthetic test pack](output/Document-Intelligence-Test-Pack.zip) includes a failed upload, one invoice that fails contract checks, one that passes, and one with missing fields. The policy also includes a contract approval threshold. Upload the files in batches of up to five and open **Dashboard** after analysis.

## Tests

From the backend directory, run `.venv/bin/python -m unittest discover -v`. The API tests use temporary SQLite databases and stub external calls.

```bash
cd frontend
npm test
npm run lint
npm run build
```
