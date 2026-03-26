from app.extensions import db
from datetime import datetime


class ModelItem(db.Model):
    __tablename__ = 'model_items'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    model_item = db.Column(db.String(255), nullable=False)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def name(self):
        return self.model_item

    items = db.relationship('Item', foreign_keys='Item.model_items_id', lazy='dynamic', viewonly=True)
    creator = db.relationship('User', foreign_keys=[created_by], lazy='select')
    updater = db.relationship('User', foreign_keys=[updated_by], lazy='select')
