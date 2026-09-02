from flask import Flask, request
from datetime import datetime
from flask_cors import CORS
from services.extraction import extract_text_and_metadata, extract_images_pdf, extract_images_docx
import os
import threading
from services.faq_generation import segment_document, generate_faqs_for_section
from services.embedding import embed_qa_pairs, upsert_single_qa, delete_single_qa, chroma_client
from services.tiered_query import answer_question_tiered
from services.round_trip_verification import round_trip_verify, _verification_progress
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
    data = request.get_json()
    name = data["name"]

    faq_set = FAQSet(name=name)
    db.session.add(faq_set)
    db.session.commit()

    return {"id": faq_set.id, "name": faq_set.name, "stage": faq_set.stage}

@app.route("/faq_sets", methods=["GET"])
def list_faq_sets():
    faq_sets = db.session.query(FAQSet).all()
    return [{"id": f.id, "name": f.name, "stage": f.stage} for f in faq_sets]

@app.route("/faq_sets/<int:faq_set_id>", methods=["DELETE"])
def delete_faq_set(faq_set_id):
    faq_set = db.session.get(FAQSet, faq_set_id)
    if faq_set is None:
        return {"error": "FAQ set not found"}, 404
    if faq_set.verification_in_progress:
        return {"error": "Verification in progress, please try again shortly"}, 409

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
    file = request.files["file"]

    save_path = os.path.join(UPLOAD_FOLDER, file.filename)
    file.save(save_path)

    try:
        extracted, page_count, position_map = extract_text_and_metadata(save_path)
    except ValueError:
        os.remove(save_path)
        return {"error": "Unsupported file type"}, 400
    word_count = len(extracted.split())

    new_doc = Document(
        faq_set_id=faq_set_id,
        filename=file.filename,
        file_path=save_path,
        extracted_text=extracted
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
    }

@app.route("/documents/<int:document_id>", methods=["DELETE"])
def delete_document(document_id):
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
    documents = db.session.query(Document).filter_by(faq_set_id=faq_set_id).all()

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

    # Step 5: generate FAQs per section, passing its assigned images
    section_count = 0
    for section, seg in section_records:
        section_images = [
            {"file_path": img.file_path}
            for img, _ in images_with_combined_pos
            if img.section_id == section.id
        ]
        faqs = generate_faqs_for_section(
            title=seg["title"],
            section_text=seg["text"],
            custom_context=custom_context,
            images=section_images,
        )
        for faq in faqs:
            db.session.add(QAPair(
                section_id=section.id,
                question=faq["question"],
                answer=faq["answer"],
            ))
        section_count += 1

    db.session.commit()

    return {"status": "generated", "sections": section_count}

@app.route("/faq_sets/<int:faq_set_id>", methods=["PATCH"])
def update_faq_set(faq_set_id):
    faq_set = db.session.get(FAQSet, faq_set_id)
    if faq_set is None:
        return {"error": "FAQ set not found"}, 404

    data = request.get_json()
    if "stage" in data:
        faq_set.stage = data["stage"]

    db.session.commit()
    return {"id": faq_set.id, "name": faq_set.name, "stage": faq_set.stage}


def _run_verification(flask_app, faq_set_id, approved_qa_pairs):
    with flask_app.app_context():
        try:
            round_trip_verify(faq_set_id, approved_qa_pairs)
        except Exception as e:
            print(f"[round_trip_verify] faq_set_id={faq_set_id} failed: {e}")
        finally:
            try:
                faq_set = db.session.get(FAQSet, faq_set_id)
                if faq_set is not None:
                    faq_set.verification_in_progress = False
                    db.session.commit()
            except Exception as e:
                print(f"[round_trip_verify] failed to reset verification_in_progress for faq_set_id={faq_set_id}: {e}")
            finally:
                db.session.remove()


@app.route("/faq_sets/<int:faq_set_id>/verification_status", methods=["GET"])
def verification_status(faq_set_id):
    faq_set = db.session.get(FAQSet, faq_set_id)
    if faq_set is None:
        return {"error": "FAQ set not found"}, 404
    progress = _verification_progress.get(faq_set_id, {
        "processed_count": 0,
        "green_count": 0,
        "amber_count": 0,
        "red_count": 0,
        "total_estimated": 0,
    })
    return {"in_progress": faq_set.verification_in_progress, "progress": progress}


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
        result.append({
            "id": section.id,
            "title": section.title,
            "type": section.type,
            "qa_pairs": [
                {"id": qa.id, "question": qa.question, "answer": qa.answer, "reviewed": qa.reviewed}
                for qa in qa_pairs
            ]
        })
    return result

