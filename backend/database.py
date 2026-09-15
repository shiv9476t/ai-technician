from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

class FAQSet(db.Model):
    __tablename__ = "faq_sets"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String, nullable=False)
    stage = db.Column(db.String, default="to_upload")
    self_improvement_in_progress = db.Column(db.Boolean, default=False, nullable=False)

class Document(db.Model):
    __tablename__ = "documents"
    id = db.Column(db.Integer, primary_key=True)
    faq_set_id = db.Column(db.Integer, db.ForeignKey("faq_sets.id"), nullable=False)
    filename = db.Column(db.String, nullable=False)
    file_path = db.Column(db.String, nullable=False)
    extracted_text = db.Column(db.Text, nullable=True)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)
    role = db.Column(db.String, nullable=False, default="lab_script", server_default="lab_script")
    manual_summary = db.Column(db.Text, nullable=True)

class Section(db.Model):
    __tablename__ = "sections"
    id = db.Column(db.Integer, primary_key=True)
    faq_set_id = db.Column(db.Integer, db.ForeignKey("faq_sets.id"), nullable=False)
    title = db.Column(db.String, nullable=False)
    type = db.Column(db.String, nullable=False)  # "general" or "session"
    start_line = db.Column(db.Integer, nullable=True)
    end_line = db.Column(db.Integer, nullable=True)

class QAPair(db.Model):
    __tablename__ = "qa_pairs"
    id = db.Column(db.Integer, primary_key=True)
    section_id = db.Column(db.Integer, db.ForeignKey("sections.id"), nullable=False)
    question = db.Column(db.Text, nullable=False)
    answer = db.Column(db.Text, nullable=False)
    reviewed = db.Column(db.Boolean, default=False, nullable=False)
    deleted_at = db.Column(db.DateTime, nullable=True)
    source = db.Column(db.String, default="technician", nullable=False)
    generated_from_id = db.Column(db.Integer, db.ForeignKey("qa_pairs.id"), nullable=True)

class DocumentImage(db.Model):
    __tablename__ = "document_images"
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey("documents.id"), nullable=False)
    section_id = db.Column(db.Integer, db.ForeignKey("sections.id"), nullable=True)
    file_path = db.Column(db.String, nullable=False)
    line_position = db.Column(db.Integer, nullable=False)  # document-local line number; add doc offset at generation time

class UnansweredQuestion(db.Model):
    __tablename__ = "unanswered_questions"
    id = db.Column(db.Integer, primary_key=True)
    faq_set_id = db.Column(db.Integer, db.ForeignKey("faq_sets.id"), nullable=False)
    question_text = db.Column(db.Text, nullable=False)
    asked_at = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String, default="unresolved")  # "unresolved", "answered", "irrelevant"

class Conversation(db.Model):
    __tablename__ = "conversations"
    id = db.Column(db.Integer, primary_key=True)
    faq_set_id = db.Column(db.Integer, db.ForeignKey("faq_sets.id"), nullable=False)
    consecutive_fallback_count = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Message(db.Model):
    __tablename__ = "messages"
    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey("conversations.id"), nullable=False)
    role = db.Column(db.String, nullable=False)  # "student" or "assistant"
    content = db.Column(db.Text, nullable=False)
    tier = db.Column(db.Integer, nullable=True)  # 1, 2, or 3 — null for student messages
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class GlobalPhrase(db.Model):
    __tablename__ = "global_phrases"
    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String, nullable=False)  # "rude" or "conversational"
    phrase = db.Column(db.Text, nullable=False)
    response = db.Column(db.Text, nullable=False)
