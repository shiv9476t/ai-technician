# services/faq_generation.py
#
# Pure library of standalone generation functions — there is no orchestration logic
# here. None of these functions call each other. All sequencing, looping over
# documents/sections, and database work lives in app.py's Generate route handler.
#
# Intended calling order (as orchestrated by app.py):
#
#   Lab-script generation (always runs):
#     1. segment_document(combined_text)
#        → once; splits the combined lab-script text into sections
#     2. generate_faqs_for_section(title, text, ...)
#        → once per section; produces Q&A pairs for that section
#
#   Equipment-manual generation (only if a manual is uploaded):
#     3. generate_manual_summary(manual_text)
#        → once per manual; cached on Document.manual_summary
#     4. generate_lab_context(section_records, manual_summaries)
#        → once; identifies equipment relevance per section
#     5. generate_manual_qa_text(manual_text, step_a_output)
#        → once per manual; generates equipment Q&A scoped to sections
#
# Lab-script generation always runs first because equipment-manual generation
# depends on sections already existing (generate_lab_context takes section_records).
# Equipment-manual generation is skipped entirely if no manual is uploaded.

import os
import json
import base64
import anthropic
from dotenv import load_dotenv

load_dotenv()
client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

# When True, equipment-manual generation runs a separate LLM call against the manual's
# extracted images in addition to its text. Defaulted off: a 100+ image manual
# can approach or exceed the 200k-token context limit on images alone.
PROCESS_MANUAL_IMAGES = False

_EXT_TO_MEDIA_TYPE = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
}

SEGMENT_ONLY_PROMPT = """You are analyzing a university lab manual. Each line below is numbered.

First, determine whether this document covers a SINGLE lab/experiment or MULTIPLE distinct labs/experiments. Then apply the appropriate segmentation strategy:

IF THE DOCUMENT COVERS A SINGLE LAB:
- Prefer treating it as ONE cohesive section unless there are genuinely large, distinct parts
  (e.g. an unusually long standalone safety briefing that is clearly separable from the lab procedure).
- Do NOT split intro/learning outcomes/safety/procedure into separate sections just because they
  appear as sub-headings — these are part of one lab and belong together.
- Do NOT use "Session 1" style naming when there is only one lab in the document. Name the section
  after the actual lab or experiment (e.g. "Titration Lab", "Flame Test Experiment").
- A single-lab document should typically produce 1 section, or at most 2 if there is a truly
  substantial and distinct standalone part.

IF THE DOCUMENT COVERS MULTIPLE DISTINCT LABS:
- Use one "general" section for content that applies across all labs (e.g. introduction, shared
  health & safety, equipment guides, appendices).
- Use one "session" section per distinct lab session (e.g. "Session 1: Titration", "Session 2: Flame Tests").
- A long, multi-lab manual may reasonably have several sections.

In both cases:
- Use the LAST/actual occurrence of each section heading in the document (not any mention of it
  in a table of contents near the start).
- Don't over-split closely related content, and don't force unrelated content into a single section.

For each section, return its title, type, and the start_line and end_line (line numbers) covering its content.

Return ONLY valid JSON, no other text:
{{
  "sections": [
    {{"title": "string", "type": "general" or "session", "start_line": number, "end_line": number}}
  ]
}}

Document (numbered lines):
{numbered_text}
"""

FAQ_FOR_SECTION_PROMPT = """You are building the knowledge base for an AI Technician — a chatbot that
stands in for a human lab technician, answering students' questions in real time while they are
actively performing this lab session.

These Q&A pairs are retrieved by embedding similarity search against real student questions. Generate
questions that a person would actually ask — not formal document excerpts or documentation summaries.

Your job is to generate the FAQs a student would realistically ask a technician DURING the lab itself
— things like: what to do next in a procedure, how to use or troubleshoot equipment, what a measurement
or result means, safety concerns, or what happens if something goes wrong mid-experiment.

Phrasing rules (apply to both questions and answers):
- Phrase each question the way a person would naturally ask it — clear, direct, and grammatically
  complete. Not a formal document-style restatement, but not deliberately casual either.
- Name subjects explicitly. Do not use vague pronouns ("it," "that," "those," "them") to refer to
  something not named in the same sentence — this applies to questions and answers equally.
  Bad: "What are those?" / "Why does it matter?"
  Good: "What are the smaller peaks at 1.767 and 2.784 minutes?" / "Why does the column temperature matter?"
- Do not open questions with narrative preambles or quote the lab script verbatim.
  Bad: "Looking at the chromatogram, what's the big peak at 2.598 minutes?"
  Good: "What is the peak at 2.598 minutes on the caffeine chromatogram?"
  Referencing a procedural step in plain words is fine ("does the filter size matter before
  injecting?") — quoting it with quotation marks is not.
- Do not use contrasting language ("but," "however") to set up a contrast between two identical facts.

Do NOT generate questions about course administration, lab reports, assessments, scheduling, or
"can I ask questions about X" — those are not things a student would ask mid-experiment, and are
outside this system's role.

Section: {title}
{custom_context_block}
{image_instruction}Generate as many well-grounded, genuinely useful frequently asked questions as this content supports
(roughly 10-25, but prioritize relevance and quality over hitting a specific number — do not invent
filler questions). Answers must be clear, accurate, and based only on the content below.

Return ONLY valid JSON, no other text:
{{
  "faqs": [
    {{"question": "string", "answer": "string"}}
  ]
}}

Section text:
{section_text}
"""

