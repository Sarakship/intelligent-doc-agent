# Document Intelligence

Upload PDFs and Word documents to extract key fields, search their contents, and ask questions with citations. The app compares invoices with contracts and approval policies and shows findings in a review dashboard.

## Run locally

Use Python 3.12 and Node.js 24.15+ (24.x) or Node.js 26+.

### Backend

From the project root, run:

```bash
cd backend
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
# Set GEMINI_API_KEY in .env to enable AI analysis and chat.
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

### Frontend

From the project root in a second terminal, run:

```bash
cd frontend
npm ci
npm run dev
```

Open [http://localhost:5173](http://localhost:5173).
