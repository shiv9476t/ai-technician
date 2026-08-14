from flask import Flask, request
from flask_cors import CORS
from services.extraction import extract_text
import os
from services.faq_generation import generate_faqs
from database import db, Module, Document, Section, QAPair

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

@app.route("/modules", methods=["POST"])
def create_module():
    data = request.get_json()
    name = data["name"]
    
    module = Module(name=name)
    db.session.add(module)
    db.session.commit()
    
    return {"id": module.id, "name": module.name, "stage": module.stage}

@app.route("/modules", methods=["GET"])
def list_modules():
    modules = db.session.query(Module).all()
    return [{"id": m.id, "name": m.name, "stage": m.stage} for m in modules]

@app.route("/modules/<int:module_id>", methods=["GET"])
def get_module(module_id):
    module = db.session.get(Module, module_id)
    if module is None:
        return {"error": "Module not found"}, 404
    return {"id": module.id, "name": module.name, "stage": module.stage}

@app.route("/modules/<int:module_id>/documents", methods=["POST"])
def upload_document(module_id):
    file = request.files["file"]

    save_path = os.path.join(UPLOAD_FOLDER, file.filename)
    file.save(save_path)

    extracted = extract_text(save_path)

    new_doc = Document(
        module_id=module_id,
        filename=file.filename,
        file_path=save_path,
        extracted_text=extracted
    )
    db.session.add(new_doc)
    db.session.commit()

    return {
        "id": new_doc.id,
        "filename": new_doc.filename,
        "module_id": new_doc.module_id
    }

@app.route("/modules/<int:module_id>/generate", methods=["POST"])
def generate_module_faqs(module_id):
    documents = db.session.query(Document).filter_by(module_id=module_id).all()
    combined_text = "\n\n".join(doc.extracted_text for doc in documents)
    #combined_text = "\n\n".join(doc.extracted_text for doc in documents)[8000:35000]  # TEMP: rough slice covering ~Session 1-3

    result = generate_faqs(combined_text)

    for section_data in result["sections"]:
        section = Section(
            module_id=module_id,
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
    
if __name__ == "__main__":
    app.run(debug=True)