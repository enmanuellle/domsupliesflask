from app.extensions import db
from datetime import datetime


class LossInvoice(db.Model):
    __tablename__ = 'loss_invoices'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    invoice_number = db.Column(db.String(255), nullable=True)
    invoice_date = db.Column(db.Date, nullable=True)
    total_loss_amount = db.Column(db.Numeric(12, 2), nullable=True)
    warehouse_id = db.Column(db.BigInteger, db.ForeignKey('warehouses.id'), nullable=True)
    price_type = db.Column(db.String(50), nullable=True)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    warehouse = db.relationship('Warehouse', lazy='select')
    details = db.relationship('LossInvoiceDetail', backref='loss_invoice', lazy='dynamic', cascade='all, delete-orphan')
    creator = db.relationship('User', foreign_keys=[created_by], lazy='select')
    updater = db.relationship('User', foreign_keys=[updated_by], lazy='select')


class LossInvoiceDetail(db.Model):
    __tablename__ = 'loss_invoice_details'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    loss_invoice_id = db.Column(db.BigInteger, db.ForeignKey('loss_invoices.id'), nullable=False)
    item_id = db.Column(db.BigInteger, db.ForeignKey('items.id'), nullable=False)
    buys_id = db.Column(db.BigInteger, db.ForeignKey('buys.id'), nullable=True)
    warehouse_a_id = db.Column(db.BigInteger, db.ForeignKey('warehouses.id'), nullable=True)
    loss_cost = db.Column(db.Numeric(12, 2), nullable=True)
    cost_type = db.Column(db.String(50), nullable=True)
    loss_reason = db.Column(db.Text, nullable=True)
    ds_invoice_link = db.Column(db.String(500), nullable=True)
    amount = db.Column(db.Numeric(10, 2), nullable=True)
    total = db.Column(db.Numeric(12, 2), nullable=True)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    item = db.relationship('Item', lazy='select')
    warehouse_a = db.relationship('Warehouse', lazy='select')
    buys = db.relationship('Buy', lazy='select')
