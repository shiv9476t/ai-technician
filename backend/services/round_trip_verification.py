# services/round_trip_verification.py
import anthropic
import os
from dotenv import load_dotenv
from database import db, QAPair
from services.embedding import query_similar, upsert_single_qa

load_dotenv()
client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"), timeout=30.0)

STUDENT_PERSONAS = [
    "rude and impatient",
    "polite and formal",
    "rushed, informal, poor grammar",
    "confused and vague",
]

# Threshold for the "already covered" check during verification: if a variation
# retrieves its canonical answer with distance below this, no gap exists and we
# discard the variation. Intentionally looser than the live student-facing fallback
# in rag_query.py (which gates whether we're confident enough to answer at all) —
# these are different decisions: "good enough coverage" vs. "confident enough to answer".
VERIFICATION_COVERAGE_THRESHOLD = 0.8

VARIATION_PROMPT = """You are helping test and improve a chemistry lab chatbot's ability to \
understand different student phrasings. The goal is to generate realistic alternative \
wordings of a question so the chatbot can be trained to recognize them — ensuring real \
students get good answers regardless of how they type their question.

Original question: {original_question}

Rewrite this question as a {persona} student might type it into a chat box. \
Use genuinely different wording and sentence structure — not just a cosmetic reshuffling \
of the same words. Do not use spoken filler words (like "um", "uh", "aight") that \
wouldn't appear in typed text. Return ONLY the rewritten question, no other text.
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


def round_trip_verify(faq_set_id, approved_qa_pairs, max_total_processed=1000, max_variations_per_canonical=15):
    print(f"[rtv] start: faq_set_id={faq_set_id}, {len(approved_qa_pairs)} approved pairs")
    worklist = list(approved_qa_pairs)
    processed_count = 0
    new_variants = []
    # Keyed on the canonical (original technician) question's id.
    # source_qa["id"] always carries the canonical root id at every level of recursion,
    # so this correctly accumulates counts across all generations.
    variants_per_canonical = {}

    while worklist and processed_count < max_total_processed:
        source_qa = worklist.pop(0)
        canonical_id = source_qa["id"]

        if variants_per_canonical.get(canonical_id, 0) >= max_variations_per_canonical:
            print(f"[rtv]   canonical_id={canonical_id} at cap ({max_variations_per_canonical}) — skipping item")
            continue

        processed_count += 1
        print(f"[rtv] iteration {processed_count}: canonical_id={canonical_id}, question={source_qa['question'][:60]!r}")

        for persona in STUDENT_PERSONAS:
            if variants_per_canonical.get(canonical_id, 0) >= max_variations_per_canonical:
                print(f"[rtv]   canonical_id={canonical_id} reached cap mid-item — stopping personas")
                break

            print(f"[rtv]   persona={persona!r} — calling generate_variation")
            variation_text = generate_variation(source_qa["question"], persona)
            print(f"[rtv]   generate_variation done: {variation_text[:80]!r}")

            print(f"[rtv]   calling query_similar")
            matches = query_similar(faq_set_id, variation_text, n_results=1)
            print(f"[rtv]   query_similar done: {len(matches)} match(es)")

            if matches:
                top_match = matches[0]
                already_correct = (
                    top_match["id"] == str(canonical_id)
                    and top_match["distance"] < VERIFICATION_COVERAGE_THRESHOLD
                )
                if already_correct:
                    print(f"[rtv]   already retrievable (id={top_match['id']}, dist={top_match['distance']:.3f}) — skipping")
                    continue  # retrieval already works — no gap, discard

            # --- Check 2: LLM sanity check — did generation drift off-topic? ---
            # Only reached if Check 1 found a gap. Guards against storing a
            # nonsense/unrelated question as if it were a valid paraphrase.
            print(f"[rtv]   gap found — calling validate_variation")
            is_valid = validate_variation(
                source_qa["question"], source_qa["answer"], variation_text
            )
            print(f"[rtv]   validate_variation done: is_valid={is_valid}")
            if not is_valid:
                print(f"[rtv]   variation invalid (LLM drift) — skipping")
                continue  # LLM drifted, discard

            # Persist the validated variant
            print(f"[rtv]   writing new QAPair to DB")
            new_qa = QAPair(
                section_id=source_qa["section_id"],
                question=variation_text,
                answer=source_qa["answer"],
                reviewed=True,
                source="generated",
                generated_from_id=canonical_id,
            )
            db.session.add(new_qa)
            db.session.flush()  # get new_qa.id before upsert
            print(f"[rtv]   flushed new_qa.id={new_qa.id} — calling upsert_single_qa")

            upsert_single_qa(faq_set_id, {
                "id": new_qa.id,
                "question": new_qa.question,
                "answer": new_qa.answer,
                "section_id": new_qa.section_id,
            })
            print(f"[rtv]   upsert done")

            variants_per_canonical[canonical_id] = variants_per_canonical.get(canonical_id, 0) + 1
            print(f"[rtv]   canonical_id={canonical_id} variant count now {variants_per_canonical[canonical_id]}/{max_variations_per_canonical}")

            new_variants.append({
                "source_id": canonical_id,
                "question": variation_text,
                "answer": source_qa["answer"],
                "persona": persona,
                "source": "generated",
            })

            if variants_per_canonical[canonical_id] < max_variations_per_canonical:
                worklist.append({
                    "id": canonical_id,
                    "question": variation_text,
                    "answer": source_qa["answer"],
                    "section_id": source_qa["section_id"],
                })

    print(f"[rtv] done: processed={processed_count}, new_variants={len(new_variants)}")
    db.session.commit()

    return {
        "processed_count": processed_count,
        "new_variants": new_variants,
    }
