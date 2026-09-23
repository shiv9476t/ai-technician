# services/tiered_query.py
#
# Threshold reference — this file contains more distinct threshold values than any
# other file in the codebase. Change one carefully; the others are nearby and interact:
#
#   TIER_1_THRESHOLD       = 0.5  — embedding distance below which Tier 1 answers directly
#   ESCALATION_THRESHOLD   = 2    — consecutive misses before escalating to Tier 2/3
#   GLOBAL_RUDE_THRESHOLD  = 0.6  — max distance for a "rude" global phrase to match
#   GLOBAL_CONV_THRESHOLD  = 0.3  — max distance for a "conversational" global phrase to match
#
#   Grey-list threshold    = 0.7  — inline in answer_question_tiered; distance >= this
#                                   logs the question to UnansweredQuestion for technician
#                                   review. Deliberately stricter than TIER_1_THRESHOLD —
#                                   see answer_question_tiered's docstring for the tradeoff.
#
#   _annotate_matches buckets: 0.4 (High/Medium boundary), 0.7 (Medium/Low boundary) —
#                               display-only, independent of all decision thresholds above.

import os
import anthropic
import requests
from dotenv import load_dotenv
from services.embedding import query_similar, query_global_phrases
from services.spelling import correct_query
from database import db, Conversation, Message, UnansweredQuestion, QAPair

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
    """Adds confidence_percent and confidence_label to each match for display in the
    Testing-stage diagnostics interface. Purely cosmetic — these labels are not used
    in any tier's decision-making logic. The bucket boundaries (< 0.4 → High, < 0.7 →
    Medium, else Low) are independent of TIER_1_THRESHOLD and every other threshold in
    this file; changing those thresholds does not affect these labels, and vice versa.
    """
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
    """Writes two Message rows per conversation turn: the student's question (tier=None)
    and the assistant's answer tagged with the tier that produced it (1, 2, or 3).
    """
    db.session.add(Message(conversation_id=conversation_id, role="student", content=question, tier=None))
    db.session.add(Message(conversation_id=conversation_id, role="assistant", content=answer, tier=tier))
    db.session.commit()


def _build_grounded_prompt(question, history, context):
    """Builds the grounded LLM prompt shared by both Tier 2 (try_local_llm) and Tier 3
    (_call_cloud_llm) — not duplicated. Bounds history to the last 6 messages to keep
    prompt size predictable regardless of conversation length.

    Enforces three grounding safeguards in the prompt rules:
    - Answer only from <faq_context>; no outside knowledge even if the model has it.
    - Partial matches: answer with what's there and flag the gap, rather than filling
      it from outside knowledge.
    - No meta-references ("the FAQ," "the context"): answers should read naturally to
      a student, not like a retrieval system narrating its own output.
    """
    history_text = "\n".join(f"{m.role}: {m.content}" for m in history[-6:])
    return f"""You are answering a student's question using ONLY the information inside <faq_context> below.

Rules:
- Answer using ONLY the information inside <faq_context>. Do not use any outside knowledge, even if you have more complete information on the topic.
- If <faq_context> only partially answers the question, answer with what is there and note that the rest is not covered in the available information.
- If <faq_context> contains no relevant answer at all, say you don't have enough information and the student should ask a staff member.
- Answer naturally and directly — do not refer to "the FAQ," "the context," or similar phrases. Just answer the question.

Conversation so far:
{history_text}

<faq_context>
{context}
</faq_context>

Student's question: {question}"""


