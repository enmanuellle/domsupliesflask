from app.extensions import db
from datetime import datetime


class Guide(db.Model):
    __tablename__ = 'guides'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    warehouse_a_id = db.Column(db.BigInteger, db.ForeignKey('warehouses.id'), nullable=False)
    warehouse_b_id = db.Column(db.BigInteger, db.ForeignKey('warehouses.id'), nullable=False)
    price_type = db.Column(db.String(50), nullable=True)
    observation = db.Column(db.Text, nullable=True)
    eta_at = db.Column(db.DateTime, nullable=True)
    arrived = db.Column(db.Boolean, default=False)
    transfer_id = db.Column(db.BigInteger, db.ForeignKey('transfers.id'), nullable=True)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    warehouse_from = db.relationship('Warehouse', foreign_keys=[warehouse_a_id], lazy='select')
    warehouse_to = db.relationship('Warehouse', foreign_keys=[warehouse_b_id], lazy='select')
    transfer = db.relationship('Transfer', lazy='select')
    details = db.relationship('GuideDetail', backref='guide', lazy='dynamic', cascade='all, delete-orphan')
    creator = db.relationship('User', foreign_keys=[created_by], lazy='select')
    updater = db.relationship('User', foreign_keys=[updated_by], lazy='select')


class GuideDetail(db.Model):
    __tablename__ = 'guide_details'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    guide_id = db.Column(db.BigInteger, db.ForeignKey('guides.id'), nullable=False)
    warehouse_a_id = db.Column(db.BigInteger, db.ForeignKey('warehouses.id'), nullable=True)
    warehouse_b_id = db.Column(db.BigInteger, db.ForeignKey('warehouses.id'), nullable=True)
    buy_item_id = db.Column(db.BigInteger, db.ForeignKey('buy_details.id'), nullable=True)
    item_id = db.Column(db.BigInteger, db.ForeignKey('items.id'), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    cost = db.Column(db.Numeric(12, 2), nullable=True)
    price = db.Column(db.Numeric(12, 2), nullable=True)
    total = db.Column(db.Numeric(12, 2), nullable=True)
    stock = db.Column(db.Numeric(10, 2), nullable=True)
    unit_type_id = db.Column(db.BigInteger, db.ForeignKey('unit_types.id'), nullable=True)
    unit_value = db.Column(db.Numeric(10, 2), nullable=True)
    amount_unit = db.Column(db.Integer, nullable=True)
    supplier_id = db.Column(db.BigInteger, db.ForeignKey('suppliers.id'), nullable=True)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    item = db.relationship('Item', lazy='select')
    supplier = db.relationship('Supplier', lazy='select')
    unit_type = db.relationship('UnitType', lazy='select')
    warehouse_from = db.relationship('Warehouse', foreign_keys=[warehouse_a_id], lazy='select')
    warehouse_to = db.relationship('Warehouse', foreign_keys=[warehouse_b_id], lazy='select')
    buy_item = db.relationship('BuyDetail', lazy='select')
    creator = db.relationship('User', foreign_keys=[created_by], lazy='select')
    updater = db.relationship('User', foreign_keys=[updated_by], lazy='select')
