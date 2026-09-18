# services/self_improvement.py
import anthropic
import os
from dotenv import load_dotenv
from database import db, QAPair
from services.embedding import query_similar, upsert_single_qa
from services.spelling import correct_query

# Shared in-memory progress store, keyed by faq_set_id.
# total_estimated is set to len(canonical_pairs) at run start — this is a floor,
# not a true total, because red/amber items requeue and grow the worklist.
_self_improvement_progress: dict[int, dict] = {}

load_dotenv()
client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"), timeout=30.0)

PERSONAS = {
    "rude":     "rude and impatient",
    "polite":   "polite and formal",
    "rushed":   "rushed, informal, poor grammar",
    "confused": "confused and vague",
    "terse":    "terse and keyword-dropping, using minimal phrasing that naturally omits technical terms",
    "symptom":  "describing symptoms in plain real-world language, avoiding domain vocabulary entirely",
    "synonym":  "using near-synonyms a student might use instead of the precise domain terms",
    "verbose":  "verbose and over-explaining, rambling through context before getting to the actual question",
}

# The 2 personas most directly targeting vocabulary-coverage gaps; used for amber re-runs.
CORE_PERSONAS = [PERSONAS["terse"], PERSONAS["symptom"]]

# All 8 personas: 4 tone-based + 4 vocabulary/phrasing ones.
ALL_PERSONAS = list(PERSONAS.values())

# Threshold for the "already covered" check during self-improvement: if a variation
# retrieves its canonical answer with distance below this, no gap exists and we
# discard the variation. Intentionally looser than the live student-facing fallback
# in rag_query.py (which gates whether we're confident enough to answer at all) —
# these are different decisions: "good enough coverage" vs. "confident enough to answer".
SELF_IMPROVEMENT_COVERAGE_THRESHOLD = 0.8

VARIATION_PROMPT = """You are helping test and improve a lab chatbot's ability to \
understand different student phrasings. The goal is to generate realistic alternative \
wordings of a question so the chatbot can be trained to recognize them — ensuring real \
students get good answers regardless of how they type their question.

Original question: {original_question}

Rewrite this question the way a student with this style would type it into a chat box: {persona}. \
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


SAME_QUESTION_PROMPT = """Do these two questions ask for essentially the same \
information, even if worded differently or drawn from different lab contexts?

Question 1: {original_question}
Question 2: {matched_question}

