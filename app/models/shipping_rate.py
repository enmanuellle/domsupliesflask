from app.extensions import db
from datetime import datetime


class ShippingRate(db.Model):
    __tablename__ = 'shipping_rates'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    rate = db.Column(db.Numeric(10, 2), nullable=False)
    supplier_id = db.Column(db.BigInteger, db.ForeignKey('suppliers.id'), nullable=True)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def zone(self):
        return self.supplier.name if self.supplier else ''

    @property
    def price(self):
        return self.rate or 0

    supplier = db.relationship('Supplier', lazy='select')
    creator = db.relationship('User', foreign_keys=[created_by], lazy='select')
    updater = db.relationship('User', foreign_keys=[updated_by], lazy='select')
