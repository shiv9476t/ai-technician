from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

class FAQSet(db.Model):
    __tablename__ = "faq_sets"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String, nullable=False)
    stage = db.Column(db.String, default="to_upload")

class Document(db.Model):
    __tablename__ = "documents"
    id = db.Column(db.Integer, primary_key=True)
    faq_set_id = db.Column(db.Integer, db.ForeignKey("faq_sets.id"), nullable=False)
    filename = db.Column(db.String, nullable=False)
    file_path = db.Column(db.String, nullable=False)
    extracted_text = db.Column(db.Text, nullable=True)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)

class Section(db.Model):
    __tablename__ = "sections"
    id = db.Column(db.Integer, primary_key=True)
    faq_set_id = db.Column(db.Integer, db.ForeignKey("faq_sets.id"), nullable=False)
    title = db.Column(db.String, nullable=False)
    type = db.Column(db.String, nullable=False)  # "general" or "session"

class QAPair(db.Model):
    __tablename__ = "qa_pairs"
    id = db.Column(db.Integer, primary_key=True)
    section_id = db.Column(db.Integer, db.ForeignKey("sections.id"), nullable=False)
    question = db.Column(db.Text, nullable=False)
    answer = db.Column(db.Text, nullable=False)
    reviewed = db.Column(db.Boolean, default=False, nullable=False)
    deleted_at = db.Column(db.DateTime, nullable=True)

class UnansweredQuestion(db.Model):
    __tablename__ = "unanswered_questions"
    id = db.Column(db.Integer, primary_key=True)
    faq_set_id = db.Column(db.Integer, db.ForeignKey("faq_sets.id"), nullable=False)
    question_text = db.Column(db.Text, nullable=False)
    asked_at = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String, default="unresolved")  # "unresolved", "answered", "irrelevant"
