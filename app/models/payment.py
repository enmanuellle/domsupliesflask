from app.extensions import db
from datetime import datetime


class PaymentMethod(db.Model):
    __tablename__ = 'payment_methods'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Payment(db.Model):
    __tablename__ = 'payments'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    note_delivery_id = db.Column(db.BigInteger, db.ForeignKey('note_deliveries.id'), nullable=True)
    client_id = db.Column(db.BigInteger, db.ForeignKey('clients.id'), nullable=True)
    payment_method_id = db.Column(db.Integer, db.ForeignKey('payment_methods.id'), nullable=True)
    amount = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    reference = db.Column(db.String(255), nullable=True)
    payment_date = db.Column(db.Date, nullable=False)
    observation = db.Column(db.Text, nullable=True)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    note_delivery = db.relationship('NoteDelivery', lazy='select')
    client = db.relationship('Client', lazy='select')
    payment_method = db.relationship('PaymentMethod', lazy='select')
    creator = db.relationship('User', foreign_keys=[created_by], lazy='select')
