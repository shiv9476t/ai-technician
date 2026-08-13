from flask import Flask, request
from database import db, Module

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///app.db"
db.init_app(app)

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

if __name__ == "__main__":
    app.run(debug=True)