Reply with ONLY "yes" or "no"."""


def generate_variation(original_question, persona):
    """Generates one rephrased version of a question in the style of a given persona,
    for use in self-improvement testing. The goal is a genuinely different wording —
    not a cosmetic reshuffle — so the chatbot can be trained to recognise varied
    student phrasings.

    max_tokens=200: sufficient for most rewrites, but the "verbose" persona explicitly
    asks for rambling, over-explaining phrasing and is the one most likely to approach
    this limit. Increase if verbose rewrites are being truncated.
    """
    prompt = VARIATION_PROMPT.format(original_question=original_question, persona=persona)
    response = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=200,
        messages=[{"role": "user", "content": prompt}]
    )
    return response.content[0].text.strip()


def validate_variation(original_question, original_answer, variation):
    """Sanity-checks whether a generated variation still asks for the same thing as
    the original question — catching cases where the persona rewrite drifted off-topic
    and the variation would be misleading to store as a valid paraphrase.

    max_tokens=10: deliberate — the prompt asks for a one-word "yes" or "no" response
    and anything longer indicates model misbehaviour. The caller checks only whether
    the response starts with "yes".
    """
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


def is_same_underlying_question(original_question, matched_question):
    """Checks whether two questions ask for essentially the same information,
    even if worded differently or drawn from different lab contexts. Called on
    the red path to distinguish a legitimate cross-canonical duplicate (same
    question appearing in two sections) from a genuine retrieval failure that
    warrants a new variant.

    max_tokens=10: same reasoning as validate_variation — one-word yes/no only.
    """
    prompt = SAME_QUESTION_PROMPT.format(
        original_question=original_question,
        matched_question=matched_question,
    )
    response = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=10,
        messages=[{"role": "user", "content": prompt}]
    )
    return response.content[0].text.strip().lower().startswith("yes")


def classify_match(matches, valid_ids):
    """Classify a retrieval result as 'green', 'amber', or 'red'.

    green: top match is any member of valid_ids (the canonical or any of its
           already-embedded siblings) and the distance is confident.
    red:   top match is a *different* entry and the distance is confident
           (retrieval is confidently wrong — highest-priority gap).
    amber: no match at all, or distance is not confident regardless of identity.

    valid_ids must be a set of string ids — the canonical root plus every
    variant that shares its answer and has already been upserted into ChromaDB.
    """
    if not matches:
        return "amber"
    top = matches[0]
    if top["distance"] >= SELF_IMPROVEMENT_COVERAGE_THRESHOLD:
        return "amber"
    if top["id"] in valid_ids:
        return "green"
    return "red"


def run_self_improvement(faq_set_id, approved_qa_pairs, max_total_processed=1000, max_variations_per_canonical=15):
    """Generates persona-based rephrasings of a FAQ Set's approved canonical questions,
    checks whether each rephrasing retrieves its canonical correctly from ChromaDB, and
    stores new QAPair variants for any genuine phrasing gap found — closing the distance
    between how a technician wrote a question and how a real student might type it.

    Parameters:
      faq_set_id: the FAQ Set to run against.
      approved_qa_pairs: list of dicts with keys id, question, answer, section_id —
        must be the technician-authored canonicals only, not previously-generated variants
        (to avoid re-generating variants of variants).
      max_total_processed: hard cap on total worklist iterations (default 1000).
      max_variations_per_canonical: cap on how many variants any one canonical can
        accumulate across all runs (default 15).

    Returns a dict with processed_count, green_count, amber_count, red_count.

    Known limitations:
    - No per-call error handling inside the loop. If generate_variation, query_similar,
      or validate_variation raises, the exception propagates immediately, aborting the
      remainder of the run. The caller (_run_self_improvement in app.py) catches this,
      logs it, and resets self_improvement_in_progress — but does not retry or resume
      from the point of failure.
    - ChromaDB writes (upsert_single_qa) happen immediately per-variant inside the loop,
      while the corresponding SQL rows are only flush()ed at that point and committed
      once at the very end (db.session.commit()). A mid-run crash leaves ChromaDB
      holding embedded entries for QAPair IDs that were never committed to SQL — ghost
      entries that will be returned by query_similar but whose SQL rows won't exist.
      This is an accepted gap, not yet fixed.
    """
    print(f"[si] start: faq_set_id={faq_set_id}, {len(approved_qa_pairs)} approved pairs")
    # Worklist items carry an optional "severity" key (None | "amber" | "red").
    # Initial canonicals have no severity tag → run ALL_PERSONAS.
    worklist = [dict(item, severity=None) for item in approved_qa_pairs]
    processed_count = 0
    green_count = 0
    amber_count = 0
    red_count = 0

    # Initialize progress store for this run.
    _self_improvement_progress[faq_set_id] = {
        "processed_count": 0,
        "green_count": 0,
        "amber_count": 0,
        "red_count": 0,
        "total_estimated": len(approved_qa_pairs),
    }
    # Keyed on the canonical (original technician) question's id.
    # source_qa["id"] always carries the canonical root id at every level of recursion,
    # so this correctly accumulates counts across all generations.
    variants_per_canonical = {}

    # Maps canonical_id → set of ChromaDB string ids that are valid "green" matches:
    # the root itself plus every sibling variant already embedded for that canonical.
    # Populated lazily on first encounter; updated immediately when new variants are
    # created mid-run, so siblings generated earlier in the same run are recognised
    # as green by subsequent variations of the same canonical.
    canonical_valid_ids: dict[int, set[str]] = {}

    while worklist and processed_count < max_total_processed:
        source_qa = worklist.pop(0)
        canonical_id = source_qa["id"]
        severity = source_qa.get("severity")

        if variants_per_canonical.get(canonical_id, 0) >= max_variations_per_canonical:
            print(f"[si]   canonical_id={canonical_id} at cap ({max_variations_per_canonical}) — skipping item")
            continue

        processed_count += 1
        print(f"[si] iteration {processed_count}: canonical_id={canonical_id}, severity={severity!r}, question={source_qa['question'][:60]!r}")

        # Lazily build the valid-ids set for this canonical — once per canonical_id,
        # not once per worklist item. Pre-existing siblings (from a prior run or an
        # earlier call in this process) are fetched from the DB on first encounter.
        if canonical_id not in canonical_valid_ids:
            siblings = db.session.query(QAPair.id).filter_by(generated_from_id=canonical_id).all()
            canonical_valid_ids[canonical_id] = {str(canonical_id)} | {str(s.id) for s in siblings}
        valid_ids = canonical_valid_ids[canonical_id]  # live reference — mutations are visible immediately

        # Items tagged "amber" run only the core vocabulary-gap personas;
        # "red" and untagged (initial canonicals) run all 8.
        persona_pool = CORE_PERSONAS if severity == "amber" else ALL_PERSONAS

        for persona in persona_pool:
            if variants_per_canonical.get(canonical_id, 0) >= max_variations_per_canonical:
                print(f"[si]   canonical_id={canonical_id} reached cap mid-item — stopping personas")
                break

            print(f"[si]   persona={persona!r} — calling generate_variation")
            variation_text = generate_variation(source_qa["question"], persona)
            print(f"[si]   generate_variation done: {variation_text[:80]!r}")

            print(f"[si]   calling query_similar")
            corrected_variation = correct_query(variation_text, faq_set_id)
            matches = query_similar(faq_set_id, corrected_variation, n_results=1)
            print(f"[si]   query_similar done: {len(matches)} match(es)")

            classification = classify_match(matches, valid_ids)
            print(f"[si]   classification={classification!r}")

            if classification == "green":
                green_count += 1
                _self_improvement_progress[faq_set_id]["green_count"] = green_count
                _self_improvement_progress[faq_set_id]["processed_count"] = processed_count
                print(f"[si]   already retrievable — skipping")
                continue  # retrieval already works — no gap, discard

            if classification == "amber":
                amber_count += 1
                _self_improvement_progress[faq_set_id]["amber_count"] = amber_count
            else:  # "red"
                red_count += 1
                _self_improvement_progress[faq_set_id]["red_count"] = red_count
                print(f"[si]   red — calling is_same_underlying_question against matched id={matches[0]['id']!r}")
                if is_same_underlying_question(source_qa["question"], matches[0]["question"]):
                    print(f"[si]   red reclassified as duplicate-match, skipping")
                    _self_improvement_progress[faq_set_id]["processed_count"] = processed_count
                    continue
            _self_improvement_progress[faq_set_id]["processed_count"] = processed_count

            # --- Check 2: LLM sanity check — did generation drift off-topic? ---
            # Only reached if Check 1 found a gap. Guards against storing a
            # nonsense/unrelated question as if it were a valid paraphrase.
            print(f"[si]   gap found ({classification}) — calling validate_variation")
            is_valid = validate_variation(
                source_qa["question"], source_qa["answer"], variation_text
            )
            print(f"[si]   validate_variation done: is_valid={is_valid}")
            if not is_valid:
                print(f"[si]   variation invalid (LLM drift) — skipping")
                continue  # LLM drifted, discard

            # Persist the validated variant
            print(f"[si]   writing new QAPair to DB")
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
            print(f"[si]   flushed new_qa.id={new_qa.id} — calling upsert_single_qa")

            # Register the new sibling immediately so later personas in this same
            # outer iteration (and any future requeue of this canonical) treat it
            # as a valid green match rather than a false red.
            canonical_valid_ids[canonical_id].add(str(new_qa.id))

            upsert_single_qa(faq_set_id, {
                "id": new_qa.id,
                "question": new_qa.question,
                "answer": new_qa.answer,
                "section_id": new_qa.section_id,
            })
            print(f"[si]   upsert done")

            variants_per_canonical[canonical_id] = variants_per_canonical.get(canonical_id, 0) + 1
            print(f"[si]   canonical_id={canonical_id} variant count now {variants_per_canonical[canonical_id]}/{max_variations_per_canonical}")

            if variants_per_canonical[canonical_id] < max_variations_per_canonical:
                worklist.append({
                    "id": canonical_id,
                    "question": variation_text,
                    "answer": source_qa["answer"],
                    "section_id": source_qa["section_id"],
                    "severity": classification,
                })

    print(f"[si] done: processed={processed_count}, green={green_count}, amber={amber_count}, red={red_count}")
    db.session.commit()

    # Leave final counts in the store — the frontend uses self_improvement_in_progress
    # going False as the signal to stop polling, not the absence of this entry.
    _self_improvement_progress[faq_set_id] = {
        "processed_count": processed_count,
        "green_count": green_count,
        "amber_count": amber_count,
        "red_count": red_count,
        "total_estimated": len(approved_qa_pairs),
    }

    return {
        "processed_count": processed_count,
        "green_count": green_count,
        "amber_count": amber_count,
        "red_count": red_count,
    }