# Inserted into FAQ_FOR_SECTION_PROMPT only when images are provided
IMAGE_INSTRUCTION = (
    "Images from this section are included above. You MUST generate a minimum of 2-3 FAQ "
    "pairs based specifically on details that are visible ONLY in the image(s) and are NOT "
    "stated in the surrounding text — for example: specific labeled values on an instrument, "
    "the physical layout or arrangement of equipment, numbered steps shown in a diagram, or "
    "data points visible only graphically (e.g. a peak value on a chromatogram, a reading on "
    "a scale). This is a hard requirement when images are provided, not an optional suggestion. "
    "Do not substitute text-derived questions to meet this minimum — the questions must be "
    "answerable only by looking at the image(s). After meeting this minimum, also generate "
    "any additional FAQ pairs supported by the text.\n\n"
)


def _parse_json_response(raw_text):
    raw_text = raw_text.strip()
    if raw_text.startswith("```"):
        raw_text = raw_text.split("\n", 1)[1]
        raw_text = raw_text.rsplit("```", 1)[0]
    return json.loads(raw_text.strip())


def _extract_text(response):
    """Return the text from the first TextBlock in response.content, skipping
    any ThinkingBlock or other non-text blocks (e.g. from extended thinking)."""
    for block in response.content:
        if hasattr(block, "text"):
            return block.text
    raise ValueError(f"No text block found in response: {response.content!r}")


def segment_document(document_text):
    """
    Runs the LLM segmentation step. Returns a list of section dicts:
      {title, type, start_line, end_line, text}
    start_line and end_line are indices into document_text.split("\\n").
    """
    lines = document_text.split("\n")
    numbered_text = "\n".join(f"{i}: {line}" for i, line in enumerate(lines))

    segment_prompt = SEGMENT_ONLY_PROMPT.format(numbered_text=numbered_text)
    segment_response = client.messages.create(
        model="claude-sonnet-5",
        max_tokens=2048,
        messages=[{"role": "user", "content": segment_prompt}]
    )
    raw_segments = _parse_json_response(_extract_text(segment_response))["sections"]

    segments = []
    for section in raw_segments:
        start = max(0, section["start_line"])
        end = min(len(lines), section["end_line"])
        section_text = "\n".join(lines[start:end]).strip()
        llm_end = section["end_line"]
        actual_last_idx = end - 1  # last index used in lines[start:end]
        print(f"SECTION: {section['title']} — {len(section_text)} characters | start_line={start} end_line(stored)={end} llm_end_line={llm_end} actual_last_idx={actual_last_idx} off_by_one={'YES' if llm_end != end else 'NO (clamped or exact)'}")
        segments.append({
            "title": section["title"],
            "type": section["type"],
            "start_line": start,
            "end_line": end,
            "text": section_text,
        })

    return segments


