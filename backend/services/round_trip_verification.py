# services/round_trip_verification.py
import anthropic
import os
from dotenv import load_dotenv
from services.embedding import query_similar, embed_qa_pairs

load_dotenv()
client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

STUDENT_PERSONAS = [
    "rude and impatient",
    "polite and formal",
    "rushed, informal, poor grammar",
    "confused and vague",
]

CONFIDENCE_THRESHOLD = 0.6  # reuse/tune against whatever your rag_query fallback uses

VARIATION_PROMPT = """You are simulating a student rephrasing a question in their own words 
and style, while keeping the same underlying meaning.

Original question: {original_question}

Rewrite this question as a {persona} student might ask it — same meaning, different 
wording/style. Return ONLY the rewritten question, no other text.
"""

VALIDATION_PROMPT = """You are checking whether a rewritten question still means the same 
thing as the original.

Original question: {original_question}
Original answer: {original_answer}
Rewritten question: {variation}

Does the rewritten question still genuinely ask for the same information as the original — 
i.e. would the original answer still correctly address it? Reply with ONLY "yes" or "no".
"""


def generate_variation(original_question, persona):
    prompt = VARIATION_PROMPT.format(original_question=original_question, persona=persona)
    response = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=200,
        messages=[{"role": "user", "content": prompt}]
    )
    return response.content[0].text.strip()


def validate_variation(original_question, original_answer, variation):
    prompt = VALIDATION_PROMPT.format(
        original_question=original_question,
        original_answer=original_answer,
        variation=variation
    )
    response = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=10,
        messages=[{"role": "user", "content": prompt}]
    )
    return response.content[0].text.strip().lower().startswith("yes")


def round_trip_verify(faq_set_id, approved_qa_pairs, max_total_processed=100):
    worklist = list(approved_qa_pairs)
    processed_count = 0
    new_variants = []

    while worklist and processed_count < max_total_processed:
        source_qa = worklist.pop(0)
        processed_count += 1

        for persona in STUDENT_PERSONAS:
            variation_text = generate_variation(source_qa["question"], persona)

            # --- Check 1: round-trip test via embedding retrieval ---
            # This simulates exactly what happens when a real student asks a question
            matches = query_similar(faq_set_id, variation_text, n_results=1)

            if matches:
                top_match = matches[0]
                correct_id = str(source_qa["id"])
                already_correct = (
                    top_match["id"] == correct_id
                    and top_match["distance"] < CONFIDENCE_THRESHOLD
                )
                if already_correct:
                    continue  # retrieval already works — no gap, discard

            # --- Check 2: LLM sanity check — did generation drift off-topic? ---
            # Only reached if Check 1 found a gap. Guards against storing a 
            # nonsense/unrelated question as if it were a valid paraphrase.
            is_valid = validate_variation(
                source_qa["question"], source_qa["answer"], variation_text
            )
            if not is_valid:
                continue  # LLM drifted, discard

            new_variant = {
                "source_id": source_qa["id"],
                "question": variation_text,
                "answer": source_qa["answer"],
                "persona": persona,
                "source": "generated",  # tagging, per your point above
            }
            new_variants.append(new_variant)

            worklist.append({
                "id": source_qa["id"],
                "question": variation_text,
                "answer": source_qa["answer"],
            })

    return {
        "processed_count": processed_count,
        "new_variants": new_variants,
    }