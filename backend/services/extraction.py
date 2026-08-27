import pdfplumber
import fitz  # PyMuPDF
from docx import Document as DocxDocument

_SUPPORTED_IMAGE_EXTS = {"jpeg", "jpg", "png", "gif", "webp"}


def extract_text_and_metadata(file_path):
    """
    Returns (text, page_count, position_map).

    PDF position_map: {"type": "pdf", "pages": {page_num: (start_line, end_line)}}
    DOCX position_map: {"type": "docx"}  (para_index == line_index implicitly)
    page_count is None for DOCX.
    """
    if file_path.endswith(".pdf"):
        all_lines = []
        page_map = {}
        with pdfplumber.open(file_path) as pdf:
            page_count = len(pdf.pages)
            for page_num, page in enumerate(pdf.pages):
                page_text = page.extract_text() or ""
                page_lines = page_text.split("\n")
                start = len(all_lines)
                all_lines.extend(page_lines)
                page_map[page_num] = (start, len(all_lines) - 1)
        return "\n".join(all_lines), page_count, {"type": "pdf", "pages": page_map}

    elif file_path.endswith(".docx"):
        doc = DocxDocument(file_path)
        text = "\n".join(p.text for p in doc.paragraphs)
        return text, None, {"type": "docx"}

    else:
        raise ValueError("Unsupported file type")


def extract_images_pdf(file_path):
    """
    Returns a list of dicts: {data: bytes, ext: str, page_num: int}.
    Only returns images with Claude-supported formats (jpeg, png, gif, webp).
    Deduplicates by xref within each page to avoid extracting the same image resource twice.
    """
    images = []
    doc = fitz.open(file_path)
    try:
        for page_num in range(len(doc)):
            page = doc[page_num]
            seen_xrefs = set()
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
                images.append({
                    "data": img_dict["image"],
                    "ext": ext,
                    "page_num": page_num,
                })
    finally:
        doc.close()
    return images


def extract_images_docx(file_path):
    """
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
