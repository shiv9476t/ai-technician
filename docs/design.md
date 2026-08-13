---

## Components

### Document Ingestion
- Accepted formats: PDF, Word (.docx)
- Text extracted before any LLM processing — keeps the pipeline model-agnostic 
  (local models are typically text-only), controls cost/context size, and 
  gives a reusable clean-text layer for debugging and review
- Raw file stored on disk; path referenced in relational DB

### Segmentation
- LLM-based detection of session/lab boundaries within a document
- Chosen over regex/heading-matching for flexibility across inconsistent 
  manual formatting
- Shared content (intro, health & safety, appendices) extracted as its own 
  pool, not forced into a specific session

### FAQ Generation
- LLM generates draft Q&A pairs from segmented text
- All output is draft-only until a technician reviews it — nothing is 
  embedded or live pre-review

### Technician Review & Editing
- Two interfaces over the same underlying data:
  - Chat — conversational refinement, regenerate, add questions
  - Table/list view — direct CRUD (add/edit/delete/bulk actions)
- Both read/write the relational DB directly, kept in sync by design

### Relational Database (source of truth)
- SQLite (pilot scale)
- Stores: documents, sessions, Q&A pairs (question, answer, status, edit 
  history), sign-off status
- Q&A pairs are lab-agnostic — not hard-scoped to a single session. Tagged 
  with originating session for technician organisation/traceability only, 
  not as a retrieval filter

### Embedding & Vector Store
- Embeddings generated per Q&A pair only after technician approval
- Model: sentence-transformers (local, no API dependency)
- ChromaDB is a derived/rebuildable index, not source of truth — can be 
  regenerated entirely from the relational DB if lost
- Metadata per vector: originating session, module, approval status

### Retrieval (RAG query flow)
- Student question → embed → similarity search across the Q&A pool
- Retrieved Q&A pairs + question → LLM generates final response
- Low-confidence/out-of-scope queries flagged for technician review rather 
  than answered

### Sign-off / Test Mode
- Technician tests a session using the same retrieval + generation pipeline 
  the live student interface uses
- Additional diagnostics visible to technician only: retrieved chunks, 
  similarity scores
- Session goes live only after technician approval

### LLM
- Default: local, via Ollama, hosted on university infrastructure — no 
  query or lab data leaves university systems
- Cloud LLM comparison (e.g. OpenAI) as a secondary evaluation, not the 
  default path

---

## Key Decisions

| Decision | Reasoning |
|---|---|
| Web app (not native desktop) for technician tool | Multi-technician access, no install/update overhead |
| ChromaDB for vector storage | Lightweight, fits pilot scale |
| Relational DB alongside Chroma | Chroma isn't suited as source of truth for structured, editable data |
| LLM-based segmentation | More flexible than regex given inconsistent manual formatting |
| Q&A pairs are lab-agnostic | Same Q&A content can be relevant across multiple sessions |
| Text extracted before LLM processing | Model-agnostic, cost control, reusable text layer |
| Local LLM (Ollama) as default | Governance — no data leaves university infrastructure |