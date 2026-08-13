from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class Module(db.Model):
    __tablename__ = "modules"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String, nullable=False)
    stage = db.Column(db.String, default="new")