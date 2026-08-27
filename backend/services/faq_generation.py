# services/faq_generation.py
import os
import json
import base64
import anthropic
from dotenv import load_dotenv

load_dotenv()
client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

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

Your job is to generate the FAQs a student would realistically ask a technician DURING the lab itself
— things like: what to do next in a procedure, how to use or troubleshoot equipment, what a measurement
or result means, safety concerns, or what happens if something goes wrong mid-experiment.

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
        model="claude-haiku-4-5",
        max_tokens=2048,
        messages=[{"role": "user", "content": segment_prompt}]
    )
    raw_segments = _parse_json_response(segment_response.content[0].text)["sections"]

    segments = []
    for section in raw_segments:
        start = max(0, section["start_line"])
        end = min(len(lines), section["end_line"])
        section_text = "\n".join(lines[start:end]).strip()
        print(f"SECTION: {section['title']} — {len(section_text)} characters")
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

    faq_response = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=4096,
        messages=[{"role": "user", "content": content}]
    )
    return _parse_json_response(faq_response.content[0].text)["faqs"]