@app.route("/qa_pairs/<int:qa_id>", methods=["PATCH"])
def update_qa_pair(qa_id):
    qa = db.session.get(QAPair, qa_id)
    if qa is None:
        return {"error": "Not found"}, 404
    section = db.session.get(Section, qa.section_id)
    faq_set = db.session.get(FAQSet, section.faq_set_id)
    print(f"[update_qa_pair] qa_id={qa_id}, faq_set.stage={faq_set.stage!r}, qa.reviewed(before)={qa.reviewed}")  # TEMP DIAGNOSTIC
    if faq_set.verification_in_progress:
        return {"error": "Verification in progress, please try again shortly"}, 409

    data = request.get_json()
    print(f"[update_qa_pair] incoming data={data}")  # TEMP DIAGNOSTIC
    faq_set_id = section.faq_set_id

    # Capture state before any mutations so we can detect what changed.
    was_reviewed = qa.reviewed
    old_question = qa.question

    if "question" in data:
        qa.question = data["question"]
    if "answer" in data:
        qa.answer = data["answer"]
    if "reviewed" in data:
        qa.reviewed = data["reviewed"]

    db.session.commit()

    # --- Point 1: approve/disapprove toggle ---
    # reviewed_triggered_sync: set True when this block fires an upsert+RTV or delete, so
    # Point 2 can skip if a request carries both a genuine reviewed transition AND text changes
    # — avoiding two concurrent RTV threads being started for the same qa in one request.
    reviewed_triggered_sync = False
    if "reviewed" in data:
        newly_approved = not was_reviewed and qa.reviewed
        newly_disapproved = was_reviewed and not qa.reviewed
        print(f"[update_qa_pair] reviewed branch: newly_approved={newly_approved}, newly_disapproved={newly_disapproved}")  # TEMP DIAGNOSTIC

        if newly_approved and faq_set.stage != "to_review":
            # All post-review stages (to_test, to_approve, live): embed immediately
            # and kick off async RTV. to_review is the only exception — the full
            # rebuild at "Apply & Test" handles everything at once for that stage.
            upsert_single_qa(faq_set_id, {
                "id": qa.id,
                "question": qa.question,
                "answer": qa.answer,
                "section_id": qa.section_id,
            })
            faq_set.verification_in_progress = True
            db.session.commit()
            thread = threading.Thread(
                target=_run_verification,
                args=(app, faq_set_id, [{"id": qa.id, "question": qa.question, "answer": qa.answer, "section_id": qa.section_id}]),
                daemon=True,
            )
            thread.start()
            reviewed_triggered_sync = True

        elif newly_disapproved and faq_set.stage != "to_review":
            # All post-review stages: remove the original from ChromaDB and cascade soft-delete to variants.
            # The original's SQL row is left intact (reviewed=False) so it can be re-approved.
            delete_single_qa(faq_set_id, qa.id)
            variants = (
                db.session.query(QAPair)
                .filter_by(generated_from_id=qa.id)
                .filter(QAPair.deleted_at.is_(None))
                .all()
            )
            for v in variants:
                v.deleted_at = datetime.utcnow()
                delete_single_qa(faq_set_id, v.id)
            db.session.commit()
            reviewed_triggered_sync = True

    # --- Point 2: text edits ---
    # Independent of Point 1 — both blocks run if the request contains both reviewed and text fields.
    # Guard on reviewed_triggered_sync prevents double-embedding if a genuine approval transition
    # and a text change arrive in the same request (RTV was already started above; don't start twice).
    if ("question" in data or "answer" in data) and not reviewed_triggered_sync:
        print(f"[update_qa_pair] text-edit branch: qa.reviewed={qa.reviewed}, faq_set.stage={faq_set.stage!r}, old_question==new? {old_question == qa.question}")  # TEMP DIAGNOSTIC
        if not qa.reviewed or faq_set.stage == "to_review":
            print("[update_qa_pair] -> taking SKIP branch")  # TEMP DIAGNOSTIC
            pass  # unreviewed, or to_review stage — SQL already updated, no ChromaDB action

        elif old_question != qa.question:
            print("[update_qa_pair] -> taking QUESTION-CHANGED branch")  # TEMP DIAGNOSTIC
            # Reviewed + post-review stage + question text changed: invalidate all variants,
            # re-embed the edited original, and trigger a fresh async RTV pass from the new wording.
            variants = (
                db.session.query(QAPair)
                .filter_by(generated_from_id=qa.id)
                .filter(QAPair.deleted_at.is_(None))
                .all()
            )
            for v in variants:
                v.deleted_at = datetime.utcnow()
                delete_single_qa(faq_set_id, v.id)
            db.session.commit()

            upsert_single_qa(faq_set_id, {
                "id": qa.id,
                "question": qa.question,
                "answer": qa.answer,
                "section_id": qa.section_id,
            })
            faq_set.verification_in_progress = True
            db.session.commit()
            thread = threading.Thread(
                target=_run_verification,
                args=(app, faq_set_id, [{"id": qa.id, "question": qa.question, "answer": qa.answer, "section_id": qa.section_id}]),
                daemon=True,
            )
            thread.start()

        else:
            print("[update_qa_pair] -> taking ANSWER-ONLY branch")  # TEMP DIAGNOSTIC
            # Reviewed + post-review stage + answer only changed: sync the new answer to the
            # original and all live variants. No regeneration needed — question wording is unchanged.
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

    return {"id": qa.id, "question": qa.question, "answer": qa.answer, "reviewed": qa.reviewed}


