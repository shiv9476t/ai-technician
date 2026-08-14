# services/faq_generation.py
import os
import json
import anthropic
from dotenv import load_dotenv

load_dotenv()
client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

SEGMENTATION_PROMPT = """You are analyzing a university lab manual to prepare it for a student FAQ system.

Given the full text of the manual below, do two things:

1. Split the document into logical sections:
   - One "general" section for content that applies across all labs (e.g. introduction, health & safety, appendices, equipment guides)
   - One "session" section per distinct lab session found in the document (e.g. "Session 1", "Session 2")

2. For each section, generate 5-10 frequently asked questions a student might have, with clear, accurate answers based only on the provided text. Do not invent information not present in the text.

Return ONLY valid JSON in this exact structure, with no other text before or after:

{{
  "sections": [
    {{
      "title": "string",
      "type": "general" or "session",
      "faqs": [
        {{"question": "string", "answer": "string"}}
      ]
    }}
  ]
}}

Document text:
{document_text}
"""

def generate_faqs(document_text):
    prompt = SEGMENTATION_PROMPT.format(document_text=document_text)
    response = client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=8192,  # increased from 4096 — full document generates more FAQs than the previous limit allowed
        messages=[{"role": "user", "content": prompt}]
    )
    raw_text = response.content[0].text.strip()

    # Strip markdown code fences if present
    if raw_text.startswith("```"):
        raw_text = raw_text.split("\n", 1)[1]  # remove first line (```json)
        raw_text = raw_text.rsplit("```", 1)[0]  # remove trailing ```

    return json.loads(raw_text.strip())