def generate_faqs_for_section(title, section_text, custom_context="", images=None):
    """
    Generates FAQs for a single section.

    images: optional list of dicts with {"file_path": str} pointing to saved image files.
    Images are included as base64 content blocks before the text prompt.
    Unsupported image formats and unreadable files are silently skipped.
    """
    if images is None:
        images = []

    custom_context_block = f"\nAdditional context:\n{custom_context}\n" if custom_context else ""

    faq_prompt = FAQ_FOR_SECTION_PROMPT.format(
        title=title,
        custom_context_block=custom_context_block,
        image_instruction=IMAGE_INSTRUCTION if images else "",
        section_text=section_text,
    )

    content = []
    for img in images:
        ext = img["file_path"].rsplit(".", 1)[-1].lower() if "." in img["file_path"] else ""
        media_type = _EXT_TO_MEDIA_TYPE.get(ext)
        if not media_type:
            continue
        try:
            with open(img["file_path"], "rb") as f:
                img_data = base64.standard_b64encode(f.read()).decode("utf-8")
        except Exception:
            continue
        content.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": media_type,
                "data": img_data,
            },
        })
    content.append({"type": "text", "text": faq_prompt})

    # Raised from 8192 (Haiku-tuned, already raised once for a real truncation) —
    # Opus writes longer, more thorough answers per FAQ pair; at 25 FAQs the margin
    # at 8192 is thin on large sections. 16384 gives real headroom for outliers.
    faq_response = client.messages.create(
        model="claude-sonnet-5",
        max_tokens=16384,
        messages=[{"role": "user", "content": content}]
    )
    # Return [] on parse failure rather than propagating — one bad section should not
    # abort FAQ generation for all other sections in the same Generate request.
    try:
        return _parse_json_response(_extract_text(faq_response))["faqs"]
    except Exception as e:
        raw = _extract_text(faq_response)
        print(f"[generate_faqs_for_section] JSON parse failed for section '{title}' ({e}); "
              f"response length={len(raw)}, tail={raw[-200:]!r}")
        return []


MANUAL_SUMMARY_PROMPT = """You are helping build an AI lab assistant chatbot for university labs.

You have been given the full text of an equipment or software manual. Write a detailed plain-text
summary (aim for 400-800 words) covering:

1. What this manual describes — the type of equipment or software (e.g. HPLC instrument,
   spectrophotometer, data-analysis software, balance, centrifuge) and its name/model if stated.
2. The scope of the manual — what aspects it covers (e.g. sample preparation, instrument startup
   and shutdown, calibration, data acquisition, data export, troubleshooting, maintenance, safety).
3. What kinds of questions a student actively using this equipment during a lab session could find
   answered here — be specific about the tasks, settings, and problems the manual addresses.

Write in plain prose. Do not use bullet points or headers. Do not pad with generic statements —
focus on what is specifically described in this manual.

Manual text:
{manual_text}
"""

LAB_CONTEXT_PROMPT = """You are helping build an AI lab assistant chatbot for university labs.

You have been given the sections of a lab script. Your task is to analyse each section and identify what equipment/instrument knowledge would be genuinely useful to a student actively performing that specific lab procedure — not generic documentation, but knowledge that would help them in the moment.
{manual_summaries_block}
For each section return:
- equipment_context: 1-3 sentences describing what equipment-related knowledge is relevant to a student doing this specific procedure
- likely_questions: a list of specific questions a student might ask about equipment or instruments while performing this section (use these as a non-limiting starting point — the downstream step will find additional relevant content too)

Return ONLY valid JSON, no other text:
{{
  "sections": [
    {{"section_id": 0, "equipment_context": "string", "likely_questions": ["string"]}}
  ]
}}

Lab sections:
{sections_json}
"""

MANUAL_QA_TEXT_PROMPT = """You are building the knowledge base for an AI lab assistant that answers students' equipment and instrument questions in real time during a lab session.

These Q&A pairs are retrieved by embedding similarity search against real student questions. Generate
questions that a person would actually ask — not formal document excerpts or documentation summaries.

You have been given:
1. A per-section analysis of what equipment knowledge is relevant to each lab section, including
   hypothesized student questions as a starting point
2. The full text of an equipment manual

Your task: generate Q&A pairs from the manual text, scoped per lab section by section_id. For each section:
- Try to answer its hypothesized questions where the manual genuinely supports them
- Actively scan the manual for any other equipment content relevant to a student doing that specific
  section — do not limit yourself to the hypothesized questions
- Only generate pairs where the manual actually contains the information — do not invent or paraphrase
  beyond what the manual says
- Do NOT produce generic documentation summaries; every pair must be something a student would
  realistically ask mid-experiment

Phrasing rules (apply to both questions and answers):
- Phrase each question the way a person would naturally ask it — clear, direct, and grammatically
  complete. Not a formal document-style restatement, but not deliberately casual either.
- Name subjects explicitly. Do not use vague pronouns ("it," "that," "those," "them") to refer to
  something not named in the same sentence — this applies to questions and answers equally.
  Bad: "What are those?" / "How do I use it?"
  Good: "What are the integration parameters?" / "How do I use the ChemStation autosampler?"
- Do not open questions with narrative preambles or quote the manual verbatim.
  Bad: "Looking at the diagram, what does the pump do?"
  Good: "What does the HPLC pump do in the system flow?"
  Referencing a procedure or setting in plain words is fine — quoting it with quotation marks is not.
- Do not use contrasting language ("but," "however") to set up a contrast between two identical facts.

Return ONLY valid JSON, no other text:
{{
  "generated_pairs": [
    {{"section_id": 0, "question": "string", "answer": "string"}}
  ]
}}

Per-section analysis:
{step_a_json}

Equipment manual text:
{manual_text}
"""

