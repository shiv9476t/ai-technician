# Extracts text and images from uploaded documents for the caller to persist:
# Document.extracted_text holds the full text; DocumentImage rows hold each image's
# bytes and, critically, a line_position — the line number in that text where the
# image appears.
#
# line_position exists because FAQ generation is section-scoped: once a document's
# text is segmented into sections, each section's generation call only receives the
# images whose line_position falls within that section's line range. Without a
# line_position recorded at extraction time, there would be nothing to match images
# against sections later.
#
# Recording line_position requires solving a format difference: PDFs have no native
# concept of "line," only pages, so extract_text_and_metadata builds a position_map
# that records which line range each page occupies in the extracted text. The caller
# (app.py) uses that map at upload time to convert each image's page number into a
# document-local line_position stored on DocumentImage. At Generate time, a per-
# document line offset is added to produce the combined-document absolute position
# used for section assignment. DOCX paragraphs already correspond directly to lines,
# so no map is needed — extract_images_docx returns para_idx, which the caller
# stores as line_position directly.
#
# Known limitation: every image on a given PDF page is assigned that page's start
# line as its line_position, so if a page's content spans two sections, all images
# on that page are assigned to the earlier section regardless of where on the page
# they physically appear. This is an accepted limitation of the page-granularity
# approach — DOCX does not have this issue since para_idx gives exact position.

import hashlib

import fitz  # PyMuPDF
from docx import Document as DocxDocument

_SUPPORTED_IMAGE_EXTS = {"jpeg", "jpg", "png", "gif", "webp"}


def extract_text_and_metadata(file_path):
    """
    Extracts a document's full text content and, for PDFs, builds a position map
    recording which line range each page occupies in the combined text — needed
    later so the caller can determine which page (and therefore which section of
    the lab script) an extracted image belongs to.

    Returns (text, page_count, position_map).

    PDF position_map: {"type": "pdf", "pages": {page_num: (start_line, end_line)}}
    DOCX position_map: {"type": "docx"}  (para_index == line_index implicitly)
    page_count is None for DOCX.
    position_map is a lookup table for the caller — see module comment.
    """
    if file_path.endswith(".pdf"):
        all_lines = []
        page_map = {}
        doc = fitz.open(file_path)
        try:
            page_count = len(doc)
            for page_num in range(page_count):
                page_text = doc[page_num].get_text()
                page_lines = page_text.split("\n")
                start = len(all_lines)
                all_lines.extend(page_lines)
                page_map[page_num] = (start, len(all_lines) - 1)
        finally:
            doc.close()
        return "\n".join(all_lines), page_count, {"type": "pdf", "pages": page_map}

    elif file_path.endswith(".docx"):
        doc = DocxDocument(file_path)
        text = "\n".join(p.text for p in doc.paragraphs)
        return text, None, {"type": "docx"}

    else:
        raise ValueError("Unsupported file type")


_MIN_IMAGE_BYTES = 1024   # skip decorative fills under 1 KB
_MIN_IMAGE_DIM   = 20    # skip images narrower or shorter than 20 px in either dimension


def extract_images_pdf(file_path):
    """
    Extracts embedded images from a PDF, deduplicating repeated images and filtering
    out ones too small to be meaningful content. Documents frequently embed the same
    decorative image (rules, backgrounds, shading) hundreds of times across pages, so
    deduplication is essential to avoid sending the same image to Claude repeatedly.

    Returns a list of dicts: {data: bytes, ext: str, page_num: int}.
    Only returns images with Claude-supported formats (jpeg, png, gif, webp).

    Deduplicates across the whole document (not just per-page) using xref first,
    then a content hash as a fallback for different xrefs with identical bytes.
    Skips images that are trivially small (decorative fills, table shading, etc.)
    based on byte size and pixel dimensions.
    """
    images = []
    doc = fitz.open(file_path)
    try:
        seen_xrefs = set()    # deduplicate by PDF object reference across all pages
        seen_hashes = set()   # deduplicate by content for edge cases (different xref, same bytes)
        for page_num in range(len(doc)):
            page = doc[page_num]
            for img_info in page.get_images():
                xref = img_info[0]
                if xref in seen_xrefs:
                    continue
                seen_xrefs.add(xref)
                try:
                    img_dict = doc.extract_image(xref)
                except Exception:
                    continue
                ext = img_dict.get("ext", "").lower()
                if ext not in _SUPPORTED_IMAGE_EXTS:
                    continue
                img_bytes = img_dict["image"]
                if len(img_bytes) < _MIN_IMAGE_BYTES:
                    continue
                if img_dict.get("width", 0) < _MIN_IMAGE_DIM or img_dict.get("height", 0) < _MIN_IMAGE_DIM:
                    continue
                content_hash = hashlib.md5(img_bytes).digest()
                if content_hash in seen_hashes:
                    continue
                seen_hashes.add(content_hash)
                images.append({
                    "data": img_bytes,
                    "ext": ext,
                    "page_num": page_num,
                })
    finally:
        doc.close()
    return images


def extract_images_docx(file_path):
    """
    Extracts images embedded in a Word document, associating each image with the
    paragraph index it appears in. Because para_idx corresponds directly to a line
    number in the extracted text, no position-map lookup is needed — the caller
    can use para_idx as line_position directly.

    Returns a list of dicts: {data: bytes, ext: str, para_idx: int}.
    para_idx == line_index in the extracted text (each paragraph becomes one line).
    Only returns images with Claude-supported formats.
    """
    doc = DocxDocument(file_path)

    # Build map: rel_id → (image_bytes, ext) for all image relationships
    image_parts = {}
    for rel_id, rel in doc.part.rels.items():
        if "image" not in rel.reltype.lower():
            continue
        try:
            part = doc.part.related_parts[rel_id]
            ext = part.partname.rsplit(".", 1)[-1].lower() if "." in part.partname else "png"
            if ext not in _SUPPORTED_IMAGE_EXTS:
                continue
            image_parts[rel_id] = (part.blob, ext)
        except Exception:
            continue

    images = []
    for para_idx, para in enumerate(doc.paragraphs):
        embed_ids = para._element.xpath(".//a:blip/@r:embed")
        seen_in_para = set()
        for embed_id in embed_ids:
            if embed_id in seen_in_para or embed_id not in image_parts:
                continue
            seen_in_para.add(embed_id)
            img_bytes, ext = image_parts[embed_id]
            images.append({
                "data": img_bytes,
                "ext": ext,
                "para_idx": para_idx,
            })

    return images
