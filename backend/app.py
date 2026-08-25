from flask import Flask, request
from datetime import datetime
from flask_cors import CORS
from services.extraction import extract_text
import os
import threading
from services.faq_generation import generate_faqs
from services.embedding import embed_qa_pairs, upsert_single_qa, delete_single_qa, chroma_client
from services.tiered_query import answer_question_tiered
from services.round_trip_verification import round_trip_verify
from database import db, FAQSet, Document, Section, QAPair, UnansweredQuestion, Conversation, Message

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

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
        extracted, page_count = extract_text(save_path)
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
    combined_text = "\n\n".join(doc.extracted_text for doc in documents)
    #combined_text = "\n\n".join(doc.extracted_text for doc in documents)[8000:35000]  # TEMP: rough slice covering ~Session 1-3

    data = request.get_json(silent=True) or {}
    custom_context = data.get("custom_context", "")

    result = generate_faqs(combined_text, custom_context=custom_context)

    for section_data in result["sections"]:
        section = Section(
            faq_set_id=faq_set_id,
            title=section_data["title"],
            type=section_data["type"]
        )
        db.session.add(section)
        db.session.flush()  # so section.id is available before commit

        for faq in section_data["faqs"]:
            qa = QAPair(
                section_id=section.id,
                question=faq["question"],
                answer=faq["answer"]
            )
            db.session.add(qa)

    db.session.commit()

    return {"status": "generated", "sections": len(result["sections"])}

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


@app.route("/faq_sets/<int:faq_set_id>/go_live", methods=["POST"])
def go_live(faq_set_id):
    faq_set = db.session.get(FAQSet, faq_set_id)
    if faq_set is None:
        return {"error": "FAQ set not found"}, 404

    faq_set.stage = "live"
    faq_set.verification_in_progress = True
    db.session.commit()

    sections = db.session.query(Section).filter_by(faq_set_id=faq_set_id).all()
    approved_qa_pairs = []
    for section in sections:
        pairs = (
            db.session.query(QAPair)
            .filter_by(section_id=section.id)
            .filter(
                QAPair.deleted_at.is_(None),
                QAPair.reviewed == True,
                db.or_(QAPair.source == "technician", QAPair.source.is_(None)),
            )
            .all()
        )
        for qa in pairs:
            approved_qa_pairs.append({
                "id": qa.id,
                "question": qa.question,
                "answer": qa.answer,
                "section_id": qa.section_id,
            })

    thread = threading.Thread(
        target=_run_verification,
        args=(app, faq_set_id, approved_qa_pairs),
        daemon=True,
    )
    thread.start()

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
    if faq_set.verification_in_progress:
        return {"error": "Verification in progress, please try again shortly"}, 409

    data = request.get_json()
    if "question" in data:
        qa.question = data["question"]
    if "answer" in data:
        qa.answer = data["answer"]
    if "reviewed" in data:
        qa.reviewed = data["reviewed"]

    db.session.commit()

    if "question" in data or "answer" in data:
        section = db.session.get(Section, qa.section_id)
        upsert_single_qa(section.faq_set_id, {
            "id": qa.id,
            "question": qa.question,
            "answer": qa.answer,
            "section_id": qa.section_id,
        })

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

    qa.deleted_at = datetime.utcnow()
    db.session.commit()
    delete_single_qa(section.faq_set_id, qa_id)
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
    sections = db.session.query(Section).filter_by(faq_set_id=faq_set_id).all()

    qa_data = []
    for section in sections:
        qa_pairs = db.session.query(QAPair).filter_by(section_id=section.id).filter(QAPair.deleted_at.is_(None)).filter(QAPair.reviewed == True).all()
        for qa in qa_pairs:
            qa_data.append({
                "id": qa.id,
                "question": qa.question,
                "answer": qa.answer,
                "section_id": section.id
            })

    embed_qa_pairs(faq_set_id, qa_data)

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
