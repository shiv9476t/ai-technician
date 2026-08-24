# services/faq_generation.py
import os
import json
import anthropic
from dotenv import load_dotenv

load_dotenv()
client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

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
Generate as many well-grounded, genuinely useful frequently asked questions as this content supports
(roughly 10-25, but prioritize relevance and quality over hitting a specific number — do not invent
filler questions). Answers must be clear, accurate, and based only on the text below.

Return ONLY valid JSON, no other text:
{{
  "faqs": [
    {{"question": "string", "answer": "string"}}
  ]
}}

Section text:
{section_text}
"""

def _parse_json_response(raw_text):
    raw_text = raw_text.strip()
    if raw_text.startswith("```"):
        raw_text = raw_text.split("\n", 1)[1]
        raw_text = raw_text.rsplit("```", 1)[0]
    return json.loads(raw_text.strip())

def generate_faqs(document_text, custom_context=""):
    lines = document_text.split("\n")
    numbered_text = "\n".join(f"{i}: {line}" for i, line in enumerate(lines))

    segment_prompt = SEGMENT_ONLY_PROMPT.format(numbered_text=numbered_text)
    segment_response = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=2048,
        messages=[{"role": "user", "content": segment_prompt}]
    )
    raw_segments = _parse_json_response(segment_response.content[0].text)["sections"]

    segments_with_text = []
    for section in raw_segments:
        start = max(0, section["start_line"])
        end = min(len(lines), section["end_line"])
        section_text = "\n".join(lines[start:end]).strip()
        segments_with_text.append({
            "title": section["title"],
            "type": section["type"],
            "text": section_text
        })

    for s in segments_with_text:
        print(f"SECTION: {s['title']} — {len(s['text'])} characters")

    custom_context_block = f"\nAdditional context:\n{custom_context}\n" if custom_context else ""

    result_sections = []
    for section in segments_with_text:
        faq_prompt = FAQ_FOR_SECTION_PROMPT.format(
            title=section["title"],
            custom_context_block=custom_context_block,
            section_text=section["text"]
        )
        faq_response = client.messages.create(
            model="claude-haiku-4-5",
            max_tokens=4096,
            messages=[{"role": "user", "content": faq_prompt}]
        )
        faqs = _parse_json_response(faq_response.content[0].text)["faqs"]

        result_sections.append({
            "title": section["title"],
            "type": section["type"],
            "faqs": faqs
        })

    return {"sections": result_sections}