# AI Technician

An AI-assisted tool for lab technicians to generate, review, and test a student-facing FAQ knowledge base for chemistry lab sessions.

## Prerequisites

- Python 3.13
- Node.js (any recent LTS)
- A running [Ollama](https://ollama.com) instance for local LLM inference
- An Anthropic API key (used for FAQ generation and self-improvement)

## Setup

**Backend**
```bash
cd backend
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

**Frontend**
```bash
cd frontend
npm install
```

**Environment variables** — create `backend/.env`:
```
ANTHROPIC_API_KEY=your-key-here
OLLAMA_URL=http://your-ollama-host:11434
OLLAMA_MODEL=llama3              # default: llama3
OLLAMA_API_KEY=                  # leave blank for local Ollama with no auth
```

## Running locally (two terminals)

```bash
# Terminal 1 — backend (http://localhost:5000)
cd backend && source venv/bin/activate && python app.py

# Terminal 2 — frontend (http://localhost:5173)
cd frontend && npm run dev
```

The SQLite database (`backend/instance/app.db`) and ChromaDB index (`backend/chroma_db/`) are created automatically on first run.

## Database schema changes

Schema migrations are manual scripts in `backend/scripts/`. If you're upgrading an existing database rather than starting fresh, run any scripts added since your last pull:

```bash
cd backend && python scripts/<migration_name>.py
```

Current migrations: `migrate_manual_summary.py`, `migrate_roles.py`, `migrate_self_improvement.py`.

## Known limitations

This project has known limitations around edge cases in FAQ deduplication, self-improvement accuracy, and scale. See the developer handover documentation (shared separately) for the full list.
