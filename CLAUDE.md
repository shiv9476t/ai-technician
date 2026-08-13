# AI Technician — Project Context

RAG pipeline for chemistry lab FAQ chatbot. Full design doc: docs/design.md

## Stack
- Backend: Flask (Python)
- Vector DB: ChromaDB
- Relational DB: SQLite (pilot), source of truth for Q&A pairs
- LLM: local via Ollama (default), cloud comparison optional later
- Embeddings: sentence-transformers

## Key architectural decisions
- Q&A pairs are lab-agnostic (not hard session-scoped) — see docs/design.md decision #5
- ChromaDB is a rebuildable index, NOT source of truth — relational DB is
- Text extracted from PDFs/Word docs before any LLM processing (model-agnostic)

## Commands
- Run app: (fill in once you have it)
- Run tests: (fill in once you have it)