MANUAL_QA_IMAGES_PROMPT = """You are building the knowledge base for an AI lab assistant that answers students' equipment and instrument questions in real time during a lab session.

The images above are extracted from an equipment manual. You have also been given a per-section analysis of what equipment knowledge is relevant to each lab section.

For each image, identify whether it contains information that would help a student performing one of the lab sections — for example: labeled instrument controls or settings, physical layout diagrams, numbered procedure steps shown visually, readings or values visible only in the image. Generate Q&A pairs based on what is visible in the images, scoped to the most relevant section by section_id.

Only generate pairs where the answer is visible in the images — do not use general knowledge.

Phrasing rules (apply to both questions and answers):
- Phrase each question the way a person would naturally ask it — clear, direct, and grammatically
  complete. Not a formal document-style restatement, but not deliberately casual either.
- Name subjects explicitly. Do not use vague pronouns ("it," "that," "those," "them") to refer to
  something not named in the same sentence — this applies to questions and answers equally.
  Bad: "What are those?" / "How do I use it?"
  Good: "What are the integration parameters?" / "How do I use the ChemStation autosampler?"
- Do not open questions with narrative preambles or quote the manual verbatim.
  Bad: "Looking at the diagram, what does the pump do?"
  Good: "What does the HPLC pump do in the system flow?"
  Referencing a procedure or setting in plain words is fine — quoting it with quotation marks is not.
- Do not use contrasting language ("but," "however") to set up a contrast between two identical facts.

Return ONLY valid JSON, no other text:
{{
  "generated_pairs": [
    {{"section_id": 0, "question": "string", "answer": "string"}}
  ]
}}

Per-section analysis:
{step_a_json}
"""


def generate_manual_summary(manual_text):
    """
    Generates a plain-text scope summary for an equipment manual document.
    Describes the equipment/software type, name, topics covered, and what student
    questions it can answer. Intended to be called once and cached on Document.manual_summary.
    """
    approx_words = len(manual_text.split())
    print(f"[equipment: manual summary] generating (~{approx_words} words input)")
    prompt = MANUAL_SUMMARY_PROMPT.format(manual_text=manual_text)
    response = client.messages.create(
        model="claude-sonnet-5",
        max_tokens=2048,
        messages=[{"role": "user", "content": prompt}],
    )
    return _extract_text(response).strip()


