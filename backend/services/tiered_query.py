# services/tiered_query.py
import os
import anthropic
import requests
from dotenv import load_dotenv
from services.embedding import query_similar, query_global_phrases
from database import db, Conversation, Message, UnansweredQuestion

load_dotenv()

TIER_1_THRESHOLD = 0.5        # embedding distance below this → Tier 1 direct answer
ESCALATION_THRESHOLD = 2      # consecutive misses before escalating to LLM tiers
GLOBAL_RUDE_THRESHOLD = 0.6   # loose — rude phrases need forgiving match tolerance
GLOBAL_CONV_THRESHOLD = 0.3   # tight — conversational phrases must be close matches

# Tier 3: cloud LLM (Anthropic Claude Haiku)
_anthropic_client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

# Tier 2: local LLM via Ollama
# Set these environment variables once real connection details are available.
# Until then, try_local_llm returns None and all queries fall through to Tier 3.
OLLAMA_URL = os.getenv("OLLAMA_URL")        # e.g. "http://localhost:11434"
OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3")


def _annotate_matches(matches):
    for m in matches:
        d = m["distance"]
        m["confidence_percent"] = round(max(0, 1 - d) * 100)
        if d < 0.4:
            m["confidence_label"] = "High confidence"
        elif d < 0.7:
            m["confidence_label"] = "Medium confidence"
        else:
            m["confidence_label"] = "Low confidence"
    return matches


def _save_messages(conversation_id, question, answer, tier):
    db.session.add(Message(conversation_id=conversation_id, role="student", content=question, tier=None))
    db.session.add(Message(conversation_id=conversation_id, role="assistant", content=answer, tier=tier))
    db.session.commit()


def try_local_llm(question, history, faq_set_id):
    # NOTE: The Ollama /api/generate endpoint shape used here is a best guess based on
    # Ollama's documented REST API. Verify the actual endpoint path, request/response
    # format, and auth mechanism once real connection details are available — the
    # OpenAI-compatible /api/chat endpoint or different request parameters may be needed.
    if not OLLAMA_URL or not OLLAMA_API_KEY:
        return None

    matches = query_similar(faq_set_id, question, n_results=3)
    context = "\n\n".join(f"Q: {m['question']}\nA: {m['answer']}" for m in matches)
    history_text = "\n".join(f"{m.role}: {m.content}" for m in history[-6:])
    prompt = f"""You are answering a student's question using the FAQ content and conversation history below. If the FAQ content doesn't contain a relevant answer, say you don't have enough information.

Conversation so far:
{history_text}

FAQ content:
{context}

Student's question: {question}
"""
    try:
        response = requests.post(
            f"{OLLAMA_URL}/api/generate",
            headers={"Authorization": f"Bearer {OLLAMA_API_KEY}"},
            json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False},
            timeout=30,
        )
        response.raise_for_status()
        return response.json()["response"]
    except Exception as e:
        print(f"[tiered_query] local LLM call failed: {e}")
        return None


def _call_cloud_llm(question, history, matches):
    context = "\n\n".join(f"Q: {m['question']}\nA: {m['answer']}" for m in matches)
    history_text = "\n".join(f"{m.role}: {m.content}" for m in history[-6:])

    prompt = f"""You are answering a student's question using only the FAQ content below.
If the FAQ content doesn't contain a relevant answer, say you don't have enough information and the student should ask a staff member.

Answer naturally and directly — do not refer to "the FAQ," "the content provided," or similar phrases. Just answer the question.

Conversation so far:
{history_text}

FAQ content:
{context}

Student's question: {question}

Answer the student's question clearly and directly, based only on the FAQ content above."""

    response = _anthropic_client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}]
    )
    return response.content[0].text


def answer_question_tiered(conversation_id, question):
    conv = db.session.get(Conversation, conversation_id)
    faq_set_id = conv.faq_set_id

    # Tier 1: pure embedding lookup, no LLM call
    matches = query_similar(faq_set_id, question, n_results=3)
    _annotate_matches(matches)

    if matches and matches[0]["distance"] < TIER_1_THRESHOLD:
        # Hit: reset counter, return stored answer directly
        conv.consecutive_fallback_count = 0
        db.session.commit()
        answer = matches[0]["answer"]
        _save_messages(conversation_id, question, answer, tier=1)
        return {"answer": answer, "tier": 1, "matches": matches, "source": "faq_set"}

    # FAQ Set missed — check global phrases before counting this as a real miss
    global_matches = query_global_phrases(question, n_results=1)
    if global_matches:
        gm = global_matches[0]
        threshold = GLOBAL_RUDE_THRESHOLD if gm["category"] == "rude" else GLOBAL_CONV_THRESHOLD
        if gm["distance"] < threshold:
            # Global phrase hit — canned response, no counter increment, no grey-list entry
            _save_messages(conversation_id, question, gm["response"], tier=1)
            return {"answer": gm["response"], "tier": 1, "matches": [], "source": "global_phrase", "global_category": gm["category"]}

    # Genuine miss: both the FAQ Set collection and global phrases missed
    conv.consecutive_fallback_count += 1

    # Log when the best FAQ match is low confidence (distance >= 0.7) or absent
    if not matches or matches[0]["distance"] >= 0.7:
        db.session.add(UnansweredQuestion(faq_set_id=faq_set_id, question_text=question))

    if conv.consecutive_fallback_count < ESCALATION_THRESHOLD:
        db.session.commit()
        fallback = "I don't have enough information to answer that. Please ask a staff member."
        _save_messages(conversation_id, question, fallback, tier=1)
        return {"answer": fallback, "tier": 1, "matches": matches, "source": "faq_set"}

    # Consecutive misses reached threshold — escalate to LLM tiers
    # Fetch history before committing the counter so the query is consistent
    history = (
        db.session.query(Message)
        .filter_by(conversation_id=conversation_id)
        .order_by(Message.created_at)
        .all()
    )
    db.session.commit()

    # Tier 2: local LLM via Ollama
    local_answer = try_local_llm(question, history, faq_set_id)
    if local_answer:
        conv.consecutive_fallback_count = 0
        db.session.commit()
        _save_messages(conversation_id, question, local_answer, tier=2)
        return {"answer": local_answer, "tier": 2, "matches": matches, "source": "faq_set"}

    # Tier 3: cloud LLM (manual fallback — not automatically triggered further)
    cloud_answer = _call_cloud_llm(question, history, matches)
    conv.consecutive_fallback_count = 0
    db.session.commit()
    _save_messages(conversation_id, question, cloud_answer, tier=3)
    return {"answer": cloud_answer, "tier": 3, "matches": matches, "source": "faq_set"}
