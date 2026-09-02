# services/embedding.py
import chromadb

chroma_client = chromadb.PersistentClient(path="chroma_db")

def get_collection(faq_set_id):
    return chroma_client.get_or_create_collection(name=f"faq_set_{faq_set_id}")

def embed_qa_pairs(faq_set_id, qa_pairs):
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
    print(f"[chromadb] delete faq_set_id={faq_set_id} qa_id={qa_id}")
    try:
        collection = get_collection(faq_set_id)
        collection.delete(ids=[str(qa_id)])
    except Exception:
        pass  # collection doesn't exist or ID was never embedded — fine

def upsert_single_qa(faq_set_id, qa_pair):
    print(f"[chromadb] upsert faq_set_id={faq_set_id} qa_id={qa_pair['id']}")
    collection = get_collection(faq_set_id)
    collection.upsert(
        ids=[str(qa_pair["id"])],
        documents=[qa_pair["question"]],
        metadatas=[{"answer": qa_pair["answer"], "section_id": qa_pair["section_id"]}]
    )

def get_global_collection():
    return chroma_client.get_or_create_collection(name="global_phrases")

def embed_global_phrase(phrase_id, phrase, category, response):
    collection = get_global_collection()
    collection.upsert(
        ids=[str(phrase_id)],
        documents=[phrase],
        metadatas=[{"response": response, "category": category}]
    )

def query_global_phrases(question, n_results=1):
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