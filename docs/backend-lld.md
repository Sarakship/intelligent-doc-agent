# Backend low-level design

Read the three request paths first. Then jump to the function you want to explain. Each table gives the function’s job in one or two sentences.

[Architecture diagram](architecture.md) · [Interview prep](interview-prep.md) · [Backend test map](backend-test-map.md)

## Three paths to remember

| When the user… | Follow these functions |
| --- | --- |
| **Uploads a document** | `upload_documents` → `process_upload` → `extract_sections` → `classify_and_extract` → `save_summary` → `index_document`. |
| **Sends a chat message** | `send_chat_message` → `run_agent` → clarification if needed, or `generate_reply` and its tools → save and return the turn. |
| **Opens the dashboard** | `dashboard` → `document_findings` and `review_item` → return counts, findings, and evidence from saved documents. |

A **section** is a labeled piece of text, such as a PDF page or a Word paragraph. An **embedding** is a list of numbers that lets FAISS find text with a similar meaning. A **finding** is a check result, and a **citation** points to the text that supports it.

## Startup and storage

### [app/main.py](../backend/app/main.py)

| Function | What it does |
| --- | --- |
| [`lifespan`](../backend/app/main.py#L12) | When FastAPI starts, creates the uploads folder, sets up SQLite, and rebuilds the in-memory search index from stored vectors. |
| [`health`](../backend/app/main.py#L28) | `GET /api/health` confirms the backend responds and says whether a Gemini key is configured. |

The small [backend/main.py](../backend/main.py) file imports the same app so the older `uvicorn main:app` command still works.

### [app/storage/database.py](../backend/app/storage/database.py)

| Function | What it does |
| --- | --- |
| [`path`](../backend/app/storage/database.py#L18) | Returns the location of the SQLite database file. |
| [`connect`](../backend/app/storage/database.py#L22) | Opens SQLite, lets callers access columns by name, and enables rules that keep related rows consistent when records change. |
| [`load_sections`](../backend/app/storage/database.py#L29) | Loads one document’s labeled text sections in their original order. |
| [`analyzed_records`](../backend/app/storage/database.py#L35) | Turns rows with saved analysis into document records that chat and validation can use. |
| [`initialize`](../backend/app/storage/database.py#L42) | Creates missing tables and updates older database layouts so existing documents and chat history remain readable. |

## Upload, extraction, and document management

### [app/routers/documents.py](../backend/app/routers/documents.py)

| Function | What it does |
| --- | --- |
| [`save_summary`](../backend/app/routers/documents.py#L57) | Saves the document row, optional analysis, and text sections together in one SQLite transaction. |
| [`extract_intelligence`](../backend/app/routers/documents.py#L72) | Joins the labeled sections into the text that Gemini will analyze. |
| [`read_upload`](../backend/app/routers/documents.py#L77) | Checks the file type, size, and whether it’s empty, then returns the uploaded bytes. |
| [`analyze_upload`](../backend/app/routers/documents.py#L91) | Tries to analyze a readable upload. It marks analysis as ready or failed, or leaves it pending when no key is configured. |
| [`index_upload`](../backend/app/routers/documents.py#L103) | Sends the sections to semantic search for indexing and records the indexing status. |
| [`save_failed_upload`](../backend/app/routers/documents.py#L115) | Saves a failed upload with a reason the library and dashboard can display. |
| [`process_upload`](../backend/app/routers/documents.py#L122) | Handles one file from reading and parsing through saving the original, analyzing it, and indexing its text. |
| [`upload_documents`](../backend/app/routers/documents.py#L164) | `POST /api/documents` accepts up to five files and returns the result for each file. |
| [`list_documents`](../backend/app/routers/documents.py#L171) | `GET /api/documents` lists saved files with their status, category, and summary. |
| [`get_document`](../backend/app/routers/documents.py#L183) | `GET /api/documents/{id}` returns one document’s saved analysis, text sections, and field labels. |
| [`open_original`](../backend/app/routers/documents.py#L202) | `GET /api/documents/{id}/original` opens the saved PDF or serves the original Word file for download. |
| [`analyze_saved_document`](../backend/app/routers/documents.py#L221) | Analyzes text already in SQLite. A successful result replaces the previous analysis unless another request has changed it first. |
| [`retry_analysis`](../backend/app/routers/documents.py#L257) | `POST /api/documents/{id}/analysis` retries missing analysis. With `refresh=true`, it also reruns completed analysis. |
| [`update_category`](../backend/app/routers/documents.py#L262) | `PATCH /api/documents/{id}/category` extracts fields again using the category the user chose. |
| [`delete_document`](../backend/app/routers/documents.py#L267) | `DELETE /api/documents/{id}` removes the saved file and its linked database records, then refreshes the search index. |

### [app/services/parsing.py](../backend/app/services/parsing.py)

| Function | What it does |
| --- | --- |
| [`pdf_sections`](../backend/app/services/parsing.py#L25) | Reads selectable text from each PDF page and labels it by page number. It checks the page limit and whether the file is locked. |
| [`docx_sections`](../backend/app/services/parsing.py#L39) | Reads Word paragraphs and top-level table rows in order, with labels that identify where each piece came from. |
| [`extract_sections`](../backend/app/services/parsing.py#L61) | Chooses the parser, removes empty sections, and rejects documents with no selectable text or too much text. |

### [app/services/intelligence.py](../backend/app/services/intelligence.py)

| Function | What it does |
| --- | --- |
| [`classify_and_extract`](../backend/app/services/intelligence.py#L13) | Asks Gemini for a category, summary, business fields, and missing information. It checks the JSON and removes irrelevant attributes and contradictory missing-field notes. |

### [app/schemas/extraction.py](../backend/app/schemas/extraction.py)

| Function or method | What it does |
| --- | --- |
| [`ExtractionResult.from_saved`](../backend/app/schemas/extraction.py#L79) | Reads stored analysis JSON into a checked Python object. It returns nothing when there is no saved analysis. |
| [`Record.field`](../backend/app/schemas/extraction.py#L89) | Reads an extracted field as clean text. Missing values and booleans are treated as empty for these checks. |
| [`Record.invoice_total`](../backend/app/schemas/extraction.py#L94) | Returns the invoice total, with a fallback to the older `amount` field for documents analyzed before the field was renamed. |
| [`Record.references`](../backend/app/schemas/extraction.py#L98) | Collects the ways a document can be identified, including its ID, filename, filename without the extension, and requested business IDs. |
| [`Record.matches`](../backend/app/schemas/extraction.py#L101) | Checks whether a reference matches one of the document’s names or IDs, ignoring capital letters. |
| [`extraction_schema`](../backend/app/schemas/extraction.py#L111) | Builds the JSON instructions Gemini uses for structured extraction, including which fields are numbers, which may be blank, and which category is allowed. |
| [`Record.missing_review_fields`](../backend/app/schemas/extraction.py#L104) | Lists the document’s required review fields that have no extracted value. |

### [app/services/gemini.py](../backend/app/services/gemini.py) and [check_gemini.py](../backend/check_gemini.py)

| Function | What it does |
| --- | --- |
| [`gemini_api_key`](../backend/app/services/gemini.py#L16) | Reads the Gemini API key from the backend environment. |
| [`gemini_model`](../backend/app/services/gemini.py#L20) | Returns the configured Gemini model name or the app’s default. |
| [`gemini_generation_config`](../backend/app/services/gemini.py#L27) | Chooses request settings for the Gemini model in use. |
| [`gemini_failure`](../backend/app/services/gemini.py#L43) | Turns a Gemini rate limit, outage, or timeout into the corresponding API status and a short message. |
| [`gemini_client`](../backend/app/services/gemini.py#L49) | Creates a Gemini connection with the caller’s timeout and the app’s retry settings. |
| [`main`](../backend/check_gemini.py#L11) | Sends one small test request from the command line to check whether the key and model work together. |

## Semantic search and RAG

### [app/services/search.py](../backend/app/services/search.py)

| Function | What it does |
| --- | --- |
| [`model`](../backend/app/services/search.py#L22) | Loads the local MiniLM embedding model on first use and reuses it for later requests. |
| [`embeddings`](../backend/app/services/search.py#L31) | Converts text into normalized vectors that can be compared for similarity. |
| [`rebuild_index`](../backend/app/services/search.py#L36) | Loads stored vectors from SQLite into FAISS and remembers which document section each vector belongs to. |
| [`index_document`](../backend/app/services/search.py#L53) | Creates and saves vectors for one document’s sections, updates its search status, and rebuilds the index. |
| [`search`](../backend/app/services/search.py#L80) | Finds the closest vectors to a question, then fetches their original text, source labels, and scores from SQLite. It can restrict results to specified documents. |
| [`index_missing_documents`](../backend/app/services/search.py#L112) | Finds readable files with missing or unfinished vectors and indexes them before search. |

### [app/routers/search.py](../backend/app/routers/search.py)

| Function | What it does |
| --- | --- |
| [`search_documents`](../backend/app/routers/search.py#L23) | `GET /api/search` checks the query and result limit, fills in missing vectors, and returns the matching passages. |

## Chat, memory, and clarification

### [app/routers/chat.py](../backend/app/routers/chat.py)

| Function | What it does |
| --- | --- |
| [`active_chat`](../backend/app/routers/chat.py#L38) | Finds the saved conversation used by the current chat and its cutoff for hiding old messages. |
| [`turn_context`](../backend/app/routers/chat.py#L47) | Makes a compact copy of a previous question and answer for the agent, including whether the answer asked for clarification. |
| [`chat_history`](../backend/app/routers/chat.py#L56) | `GET /api/chat` loads up to 30 recent saved turns and returns the ones that are still visible. |
| [`clear_saved_history`](../backend/app/routers/chat.py#L75) | `DELETE /api/chat/history` moves the visibility cutoff. Older messages can still provide recent context. |
| [`restart_chat`](../backend/app/routers/chat.py#L89) | Starts a fresh conversation by excluding earlier messages from both the saved view and the agent’s context. |
| [`send_chat_message`](../backend/app/routers/chat.py#L105) | `POST /api/chat` checks the request and gives the agent up to four recent question-and-answer pairs for the same document selection. It saves the new exchange if the conversation is still current. |

### [app/services/agent.py](../backend/app/services/agent.py)

| Function or method | What it does |
| --- | --- |
| [`run_agent`](../backend/app/services/agent.py#L228) | Runs the chat flow for one question. It decides whether to clarify first, handle a known invoice check directly, or use Gemini and the document tools. |
| [`review_library`](../backend/app/services/agent.py#L185) | Builds a library-wide answer and adds the number of files covered. |
| [`clarification_answer`](../backend/app/services/agent.py#L181) | Creates a reply that asks for more information and carries no findings or sources. |
| [`generate_reply`](../backend/app/services/agent.py#L151) | Lets Gemini request document tools, sends the tool results back, and returns the final text. It limits the number of rounds. |
| [`summarize_findings`](../backend/app/services/agent.py#L142) | Turns the highest-priority completed finding into a short cited answer when Python answers directly or Gemini returns no final text. |
| [`DocumentTools.__init__`](../backend/app/services/agent.py#L64) | Sets up the documents, sources, findings, and tool history for one chat question. |
| [`DocumentTools.cite`](../backend/app/services/agent.py#L73) | Gives a source excerpt a citation number and reuses that number if the exact excerpt is cited again. |
| [`DocumentTools.cite_record`](../backend/app/services/agent.py#L83) | Builds a citation from a document record and a section. |
| [`DocumentTools.search_documents`](../backend/app/services/agent.py#L86) | The RAG tool. It retrieves up to four relevant passages and gives each a citation the answer can refer to. |
| [`DocumentTools.get_metadata`](../backend/app/services/agent.py#L97) | Looks up analyzed documents and returns saved fields and missing information for up to eight matches. |
| [`DocumentTools.read_sections`](../backend/app/services/agent.py#L105) | Loads the original text sections from SQLite so validation can check the evidence. |
| [`DocumentTools.validate_documents`](../backend/app/services/agent.py#L109) | Decides which Python checks apply to the named invoice or contract and collects their findings. |
| [`DocumentTools.execute`](../backend/app/services/agent.py#L127) | Checks that Gemini requested a known tool with a valid input before calling it. |
| [`DocumentTools.answer`](../backend/app/services/agent.py#L138) | Packages the reply text, sources, findings, and tool names for the chat screen. |

### [app/services/clarification.py](../backend/app/services/clarification.py) and [app/services/invoice_requests.py](../backend/app/services/invoice_requests.py)

| Function | What it does |
| --- | --- |
| [`clearly_incomplete_question`](../backend/app/services/clarification.py#L60) | Catches obvious fragments such as “Can you compare?” and returns a follow-up question immediately. |
| [`document_candidates`](../backend/app/services/clarification.py#L75) | Lists the analyzed documents that fit a label such as invoice, policy, or contract. |
| [`ambiguous_document_question`](../backend/app/services/clarification.py#L82) | Asks which document the user means when a reference such as “the policy” fits several choices. |
| [`assess_request`](../backend/app/services/clarification.py#L102) | Asks Gemini for a structured decision to proceed or clarify before any document tools run. An unreadable decision produces a follow-up question. |
| [`named_documents`](../backend/app/services/invoice_requests.py#L24) | Looks for actual document names or business IDs in the user’s text. |
| [`invoices_for_contract`](../backend/app/services/invoice_requests.py#L37) | When there is one clear contract, narrows the invoice candidates to ones that reference it. |
| [`resolve_invoice_request`](../backend/app/services/invoice_requests.py#L44) | Handles common invoice questions. It can ask which invoice to check, recognize an invoice ID in a reply, or keep a contract-only comparison focused. |

### [app/services/library_review.py](../backend/app/services/library_review.py)

| Function | What it does |
| --- | --- |
| [`library_mode_for`](../backend/app/services/library_review.py#L72) | Recognizes listing, summary, missing-field, and review requests. |
| [`requested_category`](../backend/app/services/library_review.py#L67) | Recognizes a request for one document type. |
| [`missing_library_findings`](../backend/app/services/library_review.py#L87) | Reports missing extracted fields under the file they belong to. |
| [`collect_library_entries`](../backend/app/services/library_review.py#L106) | Builds one entry per upload in scope using saved analysis and a short source preview when available. |
| [`collect_library_findings`](../backend/app/services/library_review.py#L134) | Runs the existing checks and keeps each finding’s evidence linked to the source sections where the check got it. |
| [`library_coverage`](../backend/app/services/library_review.py#L157) | Counts analyzed, preview-only, and unreadable files. |
| [`saved_library_overview`](../backend/app/services/library_review.py#L168) | Formats the saved summary or preview for each file. |
| [`synthesize_library`](../backend/app/services/library_review.py#L181) | Asks Gemini to synthesize a manageable library and uses the saved overview when the full prompt is too large or Gemini cannot answer. |

## Validation and dashboard review

### [app/services/validation.py](../backend/app/services/validation.py)

| Function | What it does |
| --- | --- |
| [`net_days`](../backend/app/services/validation.py#L32) | Turns payment terms such as “Net 30” into a number of days that can be compared. |
| [`amount`](../backend/app/services/validation.py#L37) | Reads an amount such as “1,200.00” as a decimal and rejects invalid, negative, or non-finite values. |
| [`supporting_section`](../backend/app/services/validation.py#L45) | Finds a phrase or exact amount in the original sections and returns a short excerpt around it. |
| [`cannot_validate`](../backend/app/services/validation.py#L74) | Builds an incomplete-check result with a reason explaining what is missing. |
| [`missing_contract_finding`](../backend/app/services/validation.py#L78) | Explains whether the invoice lacks a contract reference, the referenced contract is missing, or several contracts share that ID. |
| [`payment_terms_check`](../backend/app/services/validation.py#L95) | Verifies the invoice and contract references and compares their payment terms. It cites both sources when the comparison is supported. |
| [`shared_currency`](../backend/app/services/validation.py#L130) | Checks that both documents contain evidence for the same currency before the app compares amounts. |
| [`unapproved_payment_source`](../backend/app/services/validation.py#L139) | Finds an explicit “Paid without approval” statement. Conflicting payment statuses leave the result uncertain. |
| [`invoice_amount_check`](../backend/app/services/validation.py#L151) | Compares the invoice total with a contract cap or policy limit and uses supporting payment text to distinguish a confirmed violation from approval needed. |
| [`invoice_approval_check`](../backend/app/services/validation.py#L239) | Checks that one business policy is available and uses it to evaluate the invoice. Missing or multiple policies produce a review reason. |
| [`validate_invoice`](../backend/app/services/validation.py#L256) | Finds one invoice and runs the applicable contract, amount, and optional policy checks. |
| [`validate_contract_approval`](../backend/app/services/validation.py#L293) | Compares the contract value with the policy’s approval limit and reports whether extra approval is needed. |

### [app/routers/dashboard.py](../backend/app/routers/dashboard.py)

| Function | What it does |
| --- | --- |
| [`field_review_reasons`](../backend/app/routers/dashboard.py#L40) | Explains which required business fields are missing or should be verified against the original. |
| [`append_citation`](../backend/app/routers/dashboard.py#L61) | Adds a numbered source excerpt to the evidence for a dashboard finding. |
| [`document_findings`](../backend/app/routers/dashboard.py#L68) | Runs the shared checks for an invoice or contract and returns the checks that need attention with their source text. |
| [`review_item`](../backend/app/routers/dashboard.py#L87) | Decides whether a file belongs in the review list and gives the user a reason, such as a failed upload or missing fields. |
| [`dashboard`](../backend/app/routers/dashboard.py#L107) | `GET /api/dashboard` assembles document counts, findings, and the prioritized list of items to review. It can return findings for one document. |

## The data models to recognize

| Model | What it represents |
| --- | --- |
| `Section`, `ExtractionResult`, `Record` | A piece of source text, the saved AI analysis, and an analyzed document the code can look up and check. |
| `DocumentSummary`, `DocumentDetail`, `CategoryUpdate` | A library row, the full saved document details, and a request to change its category. |
| `ChatRequest`, `Answer`, `ChatTurn`, `ChatHistory` | An incoming message, the assistant’s reply with evidence, a saved question and reply, and the visible conversation. |
| `RequestAssessment`, `InvoiceRequest` | A decision about whether to proceed or clarify, and the result of identifying the invoice for a check. |
| `Finding`, `Citation`, `DashboardFinding`, `ReviewItem`, `Dashboard` | A validation result, its source excerpt, the result with document context, an item needing review, and the full dashboard response. |
| `SearchResult`, `DocumentError` | A matching passage with its score and a parsing error the app can explain to the user. |
