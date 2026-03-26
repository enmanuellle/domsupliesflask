from app.extensions import db
from datetime import datetime


class Color(db.Model):
    __tablename__ = 'colors'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(255), nullable=False)
    hex = db.Column(db.String(20), nullable=True)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    items = db.relationship('Item', foreign_keys='Item.color_id', lazy='dynamic', viewonly=True)
    creator = db.relationship('User', foreign_keys=[created_by], lazy='select')
    updater = db.relationship('User', foreign_keys=[updated_by], lazy='select')
