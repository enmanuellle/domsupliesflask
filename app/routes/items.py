from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import (
    Item, Brand, Category, Color, ModelItem, UnitType, Supplier,
    WarehouseDetail, Warehouse, ItemImage, ItemSupplier, ItemUnitType
)
from sqlalchemy import func
from datetime import datetime
import os
import uuid

items_bp = Blueprint('items', __name__)


@items_bp.route('/')
@login_required
@permission_required('items.index')
def index():
    search = request.args.get('search', '')
    supplier_id = request.args.get('supplier_id', '')
    category_id = request.args.get('category_id', '')
    brand_id = request.args.get('brand_id', '')

    query = Item.query.filter(Item.deleted_at.is_(None))

    if search:
        query = query.filter(
            db.or_(
                Item.code.ilike(f'%{search}%'),
                Item.barcode.ilike(f'%{search}%'),
                Item.short_description.ilike(f'%{search}%')
            )
        )
    if supplier_id:
        query = query.join(ItemSupplier).filter(ItemSupplier.supplier_id == supplier_id)
    if category_id:
        query = query.filter(Item.category_id == category_id)
    if brand_id:
        query = query.filter(Item.brand_id == brand_id)

    page = request.args.get('page', 1, type=int)
    per_page = current_app.config.get('ITEMS_PER_PAGE', 15)
    pagination = query.order_by(Item.id.desc()).paginate(page=page, per_page=per_page, error_out=False)
    items = pagination.items

    # Preload stock totals in ONE query
    item_ids = [i.id for i in items]
    if item_ids:
        stock_summary = db.session.query(
            WarehouseDetail.item_id,
            func.sum(WarehouseDetail.amount).label('total_stock')
        ).filter(
            WarehouseDetail.deleted_at.is_(None),
            WarehouseDetail.item_id.in_(item_ids)
        ).group_by(WarehouseDetail.item_id).all()
        stock_map = {s.item_id: float(s.total_stock or 0) for s in stock_summary}
    else:
        stock_map = {}

    for item in items:
        item.total_stock = stock_map.get(item.id, 0)

    brands = Brand.query.filter(Brand.deleted_at.is_(None)).order_by(Brand.brand).all()
    categories = Category.query.filter(Category.deleted_at.is_(None)).order_by(Category.category).all()
    suppliers = Supplier.query.filter(Supplier.deleted_at.is_(None)).order_by(Supplier.name).all()

    return render_template('items/index.html',
        items=items, pagination=pagination, search=search, brands=brands, categories=categories,
        suppliers=suppliers, supplier_id=supplier_id, category_id=category_id, brand_id=brand_id
    )


@items_bp.route('/create')
@login_required
@permission_required('items.create')
def create():
    brands = Brand.query.filter(Brand.deleted_at.is_(None)).order_by(Brand.brand).all()
    categories = Category.query.filter(Category.deleted_at.is_(None)).order_by(Category.category).all()
    colors = Color.query.filter(Color.deleted_at.is_(None)).order_by(Color.name).all()
    model_items = ModelItem.query.filter(ModelItem.deleted_at.is_(None)).order_by(ModelItem.model_item).all()
    unit_types = UnitType.query.filter(UnitType.deleted_at.is_(None)).order_by(UnitType.name).all()
    suppliers = Supplier.query.filter(Supplier.deleted_at.is_(None)).order_by(Supplier.name).all()
    return render_template('items/create.html',
        brands=brands, categories=categories, colors=colors,
        models=model_items, unit_types=unit_types, suppliers=suppliers
    )


