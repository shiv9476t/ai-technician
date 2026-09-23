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
# discard the variation. Kept equal to TIER_1_THRESHOLD in tiered_query.py so
# "covered" means exactly "would pass live Tier 1 matching" — no looser.
SELF_IMPROVEMENT_COVERAGE_THRESHOLD = 0.65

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

REWORD_PROMPT = """This paraphrase will be used to test an embedding-based retrieval system: \
it checks whether a student's phrasing gets matched to the correct stored question so they \
receive the right answer. Your goal is to generate realistic alternative phrasings a real \
student might actually type, that still mean the same thing as the original.

Original question: {question}

Write natural alternative phrasings that use genuinely different vocabulary. Think about \
the full range of ways a real student might ask this — informal or colloquial language, \
vague or uncertain phrasing from a student who doesn't know the exact terms, near-correct \
but technically wrong terminology a student might reasonably use (for example, "Rf value" \
instead of "retention factor" — these are particularly valuable variants to generate, not \
just acceptable ones), non-native speaker phrasing, describing a concept without naming it, \
or substituting a specific technical term with a different word a student might use for the \
same piece of equipment, technique, or measurement. Use your own judgement about which of \
these are actually relevant for this specific question, and how many paraphrases are worth \
writing — some questions have many natural variants, others don't. Do not treat these as a \
checklist to fill. Return ONLY the paraphrases, one per line, with no numbering, labels, or \
other text."""


