# services/embedding.py
import chromadb

chroma_client = chromadb.PersistentClient(path="chroma_db")

def get_collection(module_id):
    return chroma_client.get_or_create_collection(name=f"module_{module_id}")

def embed_qa_pairs(module_id, qa_pairs):
    collection = get_collection(module_id)

    ids = [str(qa["id"]) for qa in qa_pairs]
    documents = [qa["question"] for qa in qa_pairs]
    metadatas = [
        {"answer": qa["answer"], "section_id": qa["section_id"]}
        for qa in qa_pairs
    ]

    collection.add(ids=ids, documents=documents, metadatas=metadatas)
    
def query_similar(module_id, question, n_results=3):
    collection = get_collection(module_id)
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