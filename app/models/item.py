from app.extensions import db
from datetime import datetime
import json


class Item(db.Model):
    __tablename__ = 'items'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    supplier_id = db.Column(db.BigInteger, db.ForeignKey('suppliers.id'), nullable=True)
    category_id = db.Column(db.BigInteger, db.ForeignKey('categories.id'), nullable=True)
    brand_id = db.Column(db.BigInteger, db.ForeignKey('brands.id'), nullable=True)
    model_items_id = db.Column(db.BigInteger, db.ForeignKey('model_items.id'), nullable=True)
    color_id = db.Column(db.BigInteger, db.ForeignKey('colors.id'), nullable=True)
    long = db.Column(db.Numeric(10, 2), nullable=True)
    width = db.Column(db.Numeric(10, 2), nullable=True)
    high = db.Column(db.Numeric(10, 2), nullable=True)
    measure_id = db.Column(db.BigInteger, db.ForeignKey('measures.id'), nullable=True)
    weight = db.Column(db.Numeric(10, 2), nullable=True)
    weight_id = db.Column(db.BigInteger, db.ForeignKey('weight.id'), nullable=True)
    packing = db.Column(db.String(255), nullable=True)
    packing_quantity = db.Column(db.Integer, nullable=True)
    code = db.Column(db.String(100), nullable=True)
    barcode = db.Column(db.String(255), nullable=True)
    barcode2 = db.Column(db.String(255), nullable=True)
    short_description = db.Column(db.String(500), nullable=True)
    long_description = db.Column(db.Text, nullable=True)
    unit = db.Column(db.String(50), nullable=True)
    min_stock = db.Column(db.Integer, nullable=True, default=0)
    cost = db.Column(db.Numeric(12, 2), nullable=True, default=0)
    percentage_a = db.Column(db.Numeric(10, 4), nullable=True)
    percentage_b = db.Column(db.Numeric(10, 4), nullable=True)
    percentage_c = db.Column(db.Numeric(10, 4), nullable=True)
    price_1 = db.Column(db.Numeric(12, 2), nullable=True, default=0)
    price_2 = db.Column(db.Numeric(12, 2), nullable=True, default=0)
    price_3 = db.Column(db.Numeric(12, 2), nullable=True, default=0)
    min_price_2 = db.Column(db.Numeric(12, 2), nullable=True)
    shipping_rate = db.Column(db.Numeric(10, 2), nullable=True)
    shipping = db.Column(db.Numeric(12, 2), nullable=True, default=0)
    tax_id = db.Column(db.BigInteger, db.ForeignKey('taxes.id'), nullable=True)
    status = db.Column(db.String(20), nullable=True, default='active')
    search_keywords = db.Column(db.Text, nullable=True)  # JSON array stored as text
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    supplier = db.relationship('Supplier', foreign_keys=[supplier_id], lazy='select')
    category = db.relationship('Category', foreign_keys=[category_id], lazy='select')
    brand = db.relationship('Brand', foreign_keys=[brand_id], lazy='select')
    color = db.relationship('Color', foreign_keys=[color_id], lazy='select')
    model_item_ref = db.relationship('ModelItem', foreign_keys=[model_items_id], lazy='select')
    measure_unit = db.relationship('Measure', foreign_keys=[measure_id], lazy='select')
    weight_unit = db.relationship('Weight', foreign_keys=[weight_id], lazy='select')
    tax = db.relationship('Tax', foreign_keys=[tax_id], lazy='select')
    images = db.relationship('ItemImage', backref='item', lazy='select', cascade='all, delete-orphan')
    item_unit_types = db.relationship('ItemUnitType', backref='item', lazy='select')
    warehouse_details = db.relationship('WarehouseDetail', backref='item', lazy='dynamic')
    buy_details = db.relationship('BuyDetail', backref='item', lazy='dynamic')
    transfer_details = db.relationship('TransferDetail', backref='item_rel', lazy='dynamic')
    creator = db.relationship('User', foreign_keys=[created_by], lazy='select')
    updater = db.relationship('User', foreign_keys=[updated_by], lazy='select')

    @property
    def name(self):
        return self.short_description or self.code or ''

    @property
    def price(self):
        return self.price_1 or 0

    @property
    def description(self):
        return self.short_description or ''

    @property
    def percentage(self):
        return self.percentage_a or 0

    @property
    def model(self):
        return self.model_item_ref

    @property
    def model_item_id(self):
        return self.model_items_id

    @property
    def model_id(self):
        return self.model_items_id

    @property
    def unit_type(self):
        uts = self.item_unit_types
        return uts[0].unit_type if uts else None

    @property
    def unit_type_id(self):
        uts = self.item_unit_types
        return uts[0].unit_type_id if uts else None

    @property
    def stocks(self):
        return []

    @property
    def expiration_date(self):
        return None

    @property
    def first_image(self):
        import os
        imgs = self.images
        if imgs and isinstance(imgs, list) and len(imgs) > 0:
            fname = imgs[0].file_name
            # Verify file exists physically
            base_dir = os.path.dirname(os.path.abspath(__file__))
            filepath = os.path.join(base_dir, '..', 'static', 'uploads', 'imgitems', fname)
            if os.path.exists(filepath):
                return fname
        return None

    @property
    def keywords_list(self):
        if self.search_keywords:
            try:
                return json.loads(self.search_keywords)
            except (json.JSONDecodeError, TypeError):
                return []
        return []