@items_bp.route('/store', methods=['POST'])
@login_required
@permission_required('items.create')
def store():
    code = request.form.get('code', '').strip()
    name = request.form.get('name', '').strip()

    if not code or not name:
        flash('Código y nombre son requeridos.', 'danger')
        return redirect(url_for('items.create'))

    if Item.query.filter(Item.code == code, Item.deleted_at.is_(None)).first():
        flash('Este código ya existe.', 'danger')
        return redirect(url_for('items.create'))

    supplier_id = request.form.get('supplier_id')
    if not supplier_id:
        flash('El proveedor es requerido.', 'danger')
        return redirect(url_for('items.create'))

    item = Item(
        code=code,
        barcode=request.form.get('barcode', '').strip(),
        short_description=name,
        long_description=request.form.get('description', '').strip(),
        supplier_id=int(supplier_id),
        cost=float(request.form.get('cost', 0) or 0),
        shipping=float(request.form.get('shipping', 0) or 0),
        percentage_a=float(request.form.get('percentage_a', 0) or 0),
        price_1=float(request.form.get('price', 0) or 0),
        min_stock=float(request.form.get('min_stock', 0) or 0),
        weight=float(request.form.get('weight', 0) or 0),
        brand_id=request.form.get('brand_id') or None,
        category_id=request.form.get('category_id') or None,
        color_id=request.form.get('color_id') or None,
        model_items_id=request.form.get('model_id') or None,
    )

    # Calculate prices: price = (cost + shipping) / percentage
    shipping = float(item.shipping or 0)
    cost = float(item.cost or 0)
    base = cost + shipping
    if base and item.percentage_a and float(item.percentage_a) > 0:
        item.price_1 = base / float(item.percentage_a)
    if base and item.percentage_b and float(item.percentage_b) > 0:
        item.price_2 = base / float(item.percentage_b)
    if base and item.percentage_c and float(item.percentage_c) > 0:
        item.price_3 = base / float(item.percentage_c)

    set_audit_fields(item, is_create=True)
    db.session.add(item)
    db.session.flush()

    # Assign suppliers
    supplier_ids = request.form.getlist('suppliers')
    for sid in supplier_ids:
        item_supplier = ItemSupplier(item_id=item.id, supplier_id=int(sid))
        db.session.add(item_supplier)

    # Assign unit types
    unit_type_ids = request.form.getlist('unit_types')
    unit_values = request.form.getlist('unit_values')
    for i, utid in enumerate(unit_type_ids):
        value = float(unit_values[i]) if i < len(unit_values) and unit_values[i] else 1
        item_ut = ItemUnitType(item_id=item.id, unit_type_id=int(utid), unit_value=value)
        db.session.add(item_ut)

    # Handle images
    images = request.files.getlist('images')
    upload_dir = os.path.join(current_app.config.get('UPLOAD_FOLDER', 'app/static/uploads'), 'imgitems')
    os.makedirs(upload_dir, exist_ok=True)
    for img in images:
        if img and img.filename:
            ext = os.path.splitext(img.filename)[1]
            timestamp = int(datetime.utcnow().timestamp())
            filename = f"{timestamp}_{uuid.uuid4().hex[:16]}{ext}"
            filepath = os.path.join(upload_dir, filename)
            img.save(filepath)
            item_image = ItemImage(
                item_id=item.id,
                file_name=filename,
            )
            set_audit_fields(item_image, is_create=True)
            db.session.add(item_image)

    db.session.commit()
    flash('Producto creado exitosamente.', 'success')
    return redirect(url_for('items.show', id=item.id))


@items_bp.route('/<int:id>/edit')
@login_required
@permission_required('items.update')
def edit(id):
    item = Item.query.get_or_404(id)
    brands = Brand.query.filter(Brand.deleted_at.is_(None)).order_by(Brand.brand).all()
    categories = Category.query.filter(Category.deleted_at.is_(None)).order_by(Category.category).all()
    colors = Color.query.filter(Color.deleted_at.is_(None)).order_by(Color.name).all()
    model_items = ModelItem.query.filter(ModelItem.deleted_at.is_(None)).order_by(ModelItem.model_item).all()
    unit_types = UnitType.query.filter(UnitType.deleted_at.is_(None)).order_by(UnitType.name).all()
    suppliers = Supplier.query.filter(Supplier.deleted_at.is_(None)).order_by(Supplier.name).all()

    # Load item's unit types with names
    item_unit_types = db.session.query(ItemUnitType, UnitType).join(
        UnitType, ItemUnitType.unit_type_id == UnitType.id
    ).filter(
        ItemUnitType.item_id == id,
        db.or_(ItemUnitType.deleted_at.is_(None), ItemUnitType.deleted_at == None)
    ).all()

    return render_template('items/edit.html',
        item=item, brands=brands, categories=categories, colors=colors,
        models=model_items, unit_types=unit_types, suppliers=suppliers,
        item_unit_types=item_unit_types,
    )


