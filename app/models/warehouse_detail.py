from app.extensions import db
from datetime import datetime


class WarehouseDetail(db.Model):
    __tablename__ = 'warehouse_details'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    loss_invoices_id = db.Column(db.BigInteger, db.ForeignKey('loss_invoices.id'), nullable=True)
    unit_type_id = db.Column(db.BigInteger, db.ForeignKey('unit_types.id'), nullable=True)
    unit_value = db.Column(db.Numeric(10, 2), nullable=True)
    amount_unit = db.Column(db.Integer, nullable=True)
    warehouse_id = db.Column(db.BigInteger, db.ForeignKey('warehouses.id'), nullable=False)
    buy_id = db.Column(db.BigInteger, db.ForeignKey('buys.id'), nullable=True)
    transfer_id = db.Column(db.BigInteger, db.ForeignKey('transfers.id'), nullable=True)
    item_id = db.Column(db.BigInteger, db.ForeignKey('items.id'), nullable=False)
    supplier_id = db.Column(db.BigInteger, db.ForeignKey('suppliers.id'), nullable=True)
    amount = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    expiration_date = db.Column(db.Date, nullable=True)
    lot_number = db.Column(db.String(100), nullable=True)
    note_delivery_detail_id = db.Column(db.BigInteger, nullable=True)
    note_return_detail_id = db.Column(db.BigInteger, nullable=True)
    guide_id = db.Column(db.Integer, nullable=True)
    buy_guide_id = db.Column(db.Integer, nullable=True)
    guide_detail_id = db.Column(db.Integer, nullable=True)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        db.Index('wd_item_warehouse_deleted_idx', 'item_id', 'warehouse_id', 'deleted_at'),
        db.Index('wd_warehouse_deleted_idx', 'warehouse_id', 'deleted_at'),
    )

    supplier = db.relationship('Supplier', lazy='select')
    unit_type = db.relationship('UnitType', lazy='select')
    buy = db.relationship('Buy', lazy='select')
    creator = db.relationship('User', foreign_keys=[created_by], lazy='select')
    updater = db.relationship('User', foreign_keys=[updated_by], lazy='select')
