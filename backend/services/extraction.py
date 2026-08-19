import pdfplumber
from docx import Document as DocxDocument

def extract_text(file_path):
    """Returns (text, page_count). page_count is None for non-PDF files."""
    if file_path.endswith(".pdf"):
        text = ""
        with pdfplumber.open(file_path) as pdf:
            page_count = len(pdf.pages)
            for page in pdf.pages:
                text += page.extract_text() or ""
        return text, page_count

    elif file_path.endswith(".docx"):
        doc = DocxDocument(file_path)
        return "\n".join(p.text for p in doc.paragraphs), None

    else:
        raise ValueError("Unsupported file type")