@items_bp.route('/<int:id>')
@login_required
@permission_required('items.show')
def show(id):
    item = Item.query.get_or_404(id)
    images = ItemImage.query.filter_by(item_id=id).all()

    # Item suppliers
    item_suppliers = db.session.query(ItemSupplier, Supplier).join(
        Supplier, ItemSupplier.supplier_id == Supplier.id
    ).filter(ItemSupplier.item_id == id).all()

    # Item unit types
    item_unit_types = db.session.query(ItemUnitType, UnitType).join(
        UnitType, ItemUnitType.unit_type_id == UnitType.id
    ).filter(ItemUnitType.item_id == id).all()

    # Warehouse stock
    stock_details = db.session.query(
        WarehouseDetail.warehouse_id,
        func.sum(WarehouseDetail.amount).label('total_amount')
    ).filter(
        WarehouseDetail.item_id == id,
        WarehouseDetail.deleted_at.is_(None)
    ).group_by(WarehouseDetail.warehouse_id).having(
        func.sum(WarehouseDetail.amount) != 0
    ).all()

    warehouse_ids = [s.warehouse_id for s in stock_details]
    warehouses_map = {w.id: w for w in Warehouse.query.filter(Warehouse.id.in_(warehouse_ids)).all()} if warehouse_ids else {}

    stock_info = []
    for s in stock_details:
        wh = warehouses_map.get(s.warehouse_id)
        if wh:
            stock_info.append({
                'warehouse': wh,
                'amount': float(s.total_amount or 0),
                'cost': float(item.cost or 0) * float(s.total_amount or 0),
            })

    # Load related for display
    brands = Brand.query.filter(Brand.deleted_at.is_(None)).order_by(Brand.brand).all()
    categories = Category.query.filter(Category.deleted_at.is_(None)).order_by(Category.category).all()
    colors = Color.query.filter(Color.deleted_at.is_(None)).order_by(Color.name).all()
    model_items_list = ModelItem.query.filter(ModelItem.deleted_at.is_(None)).order_by(ModelItem.model_item).all()
    unit_types = UnitType.query.filter(UnitType.deleted_at.is_(None)).order_by(UnitType.name).all()
    suppliers = Supplier.query.filter(Supplier.deleted_at.is_(None)).order_by(Supplier.name).all()

    return render_template('items/show.html',
        item=item, images=images, item_suppliers=item_suppliers,
        item_unit_types=item_unit_types, stock_info=stock_info,
        brands=brands, categories=categories, colors=colors,
        model_items=model_items_list, unit_types=unit_types, suppliers=suppliers
    )


