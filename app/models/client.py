from app.extensions import db
from datetime import datetime


class Client(db.Model):
    __tablename__ = 'clients'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    client_type = db.Column(db.String(50), nullable=True)
    document_number = db.Column(db.String(100), nullable=True)
    name = db.Column(db.String(255), nullable=False)
    email = db.Column(db.String(255), nullable=True)
    phone = db.Column(db.String(50), nullable=True)
    address = db.Column(db.Text, nullable=True)
    website = db.Column(db.String(255), nullable=True)
    zip_code = db.Column(db.String(20), nullable=True)
    country_id = db.Column(db.BigInteger, db.ForeignKey('countries.id'), nullable=True)
    credit = db.Column(db.String(10), nullable=True)
    credit_amount = db.Column(db.Numeric(12, 2), nullable=True)
    observation = db.Column(db.Text, nullable=True)
    warehouse_id = db.Column(db.BigInteger, db.ForeignKey('warehouses.id'), nullable=True)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    country = db.relationship('Country', lazy='select')
    warehouse = db.relationship('Warehouse', lazy='select')
    creator = db.relationship('User', foreign_keys=[created_by], lazy='select')
    updater = db.relationship('User', foreign_keys=[updated_by], lazy='select')
