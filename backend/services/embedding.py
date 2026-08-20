# services/embedding.py
import chromadb

chroma_client = chromadb.PersistentClient(path="chroma_db")

def get_collection(faq_set_id):
    return chroma_client.get_or_create_collection(name=f"faq_set_{faq_set_id}")

def embed_qa_pairs(faq_set_id, qa_pairs):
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