@items_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('items.update')
def update(id):
    item = Item.query.get_or_404(id)
    item.code = request.form.get('code', item.code).strip()
    item.barcode = request.form.get('barcode', item.barcode or '').strip()
    item.barcode2 = request.form.get('barcode2', item.barcode2 or '').strip()
    item.short_description = request.form.get('name', item.short_description or '').strip()
    item.long_description = request.form.get('description', item.long_description or '').strip()
    item.cost = float(request.form.get('cost', item.cost) or 0)
    item.long = float(request.form.get('long', item.long) or 0) or None
    item.width = float(request.form.get('width', item.width) or 0) or None
    item.high = float(request.form.get('high', item.high) or 0) or None
    item.shipping_rate = float(request.form.get('shipping_rate', item.shipping_rate) or 0) or None
    # Calculate shipping from dimensions if available
    l = float(item.long or 0)
    w = float(item.width or 0)
    h = float(item.high or 0)
    sr = float(item.shipping_rate or 0)
    if l > 0 and w > 0 and h > 0 and sr > 0:
        vol = (l * w * h) / 1728
        item.shipping = round(vol * sr, 2)
    else:
        item.shipping = float(request.form.get('shipping', item.shipping) or 0)
    item.percentage_a = float(request.form.get('percentage_a', item.percentage_a) or 0)
    item.percentage_b = float(request.form.get('percentage_b', item.percentage_b) or 0)
    item.percentage_c = float(request.form.get('percentage_c', item.percentage_c) or 0)
    item.min_stock = float(request.form.get('min_stock', item.min_stock) or 0)
    item.weight = float(request.form.get('weight', item.weight) or 0)
    item.supplier_id = request.form.get('supplier_id') or item.supplier_id
    item.brand_id = request.form.get('brand_id') or item.brand_id
    item.category_id = request.form.get('category_id') or item.category_id
    item.color_id = request.form.get('color_id') or item.color_id
    item.model_items_id = request.form.get('model_id') or item.model_items_id

    # Recalculate prices: price = (cost + shipping) / percentage
    shipping = float(item.shipping or 0)
    cost = float(item.cost or 0)
    base = cost + shipping
    if base and item.percentage_a and float(item.percentage_a) > 0:
        item.price_1 = base / float(item.percentage_a)
    if base and item.percentage_b and float(item.percentage_b) > 0:
        item.price_2 = base / float(item.percentage_b)
    if base and item.percentage_c and float(item.percentage_c) > 0:
        item.price_3 = base / float(item.percentage_c)

    # Update suppliers
    ItemSupplier.query.filter_by(item_id=id).delete()
    supplier_ids = request.form.getlist('suppliers')
    for sid in supplier_ids:
        db.session.add(ItemSupplier(item_id=id, supplier_id=int(sid)))

    # Update unit types — simpler approach: delete all and recreate
    # First collect all submitted rows
    ut_ids = request.form.getlist('ut_ids')
    ut_unit_type_ids = request.form.getlist('ut_unit_type_ids')
    ut_unit_values = request.form.getlist('ut_unit_values')
    ut_costs = request.form.getlist('ut_costs')
    ut_pct_a = request.form.getlist('ut_pct_a')
    ut_prices_1 = request.form.getlist('ut_prices_1')
    ut_shippings = request.form.getlist('ut_shippings')
    ut_defaults = request.form.getlist('ut_defaults')

    # Delete existing unit types for this item
    ItemUnitType.query.filter_by(item_id=id).delete()
    db.session.flush()

    # Create all from form data
    for i, utid in enumerate(ut_unit_type_ids):
        if not utid:
            continue
        uv = float(ut_unit_values[i]) if i < len(ut_unit_values) and ut_unit_values[i] else 1
        c = float(ut_costs[i]) if i < len(ut_costs) and ut_costs[i] else 0
        pa = float(ut_pct_a[i]) if i < len(ut_pct_a) and ut_pct_a[i] else 0
        p1 = float(ut_prices_1[i]) if i < len(ut_prices_1) and ut_prices_1[i] else 0
        sh = float(ut_shippings[i]) if i < len(ut_shippings) and ut_shippings[i] else 0
        is_def = str(i) in ut_defaults

        new_iut = ItemUnitType(
            item_id=id, unit_type_id=int(utid), unit_value=uv,
            cost=c, percentage_a=pa, price_1=p1, shipping=sh, is_default=is_def,
        )
        db.session.add(new_iut)

    # Handle new images
    images = request.files.getlist('images')
    upload_dir = os.path.join(current_app.config.get('UPLOAD_FOLDER', 'app/static/uploads'), 'imgitems')
    os.makedirs(upload_dir, exist_ok=True)
    for img in images:
        if img and img.filename:
            ext = os.path.splitext(img.filename)[1]
            timestamp = int(datetime.utcnow().timestamp())
            filename = f"{timestamp}_{uuid.uuid4().hex[:16]}{ext}"
            filepath = os.path.join(upload_dir, filename)
            img.save(filepath)
            item_image = ItemImage(
                item_id=id,
                file_name=filename,
            )
            set_audit_fields(item_image, is_create=True)
            db.session.add(item_image)

    set_audit_fields(item)
    db.session.commit()
    flash('Producto actualizado.', 'success')
    return redirect(url_for('items.show', id=id))