def generate_lab_context(section_records, manual_summaries=None):
    """
    Equipment-manual generation, lab context generation: given the lab script sections
    (already created by lab-script generation), ask the LLM what equipment knowledge would
    be relevant per section and what questions a student might ask.

    manual_summaries: optional list of plain-text scope summaries for each uploaded
    equipment manual. When provided, the prompt uses them to ground hypothesized
    questions in what the available manuals can actually answer.

    Returns the parsed step-A dict:
      {"sections": [{"section_id": N, "equipment_context": "...", "likely_questions": [...]}]}
    """
    sections_data = [
        {"section_id": section.id, "title": seg["title"], "text": seg["text"]}
        for section, seg in section_records
    ]
    sections_json = json.dumps(sections_data, indent=2)
    approx_words = sum(len(seg["text"].split()) for _, seg in section_records)
    print(f"[equipment: lab context] {len(section_records)} sections, ~{approx_words} words total in prompt")

    if manual_summaries:
        summaries_text = "\n\n".join(
            f"Manual {i + 1}:\n{summary}"
            for i, summary in enumerate(manual_summaries)
        )
        manual_summaries_block = (
            f"\nThe following equipment manual(s) are available for this lab set. "
            f"Use their scope summaries to ground your likely_questions — prefer questions "
            f"that these manuals can actually answer rather than generic equipment knowledge:\n\n"
            f"{summaries_text}\n"
        )
    else:
        manual_summaries_block = ""

    prompt = LAB_CONTEXT_PROMPT.format(
        sections_json=sections_json,
        manual_summaries_block=manual_summaries_block,
    )
    response = client.messages.create(
        model="claude-sonnet-5",
        # Output scales per section (equipment_context + likely_questions list), so
        # 2048 is too tight for documents with many sections. 4096 gives real headroom
        # at 5-7 sections without over-allocating for a fixed-shape response object.
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )
    # Return a safe empty structure on failure rather than propagating — a parse
    # failure here would abort the entire Generate request for all sections.
    try:
        parsed_output = _parse_json_response(_extract_text(response))
        print(f"[equipment: lab context output]\n{json.dumps(parsed_output, indent=2)}")
        return parsed_output
    except Exception as e:
        raw = _extract_text(response)
        print(f"[equipment: lab context] JSON parse failed ({len(section_records)} sections, {e}); "
              f"response length={len(raw)}, tail={raw[-200:]!r}")
        return {"sections": []}


def generate_manual_qa_text(manual_text, step_a_output):
    """
    Equipment-manual generation, manual QA text generation: given the full manual text
    and lab context output, generate Q&A pairs from the manual scoped per section.
    Returns a list of {"section_id": N, "question": "...", "answer": "..."} dicts.
    """
    approx_words = len(manual_text.split())
    print(f"[equipment: manual QA text] manual ~{approx_words} words (~{approx_words * 4 // 3} tokens est.)")
    if approx_words * 4 // 3 > 150_000:
        print(f"[equipment: manual QA text] WARNING: manual may be approaching context limit")

    step_a_json = json.dumps(step_a_output, indent=2)
    prompt = MANUAL_QA_TEXT_PROMPT.format(step_a_json=step_a_json, manual_text=manual_text)
    response = client.messages.create(
        model="claude-sonnet-5",
        # Lowered to 16384 to stay under the SDK's non-streaming threshold (requests
        # with high max_tokens trigger "Streaming is required" before they start).
        # Sonnet output is more concise than Opus — may be sufficient without truncation,
        # but needs to be tested on the ChemStation manual.
        max_tokens=16384,
        messages=[{"role": "user", "content": prompt}],
    )
    try:
        return _parse_json_response(_extract_text(response)).get("generated_pairs", [])
    except Exception as e:
        raw = _extract_text(response)
        print(f"[equipment: manual QA text] JSON parse failed ({e}); "
              f"response length={len(raw)}, tail={raw[-200:]!r}")
        return []


def generate_manual_qa_images(manual_images, step_a_output):
    """
    Equipment-manual generation, manual QA image generation: separate call for the
    manual's extracted images.
    Only called when PROCESS_MANUAL_IMAGES = True.
    manual_images: list of {"file_path": str} dicts.
    Returns a list of {"section_id": N, "question": "...", "answer": "..."} dicts.
    """
    step_a_json = json.dumps(step_a_output, indent=2)
    prompt_text = MANUAL_QA_IMAGES_PROMPT.format(step_a_json=step_a_json)

    content = []
    loaded = 0
    for img in manual_images:
        ext = img["file_path"].rsplit(".", 1)[-1].lower() if "." in img["file_path"] else ""
        media_type = _EXT_TO_MEDIA_TYPE.get(ext)
        if not media_type:
            continue
        try:
            with open(img["file_path"], "rb") as f:
                img_data = base64.standard_b64encode(f.read()).decode("utf-8")
        except Exception:
            continue
        content.append({
            "type": "image",
            "source": {"type": "base64", "media_type": media_type, "data": img_data},
        })
        loaded += 1
    content.append({"type": "text", "text": prompt_text})
    print(f"[equipment: manual QA images] {loaded} images included in call")

    response = client.messages.create(
        model="claude-opus-5",
        max_tokens=8192,
        messages=[{"role": "user", "content": content}],
    )
    try:
        return _parse_json_response(_extract_text(response)).get("generated_pairs", [])
    except Exception as e:
        raw = _extract_text(response)
        print(f"[equipment: manual QA images] JSON parse failed ({e}); "
              f"response length={len(raw)}, tail={raw[-200:]!r}")
        return []
