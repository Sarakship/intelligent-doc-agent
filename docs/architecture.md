# Document Intelligence architecture

```mermaid
flowchart LR
    UI["React + TypeScript<br/>Library · Dashboard · Chat"]
    MODEL["Gemini API<br/>Structured extraction and chat"]
    UI <-->|"/api via Vite in development"| API

    subgraph Backend["FastAPI backend"]
        API["Document, dashboard, chat, and search routers"]
        INGEST["Ingestion<br/>PDF and DOCX parsers, analysis"]
        AGENT["One chat agent<br/>Clarification, tools, citations"]
        LIBRARY["Library summary and review"]
        SEARCH["Semantic search<br/>MiniLM embeddings and FAISS"]
        RULES["Python validation<br/>Contract and policy checks"]
        STORE[("SQLite<br/>Sections, analysis, vectors, chat")]
        FILES[("Local files<br/>Original PDFs and DOCX")]

        API -->|Upload or re-analyze| INGEST
        API -->|Question| AGENT
        API -->|Dashboard| RULES
        INGEST -->|Persist text and analysis| STORE
        INGEST -->|Store original| FILES
        INGEST -->|Index extracted sections| SEARCH
        AGENT -->|Retrieve passages| SEARCH
        AGENT -->|Run checks| RULES
        AGENT -->|Library-wide question| LIBRARY
        LIBRARY -->|Review findings| RULES
        LIBRARY -->|Saved summaries and previews| STORE
        AGENT -->|Read metadata| STORE
        API -->|Read and save chat turns| STORE
        SEARCH <-->|"Persist vectors, load source text"| STORE
        RULES -->|Use extracted fields and source sections| STORE
    end

    INGEST <-->|"Extracted text and structured JSON"| MODEL
    AGENT <-->|"Question, tool calls and results"| MODEL
    LIBRARY <-->|"Overview from saved document data"| MODEL
```

## Main request paths

| Path | What happens |
| --- | --- |
| **Upload** | FastAPI stores the original, parses it into labeled sections, and sends text to Gemini for category, summary, and business fields. Pydantic validates the JSON. A local Sentence Transformer embeds the sections for FAISS. SQLite stores the vectors so the in-memory index can be rebuilt. |
| **Chat** | FastAPI loads recent conversation context and runs the agent. For a retrieval question, the agent can search for passages, hand them back to Gemini as tool results, and return an answer with sources. For policy and contract questions, Python determines the findings and the app returns them with supporting excerpts. |
| **Library-wide chat** | A summary uses saved extraction and short previews. A library review returns the Python check results, with source links assigned by those checks. Findings about missing information have no citation. |
| **Dashboard** | FastAPI reads saved analysis from SQLite and runs the same Python checks as chat. React renders counts, review reasons, and a link from each flagged document to its evidence. Opening the dashboard makes no Gemini calls. |