@app.route("/qa_pairs/<int:qa_id>", methods=["DELETE"])
def delete_qa_pair(qa_id):
    qa = db.session.get(QAPair, qa_id)
    if qa is None:
        return {"error": "Not found"}, 404
    section = db.session.get(Section, qa.section_id)
    faq_set = db.session.get(FAQSet, section.faq_set_id)
    if faq_set.verification_in_progress:
        return {"error": "Verification in progress, please try again shortly"}, 409

    faq_set_id = section.faq_set_id

    # Cascade soft-delete to all variants; only remove from ChromaDB when live.
    # Pre-live stages leave ChromaDB untouched — the full rebuild handles it.
    variants = (
        db.session.query(QAPair)
        .filter_by(generated_from_id=qa.id)
        .filter(QAPair.deleted_at.is_(None))
        .all()
    )
    for v in variants:
        v.deleted_at = datetime.utcnow()
        if faq_set.stage == "live":
            delete_single_qa(faq_set_id, v.id)

    qa.deleted_at = datetime.utcnow()
    db.session.commit()
    if faq_set.stage == "live":
        delete_single_qa(faq_set_id, qa_id)
    return {"status": "deleted"}

@app.route("/faq_sets/<int:faq_set_id>/sections/<int:section_id>/approve_all", methods=["PATCH"])
def approve_all_in_section(faq_set_id, section_id):
    data = request.get_json(silent=True) or {}
    target = data.get("reviewed", True)
    qa_pairs = db.session.query(QAPair).filter_by(section_id=section_id).filter(QAPair.deleted_at.is_(None)).all()
    for qa in qa_pairs:
        qa.reviewed = target
    db.session.commit()
    return {"status": "ok", "updated": len(qa_pairs)}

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
    section = db.session.get(Section, section_id)
    faq_set = db.session.get(FAQSet, section.faq_set_id)
    if faq_set.verification_in_progress:
        return {"error": "Verification in progress, please try again shortly"}, 409

    data = request.get_json()
    reviewed = data.get("reviewed", False)
    qa = QAPair(
        section_id=section_id,
        question=data["question"],
        answer=data["answer"],
        reviewed=reviewed,
    )
    db.session.add(qa)
    db.session.commit()

    if reviewed:
        upsert_single_qa(faq_set.id, {
            "id": qa.id,
            "question": qa.question,
            "answer": qa.answer,
            "section_id": qa.section_id,
        })

    return {"id": qa.id, "question": qa.question, "answer": qa.answer, "reviewed": qa.reviewed}

@app.route("/faq_sets/<int:faq_set_id>/embed", methods=["POST"])
def embed_faq_set(faq_set_id):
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
        # Only pass technician-authored pairs as RTV starting points — not generated
        # variants — to avoid re-generating variants of variants on repeated Apply & Test clicks.
        # ChromaDB still gets the full qa_data (all approved pairs, including generated ones).
        canonical_pairs = [
            qa for qa in qa_data
            if qa["source"] == "technician" or qa["source"] is None
        ]
        faq_set.verification_in_progress = True
        db.session.commit()
        thread = threading.Thread(
            target=_run_verification,
            args=(app, faq_set_id, canonical_pairs),
            daemon=True,
        )
        thread.start()

    return {"status": "embedded", "count": len(qa_data)}

@app.route("/faq_sets/<int:faq_set_id>/conversations", methods=["POST"])
def create_conversation(faq_set_id):
    faq_set = db.session.get(FAQSet, faq_set_id)
    if faq_set is None:
        return {"error": "FAQ set not found"}, 404

    conv = Conversation(faq_set_id=faq_set_id)
    db.session.add(conv)
    db.session.commit()
    return {"id": conv.id}


@app.route("/faq_sets/<int:faq_set_id>/conversations/<int:conversation_id>/query", methods=["POST"])
def query_conversation(faq_set_id, conversation_id):
    conv = db.session.get(Conversation, conversation_id)
    if conv is None or conv.faq_set_id != faq_set_id:
        return {"error": "Conversation not found"}, 404

    data = request.get_json()
    question = data["question"]

    result = answer_question_tiered(conversation_id, question)
    return result

@app.route("/faq_sets/<int:faq_set_id>/unanswered_questions", methods=["GET"])
def get_unanswered_questions(faq_set_id):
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
