# services/spelling.py
import re
from spellchecker import SpellChecker
from rapidfuzz import fuzz, process as fuzz_process
from database import db, QAPair, Section

# Minimum rapidfuzz fuzz.ratio score (0–100) required to apply a fuzzy correction.
# fuzz.ratio is pure whole-string Levenshtein similarity — it does NOT do partial or
# substring matching (unlike the default WRatio scorer, which caused short vocab words
# like "or" to match long misspellings at high scores via substring alignment).
# Benchmarked against known cases:
#   chormagram → chromatogram = 81.8   represnt → represent = 94.1
#   chromgram  → chromatogram = 85.7   calbraton → calibration = 90.0
# Threshold of 80 captures all of the above. Raise to be more conservative.
SPELLING_CORRECTION_THRESHOLD = 80

_vocab_cache: dict[int, set[str]] = {}
_spell = SpellChecker()


def _build_vocabulary(faq_set_id: int) -> set[str]:
    pairs = (
        db.session.query(QAPair)
        .join(Section, QAPair.section_id == Section.id)
        .filter(Section.faq_set_id == faq_set_id, QAPair.deleted_at.is_(None))
        .all()
    )
    vocab: set[str] = set()
    for pair in pairs:
        for text in (pair.question, pair.answer):
            tokens = re.sub(r"[^\w\s]", " ", text.lower()).split()
            vocab.update(t for t in tokens if t)
    return vocab


def _get_vocabulary(faq_set_id: int) -> set[str]:
    if faq_set_id not in _vocab_cache:
        _vocab_cache[faq_set_id] = _build_vocabulary(faq_set_id)
    return _vocab_cache[faq_set_id]


def correct_query(query: str, faq_set_id: int) -> str:
    """
    Return a spelling-corrected version of query using the FAQ Set's own vocabulary.

    Three gates are checked per word, in order — each stops processing for that word
    if it passes:
      Gate 1 — word is already in the FAQ vocabulary → leave unchanged.
      Gate 2 — word is a recognized general English word → leave unchanged (blocks
               fuzzy correction of real words that happen to resemble domain terms,
               e.g. "essay" must never become "assay").
      Gate 3 — fuzzy match against FAQ vocabulary (all lengths, score ≥
               SPELLING_CORRECTION_THRESHOLD) → apply correction if found.

    The original question string is preserved at the call site for storage; only the
    embedding lookup uses the corrected form.
    """
    vocab = _get_vocabulary(faq_set_id)
    corrected_words = []

    for word in query.split():
        # Strip surrounding punctuation to get the bare token for gate checks.
        stem = re.sub(r"[^\w]", "", word).lower()
        if not stem:
            corrected_words.append(word)
            continue

        # Gate 1: already a known FAQ vocabulary term
        if stem in vocab:
            corrected_words.append(word)
            continue

        # Gate 2: recognized standard English word — never overwrite with a domain term
        if _spell.known([stem]):
            corrected_words.append(word)
            continue

        # Gate 3: fuzzy match against FAQ vocabulary.
        # No length floor — Gates 1 and 2 already exclude real words and known vocab
        # terms, so short words that reach here are genuine unknowns worth correcting.
        # The length floor was deliberately removed; don't add it back without first
        # confirming the threshold alone isn't sufficient to prevent false corrections.
        result = fuzz_process.extractOne(stem, vocab, scorer=fuzz.ratio, score_cutoff=SPELLING_CORRECTION_THRESHOLD)
        if result:
            replacement, score, _ = result
            print(f"[spelling] corrected {stem!r} -> {replacement!r} (gate 3, score={score})")
            corrected_words.append(replacement)
        else:
            corrected_words.append(word)

    return " ".join(corrected_words)
