# services/embedding.py
#
# This is the sole interface to ChromaDB — every read and write to the vector store
# goes through this file. No other part of the codebase talks to ChromaDB directly.
#
# Two kinds of collections are managed here:
#   faq_set_{id}  — one per FAQ Set, holding that set's approved Q&A pairs (questions
#                   as embedded documents, answers and section_id as metadata). Used for
#                   similarity search during student queries.
#   global_phrases — a single shared collection holding rude/conversational canned
#                    responses (e.g. greetings, insults) that apply across all FAQ Sets,
#                    checked before the per-set collection on every query.

import chromadb

chroma_client = chromadb.PersistentClient(path="chroma_db")

def get_collection(faq_set_id):
    """Returns the ChromaDB collection for a given FAQ Set, creating it if it doesn't
    exist. Used internally by all per-set read/write functions."""
    return chroma_client.get_or_create_collection(name=f"faq_set_{faq_set_id}")

def embed_qa_pairs(faq_set_id, qa_pairs):
    """Full destructive rebuild of a FAQ Set's ChromaDB collection: deletes the existing
    collection (if any), recreates it, and populates it from qa_pairs.

    Called from two places: the Review→Test stage transition ("Apply & Test" button),
    and the "Publish Changes" button in the live management interface. In both cases
    qa_pairs must be the complete set of currently-approved pairs for the FAQ Set —
    including self-improvement-generated variants alongside technician-authored
    canonicals. Filtering by source before passing in would silently remove variants
    from the index, making them unretrievable for student queries.
    """
    print(f"[chromadb] full rebuild faq_set_id={faq_set_id} count={len(qa_pairs)}")
    try:
        chroma_client.delete_collection(name=f"faq_set_{faq_set_id}")
    except Exception:
        pass  # collection didn't exist yet — fine
    collection = chroma_client.create_collection(name=f"faq_set_{faq_set_id}")

    ids = [str(qa["id"]) for qa in qa_pairs]
    documents = [qa["question"] for qa in qa_pairs]
    metadatas = [
        {"answer": qa["answer"], "section_id": qa["section_id"]}
        for qa in qa_pairs
    ]

    collection.add(ids=ids, documents=documents, metadatas=metadatas)
    
def delete_single_qa(faq_set_id, qa_id):
    """Removes a single Q&A pair from the ChromaDB collection by ID. Called on
    disapproval, deletion, or question-text edits (where stale variants must be
    removed before re-embedding the updated canonical).

    Known limitation: the bare except treats a genuinely expected case (ID was never
    embedded, or collection doesn't exist yet) identically to a real infrastructure
    failure such as ChromaDB being unreachable. Both are silently swallowed. This
    means a genuine failure during delete leaves ChromaDB and SQLite inconsistent
    (the SQL row is soft-deleted/unapproved but the ChromaDB entry stays live and
    queryable) with no log entry and no way to detect it after the fact.
    """
    print(f"[chromadb] delete faq_set_id={faq_set_id} qa_id={qa_id}")
    try:
        collection = get_collection(faq_set_id)
        collection.delete(ids=[str(qa_id)])
    except Exception:
        pass  # collection doesn't exist or ID was never embedded — fine

def upsert_single_qa(faq_set_id, qa_pair):
    """Inserts or updates a single Q&A pair in the ChromaDB collection. Used for
    incremental updates — approval of a new pair, re-approval after editing, or
    self-improvement adding a generated variant — where a full rebuild would be
    unnecessary."""
    print(f"[chromadb] upsert faq_set_id={faq_set_id} qa_id={qa_pair['id']}")
    collection = get_collection(faq_set_id)
    collection.upsert(
        ids=[str(qa_pair["id"])],
        documents=[qa_pair["question"]],
        metadatas=[{"answer": qa_pair["answer"], "section_id": qa_pair["section_id"]}]
    )

def get_global_collection():
    """Returns the shared global_phrases ChromaDB collection, creating it if it
    doesn't exist. Used internally by embed_global_phrase and query_global_phrases."""
    return chroma_client.get_or_create_collection(name="global_phrases")

def embed_global_phrase(phrase_id, phrase, category, response):
    """Inserts or updates a GlobalPhrase entry in the global_phrases collection.
    Called whenever a GlobalPhrase is created or edited in the admin interface."""
    collection = get_global_collection()
    collection.upsert(
        ids=[str(phrase_id)],
        documents=[phrase],
        metadatas=[{"response": response, "category": category}]
    )

def query_global_phrases(question, n_results=1):
    """Searches the global_phrases collection for canned responses matching the
    question. Returns matches with distance scores; the caller applies separate
    thresholds for "rude" vs "conversational" categories."""
    collection = get_global_collection()
    results = collection.query(query_texts=[question], n_results=n_results)

    matches = []
    for i in range(len(results["ids"][0])):
        matches.append({
            "id": results["ids"][0][i],
            "phrase": results["documents"][0][i],
            "response": results["metadatas"][0][i]["response"],
            "category": results["metadatas"][0][i]["category"],
            "distance": results["distances"][0][i]
        })
    return matches

def query_similar(faq_set_id, question, n_results=3):
    """Searches a FAQ Set's collection for the n closest Q&A pairs to the given
    question. Returns matches with distance scores.

    n_results=3 is not arbitrary: Tier 1 acts only on matches[0] to decide whether
    to answer directly, but Tiers 2 and 3 concatenate all 3 results as grounding
    context in their LLM prompts — so reducing this to 1 would silently strip that
    context without any visible error. Do not change this value without first
    checking how tiered_query.py uses the return value at each tier."""
    collection = get_collection(faq_set_id)
    results = collection.query(query_texts=[question], n_results=n_results)

    matches = []
    for i in range(len(results["ids"][0])):
        matches.append({
            "id": results["ids"][0][i],
            "question": results["documents"][0][i],
            "answer": results["metadatas"][0][i]["answer"],
            "section_id": results["metadatas"][0][i]["section_id"],
            "distance": results["distances"][0][i]
        })

    return matches