def try_local_llm(question, history, faq_set_id):
    """Tier 2: attempts to answer using a local LLM via Ollama. Returns None if
    OLLAMA_URL is not configured (causing the caller to fall through to Tier 3) or if
    the Ollama call fails, logging the error and returning None rather than raising.

    Re-runs query_similar independently rather than reusing Tier 1's already-computed
    matches — a minor, harmless inefficiency. This is asymmetric with _call_cloud_llm,
    which receives the caller's matches directly. Not a bug, just an inconsistency worth
    noting if this code is ever refactored.
    """
    print(f"[tiered_query] OLLAMA_URL={OLLAMA_URL!r}, OLLAMA_MODEL={OLLAMA_MODEL!r}")
    # OLLAMA_URL is required; OLLAMA_API_KEY is optional — the Loughborough server
    # doesn't require auth, but the header is included when set so that adding auth
    # later requires only an env-var change, not a code change.
    if not OLLAMA_URL:
        return None

    matches = query_similar(faq_set_id, question, n_results=3)
    context = "\n\n".join(f"Q: {m['question']}\nA: {m['answer']}" for m in matches)
    prompt = _build_grounded_prompt(question, history, context)
    headers = {"Authorization": f"Bearer {OLLAMA_API_KEY}"} if OLLAMA_API_KEY else {}
    try:
        response = requests.post(
            f"{OLLAMA_URL}/api/chat",
            headers=headers,
            json={"model": OLLAMA_MODEL, "messages": [{"role": "user", "content": prompt}], "stream": False},
            timeout=30,
        )
        response.raise_for_status()
        return response.json()["message"]["content"]
    except Exception as e:
        print(f"[tiered_query] local LLM call failed: {e}")
        return None


def _call_cloud_llm(question, history, matches):
    """Tier 3: answers using the cloud LLM (Claude Haiku), grounded by caller-supplied
    matches rather than re-querying ChromaDB.

    Warning: no error handling. Unlike try_local_llm, which catches exceptions and
    returns None, any exception here propagates uncaught out of answer_question_tiered
    entirely. Since Tier 3 is the final fallback, a failure returns a raw unhandled
    exception to the student rather than any graceful message. This is a real gap worth
    fixing — a try/except here returning a safe fallback string would prevent the most
    visible class of runtime errors from reaching the student.
    """
    context = "\n\n".join(f"Q: {m['question']}\nA: {m['answer']}" for m in matches)
    prompt = _build_grounded_prompt(question, history, context)
    response = _anthropic_client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}]
    )
    return response.content[0].text


def answer_question_tiered(conversation_id, question):
    """Main query entry point. Runs the full tiered escalation chain for a student
    question and returns a dict with answer, tier, matches, and source.

    Escalation chain:
      Tier 1 — embedding similarity lookup (query_similar). If the closest match is
               within TIER_1_THRESHOLD (0.5), return its stored answer directly.
               Before counting a miss, check the global_phrases collection for a canned
               rude/conversational response (separate thresholds per category).
      Generic fallback — on a genuine miss, increment consecutive_fallback_count and
               return a "please ask a staff member" message until ESCALATION_THRESHOLD
               (2) consecutive misses are reached.
      Tier 2 — local LLM via Ollama, grounded by the top-3 FAQ matches as context.
               Falls through to Tier 3 if Ollama is unconfigured or fails.
      Tier 3 — cloud LLM (Claude Haiku), same grounding approach. Last resort.

    Grey-list gap (intentional but unreviewed tradeoff):
      Questions are logged to UnansweredQuestion (for technician review) only when
      distance >= 0.7, which is stricter than TIER_1_THRESHOLD (0.5). This means
      questions with distance between 0.5 and 0.7 — close enough to miss Tier 1 but
      not far enough to trigger grey-listing — fall through silently with no permanent
      record. The stricter threshold is deliberate (to avoid flooding the grey list with
      near-misses), but the tradeoff hasn't been revisited since it was set. Whoever
      owns this system next should make a conscious decision about whether this gap
      zone is acceptable, rather than simply matching the two thresholds without
      considering what the grey list is actually for.
    """
    conv = db.session.get(Conversation, conversation_id)
    faq_set_id = conv.faq_set_id

    # Tier 1: pure embedding lookup, no LLM call.
    # Spelling-correct before embedding — corrected form is used only for retrieval;
    # the original question is preserved for Message and UnansweredQuestion storage.
    corrected_question = correct_query(question, faq_set_id)
    matches = query_similar(faq_set_id, corrected_question, n_results=3)
    _annotate_matches(matches)
    for m in matches:
        qa_row = db.session.get(QAPair, int(m["id"]))
        m["source"] = qa_row.source if qa_row else None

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
