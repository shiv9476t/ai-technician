# services/rag_query.py
import os
import anthropic
from datetime import datetime
from dotenv import load_dotenv
from services.embedding import query_similar
from database import db, UnansweredQuestion

load_dotenv()
client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

def answer_question(faq_set_id, question, n_results=3):
    matches = query_similar(faq_set_id, question, n_results=n_results)

    for m in matches:
        d = m["distance"]
        m["confidence_percent"] = round(max(0, 1 - d) * 100)
        if d < 0.4:
            m["confidence_label"] = "High confidence"
        elif d < 0.7:
            m["confidence_label"] = "Medium confidence"
        else:
            m["confidence_label"] = "Low confidence"

    # Log questions where no match is confident enough — best match is Low
    # confidence (distance >= 0.7) or no matches were found at all
    if not matches or matches[0]["distance"] >= 0.7:
        uq = UnansweredQuestion(faq_set_id=faq_set_id, question_text=question)
        db.session.add(uq)
        db.session.commit()

    context = "\n\n".join(
        f"Q: {m['question']}\nA: {m['answer']}" for m in matches
    )

    prompt = f"""You are answering a student's question using only the FAQ content below. 
    If the FAQ content doesn't contain a relevant answer, say you don't have enough information and the student should ask a lab technician.

    Answer naturally and directly, as if you're a knowledgeable lab assistant speaking to the student — do not refer to "the FAQ," "the content provided," or similar phrases. Just answer the question.

    FAQ content:
    {context}

    Student's question: {question}

    Answer the student's question clearly and directly, based only on the FAQ content above."""

    response = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}]
    )

    return {
        "answer": response.content[0].text,
        "matches": matches
    }