def generate_rewording(question):
    """Makes one LLM call to generate vocabulary-diverse paraphrases of a canonical
    question. Returns all paraphrase strings the model chooses to write — the prompt
    instructs the model to use its own judgement on how many are appropriate, and no
    cap is applied here.

    This is the Phase 1 pass in run_self_improvement. It generates plain vocabulary
    bridges — different words for the same concept — rather than persona/tone rewrites.
    The goal is to cover vocabulary gaps that the embedding model can't bridge on its
    own (e.g. "degasser" vs "dissolved gas removal unit").

    max_tokens=1024: enough headroom for longer lists without artificially truncating.
    """
    response = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=1024,
        messages=[{"role": "user", "content": REWORD_PROMPT.format(question=question)}]
    )
    lines = [l.strip() for l in response.content[0].text.strip().split('\n') if l.strip()]
    return lines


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
    """Improves retrieval coverage for a FAQ Set in two phases.

    Phase 1 — reword pass: for each canonical question, makes one LLM call to generate
    vocabulary-diverse paraphrases (different words for the same concept). Paraphrases
    that already retrieve correctly (distance < SELF_IMPROVEMENT_COVERAGE_THRESHOLD) are
    discarded. Those that don't are stored as variants and queued for Phase 2.

    Phase 2 — persona/tone pass: processes the worklist populated by Phase 1 (stored
    reword variants and their descendants) through persona-based variation, identical to
    the old single-phase approach. Reword variants tagged "red" run all 8 personas; those
    tagged "amber" run only the 2 core vocabulary-gap personas.

    This ordering ensures vocabulary bridges are laid down first — so the persona pass
    operates on a richer index — and that every stored variant gets persona coverage,
    not just the raw canonical phrasing.

    Parameters:
      faq_set_id: the FAQ Set to run against.
      approved_qa_pairs: list of dicts with keys id, question, answer, section_id —
        must be technician-authored canonicals only, not previously-generated variants.
      max_total_processed: hard cap on Phase 2 worklist iterations (default 1000).
        Phase 1 (reword pass) is uncapped and runs fully before Phase 2 begins.
      max_variations_per_canonical: cap on how many variants any one canonical can
        accumulate across both phases (default 15).

    Returns a dict with processed_count, green_count, amber_count, red_count.

    Known limitations (unchanged from previous version):
    - No per-call error handling inside either loop. Any exception propagates immediately,
      aborting the remainder of the run. The caller catches and resets the progress flag.
    - ChromaDB writes happen immediately per-variant while SQL rows are committed in two
      batches (end of Phase 1, end of Phase 2). A mid-run crash can leave ghost ChromaDB
      entries for uncommitted SQL rows.
    """
    print(f"[si] start: faq_set_id={faq_set_id}, {len(approved_qa_pairs)} approved pairs")

    worklist = []
    processed_count = 0
    green_count = 0
    amber_count = 0
    red_count = 0

    _self_improvement_progress[faq_set_id] = {
        "processed_count": 0,
        "green_count": 0,
        "amber_count": 0,
        "red_count": 0,
        "total_estimated": len(approved_qa_pairs),
    }

    # Keyed on canonical id. source_qa["id"] always carries the canonical root id at
    # every level so this accumulates correctly across both phases.
    variants_per_canonical = {}

    # Maps canonical_id → set of ChromaDB string ids that are valid "green" matches.
    # Populated lazily; updated immediately when new variants are created so siblings
    # generated earlier are recognised as green by later iterations of the same canonical.
    canonical_valid_ids: dict[int, set[str]] = {}

    # ── Phase 1: reword pass ─────────────────────────────────────────────────────────
    # One LLM call per canonical → vocabulary-diverse paraphrases. Store those that
    # don't retrieve correctly; queue them for Phase 2.
    print(f"[si] phase 1: reword pass across {len(approved_qa_pairs)} canonicals")
    for canonical in approved_qa_pairs:
        canonical_id = canonical["id"]

        if canonical_id not in canonical_valid_ids:
            siblings = db.session.query(QAPair.id).filter_by(generated_from_id=canonical_id).all()
            canonical_valid_ids[canonical_id] = {str(canonical_id)} | {str(s.id) for s in siblings}
        valid_ids = canonical_valid_ids[canonical_id]

        print(f"[si]   reword canonical_id={canonical_id}: {canonical['question'][:60]!r}")
        rewords = generate_rewording(canonical["question"])
        print(f"[si]   got {len(rewords)} rewords")

        for reword in rewords:
            if variants_per_canonical.get(canonical_id, 0) >= max_variations_per_canonical:
                print(f"[si]     canonical_id={canonical_id} at cap — stopping rewords")
                break

            corrected = correct_query(reword, faq_set_id)
            matches = query_similar(faq_set_id, corrected, n_results=1)
            classification = classify_match(matches, valid_ids)

            if classification == "green":
                green_count += 1
                _self_improvement_progress[faq_set_id]["green_count"] = green_count
                print(f"[si]     reword already covered — skip")
                continue

            if classification == "red":
                red_count += 1
                _self_improvement_progress[faq_set_id]["red_count"] = red_count
                print(f"[si]     reword red — calling is_same_underlying_question")
                if is_same_underlying_question(canonical["question"], matches[0]["question"]):
                    print(f"[si]     reword red but same underlying question — skip")
                    continue
            else:
                amber_count += 1
                _self_improvement_progress[faq_set_id]["amber_count"] = amber_count

            if not validate_variation(canonical["question"], canonical["answer"], reword):
                print(f"[si]     reword invalid (drift) — skip")
                continue

            print(f"[si]     reword gap ({classification}) — storing variant")
            new_qa = QAPair(
                section_id=canonical["section_id"],
                question=reword,
                answer=canonical["answer"],
                reviewed=True,
                source="generated",
                generated_from_id=canonical_id,
            )
            db.session.add(new_qa)
            db.session.flush()

            canonical_valid_ids[canonical_id].add(str(new_qa.id))
            upsert_single_qa(faq_set_id, {
                "id": new_qa.id,
                "question": new_qa.question,
                "answer": new_qa.answer,
                "section_id": new_qa.section_id,
            })

            variants_per_canonical[canonical_id] = variants_per_canonical.get(canonical_id, 0) + 1
            print(f"[si]     canonical_id={canonical_id} variant count now {variants_per_canonical[canonical_id]}/{max_variations_per_canonical}")

            if variants_per_canonical[canonical_id] < max_variations_per_canonical:
                worklist.append({
                    "id": canonical_id,
                    "question": reword,
                    "answer": canonical["answer"],
                    "section_id": canonical["section_id"],
                    "severity": classification,
                })

    db.session.commit()
    print(f"[si] phase 1 done: {len(worklist)} reword variants queued for persona pass")
    _self_improvement_progress[faq_set_id]["total_estimated"] = len(approved_qa_pairs) + len(worklist)

    # ── Phase 2: persona/tone pass ───────────────────────────────────────────────────
    # Process stored reword variants through persona-based variation, using the same
    # logic as the old single-phase loop. Worklist is self-replenishing: new variants
    # that find gaps get queued for further persona coverage.
    print(f"[si] phase 2: persona/tone pass, initial worklist size={len(worklist)}")
    while worklist and processed_count < max_total_processed:
        source_qa = worklist.pop(0)
        canonical_id = source_qa["id"]
        severity = source_qa.get("severity")

        if variants_per_canonical.get(canonical_id, 0) >= max_variations_per_canonical:
            print(f"[si]   canonical_id={canonical_id} at cap — skipping item")
            continue

        processed_count += 1
        print(f"[si] phase2 iteration {processed_count}: canonical_id={canonical_id}, severity={severity!r}, question={source_qa['question'][:60]!r}")

        if canonical_id not in canonical_valid_ids:
            siblings = db.session.query(QAPair.id).filter_by(generated_from_id=canonical_id).all()
            canonical_valid_ids[canonical_id] = {str(canonical_id)} | {str(s.id) for s in siblings}
        valid_ids = canonical_valid_ids[canonical_id]

        # "amber" reword variants run only the core vocabulary-gap personas;
        # "red" reword variants run all 8.
        persona_pool = CORE_PERSONAS if severity == "amber" else ALL_PERSONAS

        for persona in persona_pool:
            if variants_per_canonical.get(canonical_id, 0) >= max_variations_per_canonical:
                print(f"[si]   canonical_id={canonical_id} reached cap mid-item — stopping personas")
                break

            print(f"[si]   persona={persona!r} — calling generate_variation")
            variation_text = generate_variation(source_qa["question"], persona)
            print(f"[si]   generate_variation done: {variation_text[:80]!r}")

            corrected_variation = correct_query(variation_text, faq_set_id)
            matches = query_similar(faq_set_id, corrected_variation, n_results=1)
            classification = classify_match(matches, valid_ids)
            print(f"[si]   classification={classification!r}")

            if classification == "green":
                green_count += 1
                _self_improvement_progress[faq_set_id]["green_count"] = green_count
                _self_improvement_progress[faq_set_id]["processed_count"] = processed_count
                print(f"[si]   already retrievable — skipping")
                continue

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

            print(f"[si]   gap found ({classification}) — calling validate_variation")
            is_valid = validate_variation(source_qa["question"], source_qa["answer"], variation_text)
            print(f"[si]   validate_variation done: is_valid={is_valid}")
            if not is_valid:
                print(f"[si]   variation invalid (LLM drift) — skipping")
                continue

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
            db.session.flush()
            print(f"[si]   flushed new_qa.id={new_qa.id} — calling upsert_single_qa")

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
