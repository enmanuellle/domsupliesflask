from app.extensions import db
from datetime import datetime


class Tax(db.Model):
    __tablename__ = 'taxes'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    type = db.Column(db.String(255), unique=True, nullable=False)
    tax = db.Column(db.Numeric(10, 2), nullable=False)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def name(self):
        return self.type

    @property
    def percentage(self):
        return self.tax or 0

    items = db.relationship('Item', foreign_keys='Item.tax_id', lazy='dynamic', viewonly=True)
