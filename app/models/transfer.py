from app.extensions import db
from datetime import datetime


class Transfer(db.Model):
    __tablename__ = 'transfers'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    warehouse_a_id = db.Column(db.BigInteger, db.ForeignKey('warehouses.id'), nullable=False)
    warehouse_b_id = db.Column(db.BigInteger, db.ForeignKey('warehouses.id'), nullable=False)
    price_type = db.Column(db.String(50), nullable=False)
    observation = db.Column(db.Text, nullable=True)
    status_id = db.Column(db.Integer, db.ForeignKey('transfer_statuses.id'), nullable=True)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    warehouse_from = db.relationship('Warehouse', foreign_keys=[warehouse_a_id], lazy='select')
    warehouse_to = db.relationship('Warehouse', foreign_keys=[warehouse_b_id], lazy='select')
    status = db.relationship('TransferStatus', lazy='select')
    details = db.relationship('TransferDetail', backref='transfer', lazy='dynamic', cascade='all, delete-orphan')
    creator = db.relationship('User', foreign_keys=[created_by], lazy='select')
    updater = db.relationship('User', foreign_keys=[updated_by], lazy='select')


class TransferDetail(db.Model):
    __tablename__ = 'transfer_details'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    unit_type_id = db.Column(db.BigInteger, db.ForeignKey('unit_types.id'), nullable=True)
    unit_value = db.Column(db.Numeric(10, 2), nullable=True)
    amount_unit = db.Column(db.Integer, nullable=True)
    transfer_id = db.Column(db.BigInteger, db.ForeignKey('transfers.id'), nullable=False)
    warehouse_a_id = db.Column(db.BigInteger, db.ForeignKey('warehouses.id'), nullable=False)
    warehouse_b_id = db.Column(db.BigInteger, db.ForeignKey('warehouses.id'), nullable=False)
    item_id = db.Column(db.BigInteger, db.ForeignKey('items.id'), nullable=False)
    supplier_id = db.Column(db.BigInteger, db.ForeignKey('suppliers.id'), nullable=True)
    amount = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    cost = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    price = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    total = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    total_cost = db.Column(db.Numeric(12, 2), nullable=True)
    note_amount = db.Column(db.Numeric(10, 2), nullable=True)
    stock = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    shipping = db.Column(db.Numeric(12, 2), nullable=True)
    total_shipping = db.Column(db.Numeric(12, 2), nullable=True)
    due_at = db.Column(db.Date, nullable=True)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        db.Index('td_warehouseb_deleted_idx', 'warehouse_b_id', 'deleted_at'),
        db.Index('td_item_warehouseb_idx', 'item_id', 'warehouse_b_id'),
    )

    warehouse_from = db.relationship('Warehouse', foreign_keys=[warehouse_a_id], lazy='select')
    warehouse_to = db.relationship('Warehouse', foreign_keys=[warehouse_b_id], lazy='select')
    item = db.relationship('Item', lazy='select')
    supplier = db.relationship('Supplier', lazy='select')
    unit_type = db.relationship('UnitType', lazy='select')
    note_delivery_details = db.relationship('NoteDeliveryDetail', backref='transfer_detail', lazy='dynamic')
    note_return_details = db.relationship('NoteReturnDetail', backref='transfer_detail', lazy='dynamic')
    creator = db.relationship('User', foreign_keys=[created_by], lazy='select')
    updater = db.relationship('User', foreign_keys=[updated_by], lazy='select')
