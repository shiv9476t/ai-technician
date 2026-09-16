# app.py — Flask application: all routes and database/ChromaDB orchestration.
#
# This is the only file in the codebase with side effects on persistent state. The service
# files (extraction.py, faq_generation.py, embedding.py, self_improvement.py,
# tiered_query.py, spelling.py) are pure logic — no database writes, no HTTP concerns.
# This file sequences their results, commits to SQLite and ChromaDB, and returns HTTP
# responses.
from flask import Flask, request
from datetime import datetime
from flask_cors import CORS
from services.extraction import extract_text_and_metadata, extract_images_pdf, extract_images_docx
import os
import threading
from services.faq_generation import (
    segment_document, generate_faqs_for_section,
    generate_lab_context, generate_manual_summary, generate_manual_qa_text, generate_manual_qa_images,
    PROCESS_MANUAL_IMAGES,
)
from services.embedding import embed_qa_pairs, upsert_single_qa, delete_single_qa, chroma_client
from services.tiered_query import answer_question_tiered
from services.self_improvement import run_self_improvement, _self_improvement_progress
from database import db, FAQSet, Document, Section, QAPair, UnansweredQuestion, Conversation, Message, DocumentImage

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
IMAGES_FOLDER = "extracted_images"
os.makedirs(IMAGES_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///app.db"
db.init_app(app)
CORS(app, origins=[
    "http://localhost:5173"
])

with app.app_context():
    db.create_all()

@app.route("/health")
def health():
    return {"status": "ok"}

@app.route("/faq_sets", methods=["POST"])
def create_faq_set():
    """Creates a new FAQ Set record and returns its id, name, and initial stage."""
    data = request.get_json()
    name = data["name"]

    faq_set = FAQSet(name=name)
    db.session.add(faq_set)
    db.session.commit()

    return {"id": faq_set.id, "name": faq_set.name, "stage": faq_set.stage}

@app.route("/faq_sets", methods=["GET"])
def list_faq_sets():
    """Returns all FAQ Sets."""
    faq_sets = db.session.query(FAQSet).all()
    return [{"id": f.id, "name": f.name, "stage": f.stage} for f in faq_sets]

@app.route("/faq_sets/<int:faq_set_id>", methods=["DELETE"])
def delete_faq_set(faq_set_id):
    """Hard-deletes a FAQ Set and all associated data: sections, QA pairs, documents,
    document images (files on disk), conversations, messages, unanswered questions, and
    the ChromaDB collection. Blocked while self-improvement is in progress.
    """
    faq_set = db.session.get(FAQSet, faq_set_id)
    if faq_set is None:
        return {"error": "FAQ set not found"}, 404
    if faq_set.self_improvement_in_progress:
        return {"error": "Self-improvement in progress, please try again shortly"}, 409

    sections = db.session.query(Section).filter_by(faq_set_id=faq_set_id).all()
    for section in sections:
        db.session.query(QAPair).filter_by(section_id=section.id).delete()
    db.session.query(Section).filter_by(faq_set_id=faq_set_id).delete()

    documents = db.session.query(Document).filter_by(faq_set_id=faq_set_id).all()
    for doc in documents:
        for img in db.session.query(DocumentImage).filter_by(document_id=doc.id).all():
            try:
                if os.path.exists(img.file_path):
                    os.remove(img.file_path)
            except Exception:
                pass
        db.session.query(DocumentImage).filter_by(document_id=doc.id).delete()
        try:
            if os.path.exists(doc.file_path):
                os.remove(doc.file_path)
        except Exception:
            pass
    db.session.query(Document).filter_by(faq_set_id=faq_set_id).delete()

    db.session.query(UnansweredQuestion).filter_by(faq_set_id=faq_set_id).delete()

    conversation_ids = [
        c.id for c in db.session.query(Conversation).filter_by(faq_set_id=faq_set_id).all()
    ]
    if conversation_ids:
        db.session.query(Message).filter(Message.conversation_id.in_(conversation_ids)).delete(synchronize_session=False)
    db.session.query(Conversation).filter_by(faq_set_id=faq_set_id).delete()

    try:
        chroma_client.delete_collection(name=f"faq_set_{faq_set_id}")
    except Exception:
        pass

    db.session.delete(faq_set)
    db.session.commit()
    return {"status": "deleted"}

@app.route("/faq_sets/<int:faq_set_id>", methods=["GET"])
def get_faq_set(faq_set_id):
    faq_set = db.session.get(FAQSet, faq_set_id)
    if faq_set is None:
        return {"error": "FAQ set not found"}, 404
    return {"id": faq_set.id, "name": faq_set.name, "stage": faq_set.stage}

@app.route("/faq_sets/<int:faq_set_id>/documents", methods=["POST"])
def upload_document(faq_set_id):
    """Accepts a file upload (PDF or DOCX), extracts its text and images, and persists
    a Document record with one DocumentImage row per extracted image. Each image's
    line_position is derived from its location in the document for later section
    assignment during Generate. Role defaults to 'lab_script'.
    """
    file = request.files["file"]

    save_path = os.path.join(UPLOAD_FOLDER, file.filename)
    file.save(save_path)

    try:
        extracted, page_count, position_map = extract_text_and_metadata(save_path)
    except ValueError:
        os.remove(save_path)
        return {"error": "Unsupported file type"}, 400
    word_count = len(extracted.split())

    role = request.form.get("role", "lab_script")

    new_doc = Document(
        faq_set_id=faq_set_id,
        filename=file.filename,
        file_path=save_path,
        extracted_text=extracted,
        role=role,
    )
    db.session.add(new_doc)
    db.session.flush()  # need new_doc.id for the image directory

    # Extract images and save to extracted_images/<doc_id>/
    img_save_dir = os.path.join(IMAGES_FOLDER, str(new_doc.id))
    os.makedirs(img_save_dir, exist_ok=True)

    if save_path.endswith(".pdf"):
        print(f"[upload] {file.filename}: extracting images (PDF)")
        raw_images = extract_images_pdf(save_path)
        print(f"[upload] {file.filename}: {len(raw_images)} image(s) found")
        for i, img in enumerate(raw_images):
            line_pos = position_map["pages"].get(img["page_num"], (0, 0))[0]
            img_path = os.path.join(img_save_dir, f"image_{i}.{img['ext']}")
            with open(img_path, "wb") as f:
                f.write(img["data"])
            print(f"[upload]   saved {img_path} (page={img['page_num']}, line_pos={line_pos})")
            db.session.add(DocumentImage(
                document_id=new_doc.id,
                file_path=img_path,
                line_position=line_pos,
            ))
    elif save_path.endswith(".docx"):
        print(f"[upload] {file.filename}: extracting images (DOCX)")
        raw_images = extract_images_docx(save_path)
        print(f"[upload] {file.filename}: {len(raw_images)} image(s) found")
        for i, img in enumerate(raw_images):
            img_path = os.path.join(img_save_dir, f"image_{i}.{img['ext']}")
            with open(img_path, "wb") as f:
                f.write(img["data"])
            print(f"[upload]   saved {img_path} (para_idx={img['para_idx']})")
            db.session.add(DocumentImage(
                document_id=new_doc.id,
                file_path=img_path,
                line_position=img["para_idx"],
            ))

    db.session.commit()

    return {
        "id": new_doc.id,
        "filename": new_doc.filename,
        "faq_set_id": new_doc.faq_set_id,
        "word_count": word_count,
        "page_count": page_count,
        "role": new_doc.role,
    }

@app.route("/documents/<int:document_id>", methods=["PATCH"])
def update_document(document_id):
    """Updates a document's role (lab_script or equipment_manual)."""
    doc = db.session.get(Document, document_id)
    if doc is None:
        return {"error": "Not found"}, 404
    data = request.get_json()
    if "role" in data:
        doc.role = data["role"]
    db.session.commit()
    return {"id": doc.id, "role": doc.role}

@app.route("/documents/<int:document_id>", methods=["DELETE"])
def delete_document(document_id):
    """Deletes a document record and its extracted image files from both disk and DB."""
    doc = db.session.get(Document, document_id)
    if doc is None:
        return {"error": "Not found"}, 404

    for img in db.session.query(DocumentImage).filter_by(document_id=document_id).all():
        try:
            if os.path.exists(img.file_path):
                os.remove(img.file_path)
        except Exception:
            pass
    db.session.query(DocumentImage).filter_by(document_id=document_id).delete()

    try:
        if os.path.exists(doc.file_path):
            os.remove(doc.file_path)
    except Exception:
        pass

    db.session.delete(doc)
    db.session.commit()
    return {"status": "deleted"}

@app.route("/faq_sets/<int:faq_set_id>/generate", methods=["POST"])
def generate_faq_set_faqs(faq_set_id):
    """Segments all lab-script documents, generates Q&A pairs per section, then
    optionally generates equipment-manual Q&A if manual documents exist. All results
    are committed to SQLite; ChromaDB is untouched here — embed_faq_set handles that
    at the Review→Testing transition.

    Known limitation — double-trigger risk: no guard prevents this route from being
    called twice on the same FAQ Set (e.g. page refresh mid-generate or a frontend
    re-trigger). A second call creates duplicate Section and QAPair rows without
    detecting or removing the first set. Only the frontend prevents duplicate calls —
    a refresh at the wrong moment silently duplicates all generated content.
    """
    # Lab-script generation: lab-script documents only — equipment manuals are
    # excluded from segmentation and FAQ generation entirely.
    documents = (
        db.session.query(Document)
        .filter_by(faq_set_id=faq_set_id)
        .filter(Document.role == "lab_script")
        .all()
    )

    # Build combined text, tracking each document's starting line offset within it.
    # "\n\n".join produces one empty line between documents, so the next document starts
    # at: previous_offset + len(doc_lines) + 1 (the +1 is that empty separator line).
    combined_parts = []
    doc_line_offsets = {}
    current_line = 0
    for i, doc in enumerate(documents):
        doc_line_offsets[doc.id] = current_line
        doc_lines = doc.extracted_text.split("\n")
        combined_parts.append(doc.extracted_text)
        current_line += len(doc_lines)
        if i < len(documents) - 1:
            current_line += 1  # the empty line produced by the "\n\n" join separator
    combined_text = "\n\n".join(combined_parts)
    combined_line_count = len(combined_text.split("\n"))
    print(f"[DIAG] combined_text total lines: {combined_line_count}")

    data = request.get_json(silent=True) or {}
    custom_context = data.get("custom_context", "")

    # Step 1: segment the combined document text
    segments = segment_document(combined_text)

    # Step 2: fetch all DocumentImage records for this faq_set's documents
    doc_ids = [doc.id for doc in documents]
    all_images = (
        db.session.query(DocumentImage)
        .filter(DocumentImage.document_id.in_(doc_ids))
        .all()
    )

    # Adjust each image's document-local line_position by its document's offset
    images_with_combined_pos = [
        (img, doc_line_offsets.get(img.document_id, 0) + img.line_position)
        for img in all_images
    ]

    # Step 3: create Section records with start_line/end_line stored
    section_records = []
    for seg in segments:
        section = Section(
            faq_set_id=faq_set_id,
            title=seg["title"],
            type=seg["type"],
            start_line=seg["start_line"],
            end_line=seg["end_line"],
        )
        db.session.add(section)
        section_records.append((section, seg))

    db.session.flush()  # populate section.id for all new sections

    # Step 4: assign each image to its section.
    # Falls within a section's range → that section.
    # Falls in a gap between sections or after the last → nearest preceding section.
    # Falls before all sections (e.g. cover graphic) → section_id remains None.
    for img, combined_pos in images_with_combined_pos:
        assigned = None
        for section, seg in section_records:
            if seg["start_line"] <= combined_pos <= seg["end_line"]:
                assigned = section
                break
        if assigned is None:
            preceding = [
                (s, sg) for s, sg in section_records if sg["end_line"] < combined_pos
            ]
            if preceding:
                assigned = max(preceding, key=lambda x: x[1]["end_line"])[0]
        img.section_id = assigned.id if assigned else None

    db.session.flush()

    unassigned_count = sum(1 for img, _ in images_with_combined_pos if img.section_id is None)
    print(f"[DIAG] Images unassigned (before all sections / no preceding section): {unassigned_count}")

    # Step 5: generate FAQs per section, passing its assigned images
    section_count = 0
    for section, seg in section_records:
        section_images = [
            {"file_path": img.file_path}
            for img, _ in images_with_combined_pos
            if img.section_id == section.id
        ]
        print(
            f"[DIAG] Section '{seg['title']}' | start={seg['start_line']} end={seg['end_line']} "
            f"| images={len(section_images)} "
            f"| covers_doc_end={'YES' if seg['end_line'] >= combined_line_count - 1 else 'NO'}"
        )
        faqs = generate_faqs_for_section(
            title=seg["title"],
            section_text=seg["text"],
            custom_context=custom_context,
            images=section_images,
        )
        for faq in faqs:
            print(f"[lab script: FAQ] Q: {faq['question']!r}")
            print(f"[lab script: FAQ] A: {faq['answer']!r}")
            db.session.add(QAPair(
                section_id=section.id,
                question=faq["question"],
                answer=faq["answer"],
            ))
        section_count += 1

    db.session.commit()

    # Equipment-manual generation: runs once per equipment_manual document attached to this FAQ set.
    manual_docs = (
        db.session.query(Document)
        .filter_by(faq_set_id=faq_set_id, role="equipment_manual")
        .filter(Document.extracted_text.isnot(None))
        .all()
    )
    if manual_docs:
        valid_section_ids = {section.id for section, _ in section_records}

        # Step 0: generate and cache a scope summary for each manual (once per document).
        # Committed per-doc so a mid-run crash doesn't lose completed summaries.
        manual_summaries = []
        for doc in manual_docs:
            if not doc.manual_summary:
                print(f"[equipment: manual summary] doc_id={doc.id} ({doc.filename!r}) — generating")
                doc.manual_summary = generate_manual_summary(doc.extracted_text)
                db.session.commit()
                print(f"[equipment: manual summary] doc_id={doc.id} — cached ({len(doc.manual_summary)} chars)")
            else:
                print(f"[equipment: manual summary] doc_id={doc.id} ({doc.filename!r}) — using cached summary")
            manual_summaries.append(doc.manual_summary)
            print(f"[equipment: manual summary] doc_id={doc.id} full text:\n{doc.manual_summary}")

        # Lab context generation: per-section equipment relevance summary + hypothesized
        # questions, grounded by the manual scope summaries.
        step_a_output = generate_lab_context(section_records, manual_summaries)

        # Manual QA text generation: one call per manual; results merged before persistence.
        all_generated_pairs = []
        for doc in manual_docs:
            print(f"[equipment: manual QA text] doc_id={doc.id} ({doc.filename!r}) — generating Q&A pairs")
            pairs = generate_manual_qa_text(doc.extracted_text, step_a_output)
            print(f"[equipment: manual QA text] doc_id={doc.id} — {len(pairs)} pair(s) generated")
            all_generated_pairs.extend(pairs)

        # Manual QA image generation: one call per manual, only when flag is enabled.
        if PROCESS_MANUAL_IMAGES:
            for doc in manual_docs:
                manual_images = (
                    db.session.query(DocumentImage)
                    .filter_by(document_id=doc.id)
                    .all()
                )
                image_file_paths = [{"file_path": img.file_path} for img in manual_images]
                print(f"[equipment: manual QA images] doc_id={doc.id} ({doc.filename!r}) — {len(image_file_paths)} image(s)")
                image_pairs = generate_manual_qa_images(image_file_paths, step_a_output)
                all_generated_pairs.extend(image_pairs)

        # Persist all generated pairs, filtering any with invalid section IDs.
        manual_qa_count = 0
        for pair in all_generated_pairs:
            sid = pair.get("section_id")
            if sid not in valid_section_ids:
                print(f"[equipment: persist] skipping pair with invalid section_id={sid}")
                continue
            print(f"[equipment: FAQ] Q: {pair['question']!r}")
            print(f"[equipment: FAQ] A: {pair['answer']!r}")
            db.session.add(QAPair(
                section_id=sid,
                question=pair["question"],
                answer=pair["answer"],
                reviewed=False,
                source="technician",
            ))
            manual_qa_count += 1

        db.session.commit()
        print(f"[equipment: committed] {manual_qa_count} Q&A pairs from {len(manual_docs)} manual(s)")

    return {"status": "generated", "sections": section_count}

@app.route("/faq_sets/<int:faq_set_id>", methods=["PATCH"])
def update_faq_set(faq_set_id):
    """Updates FAQ Set fields; the only validated transition is to_generate, which
    requires at least one lab_script document before the stage is changed.
    """
    faq_set = db.session.get(FAQSet, faq_set_id)
    if faq_set is None:
        return {"error": "FAQ set not found"}, 404

    data = request.get_json()
    if "stage" in data:
        if data["stage"] == "to_generate":
            has_lab_script = db.session.query(Document).filter_by(
                faq_set_id=faq_set_id, role="lab_script"
            ).first() is not None
            if not has_lab_script:
                return {"error": "At least one lab script document is required before generating FAQs."}, 400
        faq_set.stage = data["stage"]

    db.session.commit()
    return {"id": faq_set.id, "name": faq_set.name, "stage": faq_set.stage}


def _run_self_improvement(flask_app, faq_set_id, approved_qa_pairs):
    """Background thread target: runs self-improvement inside a Flask app context and
    resets self_improvement_in_progress to False in a finally block regardless of success
    or failure. Called from embed_faq_set (Review→Testing), update_qa_pair (new approval
    or question-text edit), and add_qa_pair (new approved pair in a post-embed stage).
    """
    with flask_app.app_context():
        try:
            run_self_improvement(faq_set_id, approved_qa_pairs)
        except Exception as e:
            print(f"[self_improvement] faq_set_id={faq_set_id} failed: {e}")
        finally:
            try:
                faq_set = db.session.get(FAQSet, faq_set_id)
                if faq_set is not None:
                    faq_set.self_improvement_in_progress = False
                    db.session.commit()
            except Exception as e:
                print(f"[self_improvement] failed to reset self_improvement_in_progress for faq_set_id={faq_set_id}: {e}")
            finally:
                db.session.remove()


@app.route("/faq_sets/<int:faq_set_id>/self_improvement_status", methods=["GET"])
def self_improvement_status(faq_set_id):
    """Returns the self-improvement in_progress flag and live progress counters for
    polling by the frontend during a self-improvement run.
    """
    faq_set = db.session.get(FAQSet, faq_set_id)
    if faq_set is None:
        return {"error": "FAQ set not found"}, 404
    progress = _self_improvement_progress.get(faq_set_id, {
        "processed_count": 0,
        "green_count": 0,
        "amber_count": 0,
        "red_count": 0,
        "total_estimated": 0,
    })
    return {"in_progress": faq_set.self_improvement_in_progress, "progress": progress}


@app.route("/faq_sets/<int:faq_set_id>/go_live", methods=["POST"])
def go_live(faq_set_id):
    faq_set = db.session.get(FAQSet, faq_set_id)
    if faq_set is None:
        return {"error": "FAQ set not found"}, 404

    faq_set.stage = "live"
    db.session.commit()

    return {"id": faq_set.id, "name": faq_set.name, "stage": faq_set.stage}


@app.route("/faq_sets/<int:faq_set_id>/sections", methods=["GET"])
def get_sections(faq_set_id):
    """Returns all sections for a FAQ Set, each with its canonical QA pairs
    (technician-authored only). Generated variants are included inline per canonical
    via qa_to_dict. Soft-deleted pairs are excluded.
    """
    sections = db.session.query(Section).filter_by(faq_set_id=faq_set_id).all()
    result = []
    for section in sections:
        qa_pairs = (
            db.session.query(QAPair)
            .filter_by(section_id=section.id)
            .filter(QAPair.deleted_at.is_(None))
            .filter(db.or_(QAPair.source == "technician", QAPair.source.is_(None)))
            .all()
        )
        def qa_to_dict(qa):
            variants = (
                db.session.query(QAPair)
                .filter_by(generated_from_id=qa.id)
                .filter(QAPair.deleted_at.is_(None))
                .all()
            )
            return {
                "id": qa.id,
                "question": qa.question,
                "answer": qa.answer,
                "reviewed": qa.reviewed,
                "variants": [{"id": v.id, "question": v.question} for v in variants],
            }
        result.append({
            "id": section.id,
            "title": section.title,
            "type": section.type,
            "qa_pairs": [qa_to_dict(qa) for qa in qa_pairs],
        })
    return result

@app.route("/qa_pairs/<int:qa_id>", methods=["PATCH"])
def update_qa_pair(qa_id):
    """Updates a QA pair's fields and keeps ChromaDB in sync. The reviewed flag drives
    four distinct branches (see inline comments for each):
      - Disapproval: removes qa and all variants from ChromaDB; variants are deactivated
        (reviewed=False) but NOT soft-deleted, preserving them for cheap re-approval.
      - Re-approval with unchanged question + existing variants: exact mirror of disapproval
        — re-activates the same variant set and re-upserts to ChromaDB, no self-improvement.
      - New approval or question-text change: soft-deletes stale variants, re-embeds
        canonical, starts self-improvement background thread.
      - Answer-only update on approved pair: syncs new answer to canonical and all variants
        in both SQLite and ChromaDB; no variant invalidation needed.
    """
    qa = db.session.get(QAPair, qa_id)
    if qa is None:
        return {"error": "Not found"}, 404
    section = db.session.get(Section, qa.section_id)
    faq_set = db.session.get(FAQSet, section.faq_set_id)
    if faq_set.self_improvement_in_progress:
        return {"error": "Self-improvement in progress, please try again shortly"}, 409

    data = request.get_json()
    faq_set_id = section.faq_set_id

    # Capture state before any mutations so we can detect what changed.
    was_reviewed = qa.reviewed
    old_question = qa.question

    # Apply all incoming field updates and commit to SQL unconditionally.
    if "question" in data:
        qa.question = data["question"]
    if "answer" in data:
        qa.answer = data["answer"]
    if "reviewed" in data:
        qa.reviewed = data["reviewed"]
    db.session.commit()

    # Three independent booleans describing what actually changed.
    newly_approved      = not was_reviewed and qa.reviewed
    newly_disapproved   = was_reviewed and not qa.reviewed
    question_text_changed = old_question != qa.question

    print(f"[update_qa_pair] qa_id={qa_id} stage={faq_set.stage!r} "
          f"newly_approved={newly_approved} newly_disapproved={newly_disapproved} "
          f"question_text_changed={question_text_changed} qa.reviewed={qa.reviewed}")

    # to_review: bulk rebuild at "Apply & Test" handles ChromaDB — nothing to do here.
    if faq_set.stage == "to_review":
        print(f"[update_qa_pair] stage=to_review — SQL committed, no ChromaDB action")
        return {"id": qa.id, "question": qa.question, "answer": qa.answer, "reviewed": qa.reviewed}

    # Disapproval: remove qa from ChromaDB and deactivate all its variants.
    # Variants are NOT soft-deleted — they stay in the DB (reviewed=False) so they survive
    # a subsequent re-approval without forcing a full self-improvement re-run.
    # The SQL row for qa stays intact (reviewed=False, set above) so it can be re-approved later.
    if newly_disapproved:
        delete_single_qa(faq_set_id, qa.id)
        variants = (
            db.session.query(QAPair)
            .filter_by(generated_from_id=qa.id)
            .filter(QAPair.deleted_at.is_(None))
            .all()
        )
        for v in variants:
            v.reviewed = False  # deactivate; do not soft-delete
            delete_single_qa(faq_set_id, v.id)
        db.session.commit()
        print(f"[update_qa_pair] disapproved qa_id={qa_id} — removed from ChromaDB, "
              f"deactivated {len(variants)} variant(s) (not deleted)")
        return {"id": qa.id, "question": qa.question, "answer": qa.answer, "reviewed": qa.reviewed}

    if qa.reviewed and (newly_approved or question_text_changed):
        variants = (
            db.session.query(QAPair)
            .filter_by(generated_from_id=qa.id)
            .filter(QAPair.deleted_at.is_(None))
            .all()
        )

        if newly_approved and not question_text_changed and variants:
            # Re-approval with unchanged question text and existing non-deleted variants:
            # exact mirror of disapproval — re-activate the same set, re-upsert to ChromaDB.
            # No self-improvement needed: the variants are still valid for this question wording.
            for v in variants:
                v.reviewed = True
            db.session.commit()
            upsert_single_qa(faq_set_id, {
                "id": qa.id, "question": qa.question, "answer": qa.answer, "section_id": qa.section_id,
            })
            for v in variants:
                upsert_single_qa(faq_set_id, {
                    "id": v.id, "question": v.question, "answer": v.answer, "section_id": v.section_id,
                })
            print(f"[update_qa_pair] qa_id={qa_id} re-approved — re-upserted with {len(variants)} existing variant(s), skipped self-improvement")
            return {"id": qa.id, "question": qa.question, "answer": qa.answer, "reviewed": qa.reviewed}

        # Question text changed, or fresh approval with no prior variants:
        # invalidate stale variants, re-embed canonical, trigger self-improvement.
        for v in variants:
            v.reviewed = False   # consistent with delete principle: clear before soft-delete
            v.deleted_at = datetime.utcnow()
            delete_single_qa(faq_set_id, v.id)
        db.session.commit()  # commit variant soft-deletes before self-improvement starts

        upsert_single_qa(faq_set_id, {
            "id": qa.id,
            "question": qa.question,
            "answer": qa.answer,
            "section_id": qa.section_id,
        })
        faq_set.self_improvement_in_progress = True
        db.session.commit()
        thread = threading.Thread(
            target=_run_self_improvement,
            args=(app, faq_set_id, [{"id": qa.id, "question": qa.question, "answer": qa.answer, "section_id": qa.section_id}]),
            daemon=True,
        )
        thread.start()
        print(f"[update_qa_pair] qa_id={qa_id} upserted, soft-deleted {len(variants)} variant(s), self-improvement started")
        return {"id": qa.id, "question": qa.question, "answer": qa.answer, "reviewed": qa.reviewed}

    # Answer-only update on an already-approved pair: sync new answer to qa and all its variants.
    # Question wording unchanged — no variant invalidation or self-improvement needed.
    if qa.reviewed and "answer" in data:
        upsert_single_qa(faq_set_id, {
            "id": qa.id,
            "question": qa.question,
            "answer": qa.answer,
            "section_id": qa.section_id,
        })
        variants = (
            db.session.query(QAPair)
            .filter_by(generated_from_id=qa.id)
            .filter(QAPair.deleted_at.is_(None))
            .all()
        )
        for v in variants:
            v.answer = qa.answer
            upsert_single_qa(faq_set_id, {
                "id": v.id,
                "question": v.question,
                "answer": v.answer,
                "section_id": v.section_id,
            })
        db.session.commit()
        print(f"[update_qa_pair] qa_id={qa_id} answer-only update — synced to qa and {len(variants)} variant(s)")
        return {"id": qa.id, "question": qa.question, "answer": qa.answer, "reviewed": qa.reviewed}

    # Unreviewed pair, or no ChromaDB-relevant change (e.g. no-op reviewed toggle with no text change):
    # SQL was already committed above — nothing further to do.
    return {"id": qa.id, "question": qa.question, "answer": qa.answer, "reviewed": qa.reviewed}


@app.route("/qa_pairs/<int:qa_id>", methods=["DELETE"])
def delete_qa_pair(qa_id):
    """Soft-deletes a QA pair and cascades reviewed=False + soft-delete to all its
    variants. Removes from ChromaDB in post-embed stages (to_test, to_approve, live).
    """
    qa = db.session.get(QAPair, qa_id)
    if qa is None:
        return {"error": "Not found"}, 404
    section = db.session.get(Section, qa.section_id)
    faq_set = db.session.get(FAQSet, section.faq_set_id)
    if faq_set.self_improvement_in_progress:
        return {"error": "Self-improvement in progress, please try again shortly"}, 409

    faq_set_id = section.faq_set_id

    # Cascade reviewed=False + soft-delete to all variants.
    # Remove from ChromaDB in all post-embed stages (to_test, to_approve, live) —
    # not just live, since deleted pairs must be absent from the active index during testing.
    post_embed = faq_set.stage in ("to_test", "to_approve", "live")
    variants = (
        db.session.query(QAPair)
        .filter_by(generated_from_id=qa.id)
        .filter(QAPair.deleted_at.is_(None))
        .all()
    )
    for v in variants:
        v.reviewed = False
        v.deleted_at = datetime.utcnow()
        if post_embed:
            delete_single_qa(faq_set_id, v.id)

    qa.reviewed = False
    qa.deleted_at = datetime.utcnow()
    db.session.commit()
    if post_embed:
        delete_single_qa(faq_set_id, qa_id)
    return {"status": "deleted"}

@app.route("/faq_sets/<int:faq_set_id>/sections/<int:section_id>/approve_all", methods=["PATCH"])
def approve_all_in_section(faq_set_id, section_id):
    """Bulk-toggles reviewed on all canonical pairs in a section and cascades to their
    variants. Operates on canonical pairs only — directly toggling generated variants
    would corrupt their lifecycle state. Syncs ChromaDB in post-embed stages.
    """
    data = request.get_json(silent=True) or {}
    target = data.get("reviewed", True)

    # Only operate on canonical pairs — generated variants have their own lifecycle
    # managed by the disapprove/delete cascades and self-improvement. Bulk-toggling variants here
    # would silently corrupt their state.
    canonical_pairs = (
        db.session.query(QAPair)
        .filter_by(section_id=section_id)
        .filter(QAPair.deleted_at.is_(None))
        .filter(db.or_(QAPair.source == "technician", QAPair.source.is_(None)))
        .all()
    )
    for qa in canonical_pairs:
        qa.reviewed = target

    # Both paths need the stage and the non-deleted variants per canonical.
    faq_set = db.session.get(FAQSet, faq_set_id)
    post_embed = faq_set.stage in ("to_test", "to_approve", "live")

    canonical_with_variants = [
        (qa, db.session.query(QAPair)
              .filter_by(generated_from_id=qa.id)
              .filter(QAPair.deleted_at.is_(None))
              .all())
        for qa in canonical_pairs
    ]

    if not target:
        # Deactivating: cascade reviewed=False to variants + ChromaDB removal in post-embed stages.
        for qa, variants in canonical_with_variants:
            for v in variants:
                v.reviewed = False
                if post_embed:
                    delete_single_qa(faq_set_id, v.id)
            if post_embed:
                delete_single_qa(faq_set_id, qa.id)
    else:
        # Activating: cascade reviewed=True to non-deleted variants — exact mirror of deactivate.
        for qa, variants in canonical_with_variants:
            for v in variants:
                v.reviewed = True

    db.session.commit()

    # Post-embed activate: re-upsert canonical + variants into ChromaDB.
    # Pre-embed activate: SQL-only; bulk embed handles ChromaDB at Apply & Test / Publish Changes.
    if target and post_embed:
        for qa, variants in canonical_with_variants:
            upsert_single_qa(faq_set_id, {
                "id": qa.id, "question": qa.question, "answer": qa.answer, "section_id": qa.section_id,
            })
            for v in variants:
                upsert_single_qa(faq_set_id, {
                    "id": v.id, "question": v.question, "answer": v.answer, "section_id": v.section_id,
                })

    return {"status": "ok", "updated": len(canonical_pairs)}

@app.route("/sections/<int:section_id>", methods=["PATCH"])
def update_section(section_id):
    section = db.session.get(Section, section_id)
    if section is None:
        return {"error": "Not found"}, 404

    data = request.get_json()
    if "title" in data:
        section.title = data["title"]

    db.session.commit()
    return {"id": section.id, "title": section.title, "type": section.type}

@app.route("/sections/<int:section_id>/qa_pairs", methods=["POST"])
def add_qa_pair(section_id):
    """Creates a new technician-authored QA pair. If created already-approved in a
    post-embed stage, immediately upserts to ChromaDB and starts self-improvement.
    """
    section = db.session.get(Section, section_id)
    faq_set = db.session.get(FAQSet, section.faq_set_id)
    if faq_set.self_improvement_in_progress:
        return {"error": "Self-improvement in progress, please try again shortly"}, 409

    data = request.get_json()
    reviewed = data.get("reviewed", False)
    qa = QAPair(
        section_id=section_id,
        question=data["question"],
        answer=data["answer"],
        reviewed=reviewed,
        source="technician",  # explicit: human-authored answer, not AI-generated
    )
    db.session.add(qa)
    db.session.commit()

    if reviewed and faq_set.stage != "to_review":
        upsert_single_qa(faq_set.id, {
            "id": qa.id,
            "question": qa.question,
            "answer": qa.answer,
            "section_id": qa.section_id,
        })
        faq_set.self_improvement_in_progress = True
        db.session.commit()
        thread = threading.Thread(
            target=_run_self_improvement,
            args=(app, faq_set.id, [{"id": qa.id, "question": qa.question, "answer": qa.answer, "section_id": qa.section_id}]),
            daemon=True,
        )
        thread.start()
        print(f"[add_qa_pair] qa_id={qa.id} created, upserted, self-improvement started")

    return {"id": qa.id, "question": qa.question, "answer": qa.answer, "reviewed": qa.reviewed}

@app.route("/faq_sets/<int:faq_set_id>/embed", methods=["POST"])
def embed_faq_set(faq_set_id):
    """Full destructive rebuild of the FAQ Set's ChromaDB collection from all currently
    approved, non-deleted QA pairs. Called at two points: the Review→Testing transition
    ("Apply & Test", stage=to_review) and "Publish Changes" in the live interface.

    Known limitation — must always receive the complete approved set: embed_qa_pairs
    deletes and recreates the ChromaDB collection from scratch. The query below
    intentionally includes both technician-authored canonicals and generated variants —
    passing only canonicals would silently remove all variants from the live index.
    """
    faq_set = db.session.get(FAQSet, faq_set_id)
    if faq_set is None:
        return {"error": "FAQ set not found"}, 404

    # Snapshot the stage before the embed so we can decide whether to trigger
    # verification after — this is the Review→Testing transition when to_review.
    trigger_verification = faq_set.stage == "to_review"

    sections = db.session.query(Section).filter_by(faq_set_id=faq_set_id).all()

    qa_data = []
    for section in sections:
        qa_pairs = (
            db.session.query(QAPair)
            .filter_by(section_id=section.id)
            .filter(QAPair.deleted_at.is_(None), QAPair.reviewed == True)
            .all()
        )
        for qa in qa_pairs:
            qa_data.append({
                "id": qa.id,
                "question": qa.question,
                "answer": qa.answer,
                "section_id": section.id,
                "source": qa.source,
            })

    embed_qa_pairs(faq_set_id, qa_data)

    if trigger_verification:
        # Only pass technician-authored pairs as self-improvement starting points — not generated
        # variants — to avoid re-generating variants of variants on repeated Apply & Test clicks.
        # ChromaDB still gets the full qa_data (all approved pairs, including generated ones).
        canonical_pairs = [
            qa for qa in qa_data
            if qa["source"] == "technician" or qa["source"] is None
        ]
        faq_set.self_improvement_in_progress = True
        db.session.commit()
        thread = threading.Thread(
            target=_run_self_improvement,
            args=(app, faq_set_id, canonical_pairs),
            daemon=True,
        )
        thread.start()

    return {"status": "embedded", "count": len(qa_data)}

@app.route("/faq_sets/<int:faq_set_id>/conversations", methods=["POST"])
def create_conversation(faq_set_id):
    """Creates a new Conversation record, scoping the student's message history and
    consecutive-fallback counter for the tiered query system.
    """
    faq_set = db.session.get(FAQSet, faq_set_id)
    if faq_set is None:
        return {"error": "FAQ set not found"}, 404

    conv = Conversation(faq_set_id=faq_set_id)
    db.session.add(conv)
    db.session.commit()
    return {"id": conv.id}


@app.route("/faq_sets/<int:faq_set_id>/conversations/<int:conversation_id>/query", methods=["POST"])
def query_conversation(faq_set_id, conversation_id):
    """Delegates the student's question to answer_question_tiered, which runs the full
    Tier 1 → global phrase → Tier 2 → Tier 3 escalation chain and persists the exchange.
    """
    conv = db.session.get(Conversation, conversation_id)
    if conv is None or conv.faq_set_id != faq_set_id:
        return {"error": "Conversation not found"}, 404

    data = request.get_json()
    question = data["question"]

    result = answer_question_tiered(conversation_id, question)
    return result

@app.route("/faq_sets/<int:faq_set_id>/unanswered_questions", methods=["GET"])
def get_unanswered_questions(faq_set_id):
    """Returns all unanswered questions for a FAQ Set, ordered most-recent first, for
    technician review in the live management interface.
    """
    questions = (
        db.session.query(UnansweredQuestion)
        .filter_by(faq_set_id=faq_set_id)
        .order_by(UnansweredQuestion.asked_at.desc())
        .all()
    )
    return [
        {
            "id": q.id,
            "question_text": q.question_text,
            "asked_at": q.asked_at.isoformat(),
            "status": q.status,
        }
        for q in questions
    ]

@app.route("/unanswered_questions/<int:question_id>", methods=["PATCH"])
def update_unanswered_question(question_id):
    """Updates the status of an unanswered question (e.g. marking it resolved)."""
    q = db.session.get(UnansweredQuestion, question_id)
    if q is None:
        return {"error": "Not found"}, 404

    data = request.get_json()
    if "status" in data:
        q.status = data["status"]

    db.session.commit()
    return {"id": q.id, "question_text": q.question_text, "asked_at": q.asked_at.isoformat(), "status": q.status}

if __name__ == "__main__":
    app.run(debug=True)