@items_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('items.destroy')
def destroy(id):
    item = Item.query.get_or_404(id)
    item.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Producto eliminado.', 'success')
    return redirect(url_for('items.index'))


@items_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('items.update')
def restore(id):
    item = Item.query.get_or_404(id)
    item.deleted_at = None
    db.session.commit()
    flash('Producto restaurado.', 'success')
    return redirect(url_for('items.index'))


@items_bp.route('/image/<int:image_id>/destroy', methods=['POST'])
@login_required
@permission_required('items.update')
def destroy_image(image_id):
    image = ItemImage.query.get_or_404(image_id)
    item_id = image.item_id
    # Delete the physical file
    upload_dir = os.path.join(current_app.config.get('UPLOAD_FOLDER', 'app/static/uploads'), 'imgitems')
    filepath = os.path.join(upload_dir, image.file_name)
    if os.path.exists(filepath):
        os.remove(filepath)
    db.session.delete(image)
    db.session.commit()
    flash('Imagen eliminada.', 'success')
    return redirect(url_for('items.show', id=item_id))


@items_bp.route('/image/<int:image_id>/primary', methods=['POST'])
@login_required
@permission_required('items.update')
def set_primary_image(image_id):
    image = ItemImage.query.get_or_404(image_id)
    item_id = image.item_id
    # Move selected image to be first (lowest id) by swapping file_names with the first image
    first_image = ItemImage.query.filter_by(item_id=item_id).order_by(ItemImage.id).first()
    if first_image and first_image.id != image.id:
        first_image.file_name, image.file_name = image.file_name, first_image.file_name
        db.session.commit()
    flash('Imagen principal actualizada.', 'success')
    return redirect(url_for('items.show', id=item_id))


@items_bp.route('/api/search')
@login_required
def api_search():
    """AJAX endpoint for item search (used in buys, transfers, etc.)"""
    q = request.args.get('q', '').strip()
    if len(q) < 2:
        return jsonify([])

    items = Item.query.filter(
        Item.deleted_at.is_(None),
        db.or_(
            Item.code.ilike(f'%{q}%'),
            Item.barcode.ilike(f'%{q}%'),
            Item.short_description.ilike(f'%{q}%')
        )
    ).limit(20).all()

    return jsonify([{
        'id': i.id,
        'code': i.code,
        'barcode': i.barcode,
        'description': i.short_description or '',
        'cost': float(i.cost or 0),
        'shipping': float(i.shipping or 0),
        'percentage': float(i.percentage_a or 0),
        'price': float(i.price_1 or 0),
        'weight': float(i.weight or 0),
    } for i in items])


@items_bp.route('/<int:id>/unit_types')
@login_required
def api_item_unit_types(id):
    """AJAX: Get unit types assigned to a specific item with pricing."""
    item_uts = db.session.query(ItemUnitType, UnitType).join(
        UnitType, ItemUnitType.unit_type_id == UnitType.id
    ).filter(
        ItemUnitType.item_id == id,
        db.or_(ItemUnitType.deleted_at.is_(None), ItemUnitType.deleted_at == None)
    ).all()

    return jsonify([{
        'id': iut.id,
        'unit_type_id': iut.unit_type_id,
        'unit_type_name': ut.name,
        'unit_value': float(iut.unit_value or 1),
        'cost': float(iut.cost or 0),
        'price_1': float(iut.price_1 or 0),
        'price_2': float(iut.price_2 or 0),
        'price_3': float(iut.price_3 or 0),
        'percentage_a': float(iut.percentage_a or 0),
        'shipping': float(iut.shipping or 0),
        'is_default': bool(iut.is_default),
        'price_per_unit': round(float(iut.price_1 or 0) / max(float(iut.unit_value or 1), 1), 2),
    } for iut, ut in item_uts])
