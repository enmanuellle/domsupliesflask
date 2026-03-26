from app.extensions import db
from datetime import datetime


class Weight(db.Model):
    __tablename__ = 'weight'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    unit = db.Column(db.String(255), unique=True, nullable=False)
    acronimo = db.Column(db.String(50), unique=True, nullable=False)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
