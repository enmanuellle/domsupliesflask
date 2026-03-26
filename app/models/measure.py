from app.extensions import db
from datetime import datetime


class Measure(db.Model):
    __tablename__ = 'measures'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    unit = db.Column(db.String(255), nullable=False)
    acronimo = db.Column(db.String(50), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