class ItemImage(db.Model):
    __tablename__ = 'item_images'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    file_name = db.Column(db.String(500), nullable=False)
    item_id = db.Column(db.BigInteger, db.ForeignKey('items.id'), nullable=False)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ItemSupplier(db.Model):
    __tablename__ = 'item_supplier'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    item_id = db.Column(db.BigInteger, db.ForeignKey('items.id'), nullable=False)
    supplier_id = db.Column(db.BigInteger, db.ForeignKey('suppliers.id'), nullable=False)
    price_1 = db.Column(db.Numeric(12, 2), nullable=True)
    price_2 = db.Column(db.Numeric(12, 2), nullable=True)
    price_3 = db.Column(db.Numeric(12, 2), nullable=True)
    cost = db.Column(db.Numeric(12, 2), nullable=True)
    percentage_a = db.Column(db.Numeric(10, 4), nullable=True)
    percentage_b = db.Column(db.Numeric(10, 4), nullable=True)
    percentage_c = db.Column(db.Numeric(10, 4), nullable=True)
    unit_type_id = db.Column(db.BigInteger, db.ForeignKey('unit_types.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    item = db.relationship('Item', lazy='select')
    supplier = db.relationship('Supplier', lazy='select')
    unit_type = db.relationship('UnitType', lazy='select')


class ItemUnitType(db.Model):
    __tablename__ = 'item_unit_type'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    item_id = db.Column(db.BigInteger, db.ForeignKey('items.id'), nullable=False)
    unit_type_id = db.Column(db.BigInteger, db.ForeignKey('unit_types.id'), nullable=False)
    unit_value = db.Column(db.Numeric(10, 2), nullable=True)
    price_1 = db.Column(db.Numeric(12, 2), nullable=True)
    price_2 = db.Column(db.Numeric(12, 2), nullable=True)
    price_3 = db.Column(db.Numeric(12, 2), nullable=True)
    cost = db.Column(db.Numeric(12, 2), nullable=True)
    percentage_a = db.Column(db.Numeric(10, 4), nullable=True)
    percentage_b = db.Column(db.Numeric(10, 4), nullable=True)
    percentage_c = db.Column(db.Numeric(10, 4), nullable=True)
    shipping = db.Column(db.Numeric(12, 2), nullable=True)
    measure_id = db.Column(db.BigInteger, db.ForeignKey('measures.id'), nullable=True)
    long = db.Column(db.Numeric(10, 2), nullable=True)
    width = db.Column(db.Numeric(10, 2), nullable=True)
    high = db.Column(db.Numeric(10, 2), nullable=True)
    shipping_rate = db.Column(db.Numeric(10, 2), nullable=True)
    show_price = db.Column(db.Boolean, default=False)
    is_default = db.Column(db.Boolean, default=False)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    unit_type = db.relationship('UnitType', lazy='select')
    measure = db.relationship('Measure', lazy='select')
