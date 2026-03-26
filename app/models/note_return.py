from app.extensions import db
from datetime import datetime


class NoteReturn(db.Model):
    __tablename__ = 'note_returns'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    client_id = db.Column(db.BigInteger, db.ForeignKey('clients.id'), nullable=True)
    warehouse_id = db.Column(db.BigInteger, db.ForeignKey('warehouses.id'), nullable=True)
    warehouse_destination_id = db.Column(db.BigInteger, db.ForeignKey('warehouses.id'), nullable=True)
    date_from = db.Column(db.Date, nullable=True)
    date_to = db.Column(db.Date, nullable=True)
    observation = db.Column(db.Text, nullable=True)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    client = db.relationship('Client', lazy='select')
    warehouse = db.relationship('Warehouse', foreign_keys=[warehouse_id], lazy='select')
    destination_warehouse = db.relationship('Warehouse', foreign_keys=[warehouse_destination_id], lazy='select')
    details = db.relationship('NoteReturnDetail', backref='note_return', lazy='dynamic', cascade='all, delete-orphan')
    creator = db.relationship('User', foreign_keys=[created_by], lazy='select')
    updater = db.relationship('User', foreign_keys=[updated_by], lazy='select')


class NoteReturnDetail(db.Model):
    __tablename__ = 'note_return_details'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    note_return_id = db.Column(db.BigInteger, db.ForeignKey('note_returns.id'), nullable=False)
    item_id = db.Column(db.BigInteger, db.ForeignKey('items.id'), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    cost = db.Column(db.Numeric(12, 2), nullable=True)
    price = db.Column(db.Numeric(12, 2), nullable=True)
    tax = db.Column(db.Numeric(10, 2), nullable=True)
    total = db.Column(db.Numeric(12, 2), nullable=True)
    transfer_detail_id = db.Column(db.BigInteger, db.ForeignKey('transfer_details.id'), nullable=True)
    supplier_id = db.Column(db.BigInteger, db.ForeignKey('suppliers.id'), nullable=True)
    unit_type_id = db.Column(db.BigInteger, db.ForeignKey('unit_types.id'), nullable=True)
    unit_value = db.Column(db.Numeric(10, 2), nullable=True)
    amount_unit = db.Column(db.Integer, nullable=True)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    item = db.relationship('Item', lazy='select')
    supplier = db.relationship('Supplier', lazy='select')
    unit_type = db.relationship('UnitType', lazy='select')
    creator = db.relationship('User', foreign_keys=[created_by], lazy='select')
    updater = db.relationship('User', foreign_keys=[updated_by], lazy='select')
