from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import (
    Buy, BuyDetail, Supplier, Item, Warehouse, WarehouseDetail,
    UnitType, ItemUnitType, ItemSupplier, Tax
)
from sqlalchemy import func
from datetime import datetime
import os, uuid

buys_bp = Blueprint('buys', __name__)


@buys_bp.route('/')
@login_required
@permission_required('buys.index')
def index():
    search = request.args.get('search', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')

    query = Buy.query.filter(Buy.deleted_at.is_(None))

    if search:
        query = query.join(Supplier).filter(
            db.or_(
                Supplier.name.ilike(f'%{search}%'),
                Buy.invoice_number.ilike(f'%{search}%')
            )
        )
    if date_from:
        query = query.filter(Buy.created_at >= datetime.strptime(date_from, '%Y-%m-%d'))
    if date_to:
        query = query.filter(Buy.created_at <= datetime.strptime(date_to, '%Y-%m-%d').replace(hour=23, minute=59, second=59))

    page = request.args.get('page', 1, type=int)
    pagination = query.order_by(Buy.id.desc()).paginate(page=page, per_page=15, error_out=False)
    buys = pagination.items

    # Preload totals in ONE query instead of N+1
    buy_ids = [b.id for b in buys]
    if buy_ids:
        totals = db.session.query(
            BuyDetail.buy_id,
            func.sum(BuyDetail.total).label('total_amount'),
            func.count().label('detail_count')
        ).filter(
            BuyDetail.buy_id.in_(buy_ids),
            BuyDetail.deleted_at.is_(None)
        ).group_by(BuyDetail.buy_id).all()
        totals_map = {t.buy_id: t for t in totals}
    else:
        totals_map = {}

    for buy in buys:
        t = totals_map.get(buy.id)
        buy.total_amount = float(t.total_amount or 0) if t else 0
        buy.detail_count = t.detail_count if t else 0

    return render_template('buys/index.html', buys=buys, pagination=pagination,
                           search=search, date_from=date_from, date_to=date_to)


@buys_bp.route('/create')
@login_required
@permission_required('buys.create')
def create():
    suppliers = Supplier.query.filter(Supplier.deleted_at.is_(None)).order_by(Supplier.name).all()
    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    return render_template('buys/create.html', suppliers=suppliers, warehouses=warehouses)


@buys_bp.route('/store', methods=['POST'])
@login_required
@permission_required('buys.create')
def store():
    supplier_id = request.form.get('supplier_id')
    if not supplier_id:
        flash('El proveedor es requerido.', 'danger')
        return redirect(url_for('buys.create'))

    buy = Buy(
        supplier_id=int(supplier_id),
        warehouse_id=request.form.get('warehouse_id') or None,
        invoice_number=request.form.get('invoice_number', '').strip(),
        document_number=request.form.get('document_number', '').strip(),
        observation=request.form.get('observation', '').strip(),
    )
    set_audit_fields(buy, is_create=True)
    db.session.add(buy)
    db.session.commit()
    flash('Compra creada. Agregue productos.', 'success')
    return redirect(url_for('buys.show', id=buy.id))


@buys_bp.route('/<int:id>')
@login_required
@permission_required('buys.show')
def show(id):
    buy = Buy.query.get_or_404(id)
    details = BuyDetail.query.filter_by(buy_id=id).filter(BuyDetail.deleted_at.is_(None)).all()

    # Enrich details with item and unit type info
    item_ids = list(set(d.item_id for d in details))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}

    ut_ids = list(set(d.unit_type_id for d in details if d.unit_type_id))
    ut_map = {u.id: u for u in UnitType.query.filter(UnitType.id.in_(ut_ids)).all()} if ut_ids else {}

    for d in details:
        d.item = items_map.get(d.item_id)
        d.unit_type_name = ut_map[d.unit_type_id].name if d.unit_type_id and d.unit_type_id in ut_map else 'Unidad'

    # Totals
    total = sum(float(d.total or 0) for d in details)

    from datetime import date
    return render_template('buys/show.html',
        buy=buy, details=details, total=total, today=date.today(),
    )


@buys_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('buys.update')
def update(id):
    buy = Buy.query.get_or_404(id)
    buy.supplier_id = request.form.get('supplier_id', buy.supplier_id)
    buy.invoice_number = request.form.get('invoice_number', buy.invoice_number or '').strip()
    buy.tax_id = request.form.get('tax_id') or buy.tax_id
    buy.observation = request.form.get('observation', buy.observation or '').strip()
    buy.status = request.form.get('status', buy.status)
    set_audit_fields(buy)
    db.session.commit()
    flash('Compra actualizada.', 'success')
    return redirect(url_for('buys.show', id=id))


@buys_bp.route('/<int:id>/store_product', methods=['POST'])
@login_required
@permission_required('buys.update')
def store_product(id):
    """Add a product detail to a buy order."""
    buy = Buy.query.get_or_404(id)
    item_id = request.form.get('item_id')
    warehouse_id = request.form.get('warehouse_id')

    if not item_id or not warehouse_id:
        flash('Producto y almacén son requeridos.', 'danger')
        return redirect(url_for('buys.show', id=id))

    item = Item.query.get_or_404(int(item_id))

    amount_unit = float(request.form.get('amount_unit', 1) or 1)
    unit_type_id = request.form.get('unit_type_id')
    unit_value = 1.0

    # Get unit type conversion value and pricing from ItemUnitType
    item_ut = None
    if unit_type_id:
        item_ut = ItemUnitType.query.filter_by(
            item_id=item.id, unit_type_id=int(unit_type_id)
        ).first()
        if item_ut:
            unit_value = float(item_ut.unit_value or 1)

    # Received quantity (may differ from purchased: promo, shortage)
    received_qty = float(request.form.get('received_qty', amount_unit) or amount_unit)
    amount = received_qty * unit_value  # Actual units going to inventory

    # Get cost from ItemUnitType if available, otherwise from form/item
    if item_ut and item_ut.cost:
        cost = float(item_ut.cost)
    else:
        cost = float(request.form.get('cost', item.cost) or 0)
    shipping = float(item_ut.shipping if item_ut and item_ut.shipping else (item.shipping or 0))
    # Cost is based on what was PAID (amount_unit), not what was received
    cost_unit = cost * amount_unit
    total = cost_unit

    # Lot and expiration
    lot_number = request.form.get('lot_number', '').strip() or None
    exp_date_str = request.form.get('expiration_date', '')
    expiration_date = datetime.strptime(exp_date_str, '%Y-%m-%d').date() if exp_date_str else None

    detail = BuyDetail(
        buy_id=id,
        item_id=item.id,
        warehouse_id=int(warehouse_id),
        unit_type_id=int(unit_type_id) if unit_type_id else None,
        supplier_id=buy.supplier_id,
        amount_unit=amount_unit,
        unit_value=unit_value,
        amount=amount,
        cost=cost,
        cost_unit=cost_unit,
        total=total,
        lot_number=lot_number,
        expiration_date=expiration_date,
    )
    set_audit_fields(detail, is_create=True)
    db.session.add(detail)

    # Add stock to warehouse
    warehouse_detail = WarehouseDetail(
        warehouse_id=int(warehouse_id),
        item_id=item.id,
        amount=amount,
        buy_id=buy.id,
        unit_type_id=int(unit_type_id) if unit_type_id else None,
        unit_value=unit_value,
        amount_unit=amount_unit,
        supplier_id=buy.supplier_id,
        lot_number=lot_number,
        expiration_date=expiration_date,
    )
    set_audit_fields(warehouse_detail, is_create=True)
    db.session.add(warehouse_detail)

    # Recalculate item unit cost from purchase
    # If buying by bulto ($20 for 20 units), unit cost = $20/20 = $1.00
    unit_cost = cost / unit_value if unit_value > 0 else cost
    item.cost = unit_cost
    if shipping != float(item.shipping or 0):
        item.shipping = shipping

    # Also update the ItemUnitType cost if it exists
    if item_ut:
        item_ut.cost = cost  # Store the full unit type cost (e.g., $20 per bulto)

    # Recalculate item prices based on new unit cost: price = (cost + shipping) / percentage
    cost_val = float(item.cost or 0)
    ship_val = float(item.shipping or 0)
    base_val = cost_val + ship_val
    if base_val and item.percentage_a and float(item.percentage_a) > 0:
        item.price_1 = base_val / float(item.percentage_a)
    if base_val and item.percentage_b and float(item.percentage_b) > 0:
        item.price_2 = base_val / float(item.percentage_b)
    if base_val and item.percentage_c and float(item.percentage_c) > 0:
        item.price_3 = base_val / float(item.percentage_c)

    db.session.commit()
    flash('Producto agregado a la compra.', 'success')
    return redirect(url_for('buys.show', id=id))


@buys_bp.route('/<int:id>/update_row/<int:detail_id>', methods=['POST'])
@login_required
@permission_required('buys.update')
def update_row(id, detail_id):
    """Update a buy detail row."""
    detail = BuyDetail.query.get_or_404(detail_id)
    if detail.buy_id != id:
        flash('Detalle no pertenece a esta compra.', 'danger')
        return redirect(url_for('buys.show', id=id))

    old_amount = float(detail.amount or 0)

    amount_unit = float(request.form.get('amount_unit', detail.amount_unit) or 1)
    unit_value = float(detail.unit_value or 1)
    new_amount = amount_unit * unit_value

    cost = float(request.form.get('cost', detail.cost) or 0)
    shipping = float(request.form.get('shipping', detail.shipping) or 0)
    total = (cost + shipping) * new_amount

    # Update warehouse stock difference
    amount_diff = new_amount - old_amount
    if amount_diff != 0:
        warehouse_adj = WarehouseDetail(
            warehouse_id=detail.warehouse_id,
            item_id=detail.item_id,
            amount=amount_diff,
            buy_detail_id=detail.id,
        )
        set_audit_fields(warehouse_adj, is_create=True)
        db.session.add(warehouse_adj)

    detail.amount_unit = amount_unit
    detail.amount = new_amount
    detail.cost = cost
    detail.shipping = shipping
    detail.total = total
    set_audit_fields(detail)
    db.session.commit()
    flash('Detalle actualizado.', 'success')
    return redirect(url_for('buys.show', id=id))


@buys_bp.route('/<int:id>/destroy_detail/<int:detail_id>', methods=['POST'])
@login_required
@permission_required('buys.update')
def destroy_detail(id, detail_id):
    """Soft delete a buy detail and reverse warehouse stock."""
    detail = BuyDetail.query.get_or_404(detail_id)
    if detail.buy_id != id:
        flash('Detalle no pertenece a esta compra.', 'danger')
        return redirect(url_for('buys.show', id=id))

    # Reverse warehouse stock
    reverse = WarehouseDetail(
        warehouse_id=detail.warehouse_id,
        item_id=detail.item_id,
        amount=-float(detail.amount or 0),
        buy_detail_id=detail.id,
    )
    set_audit_fields(reverse, is_create=True)
    db.session.add(reverse)

    detail.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Detalle eliminado y stock revertido.', 'success')
    return redirect(url_for('buys.show', id=id))


@buys_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('buys.destroy')
def destroy(id):
    buy = Buy.query.get_or_404(id)

    # Reverse all detail stock
    details = BuyDetail.query.filter_by(buy_id=id).filter(BuyDetail.deleted_at.is_(None)).all()
    for detail in details:
        reverse = WarehouseDetail(
            warehouse_id=detail.warehouse_id,
            item_id=detail.item_id,
            amount=-float(detail.amount or 0),
            buy_detail_id=detail.id,
        )
        set_audit_fields(reverse, is_create=True)
        db.session.add(reverse)
        detail.deleted_at = datetime.utcnow()

    buy.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Compra eliminada y stock revertido.', 'success')
    return redirect(url_for('buys.index'))


@buys_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('buys.update')
def restore(id):
    buy = Buy.query.get_or_404(id)
    buy.deleted_at = None
    db.session.commit()
    flash('Compra restaurada.', 'success')
    return redirect(url_for('buys.index'))


@buys_bp.route('/<int:id>/upload_invoice', methods=['POST'])
@login_required
@permission_required('buys.update')
def upload_invoice(id):
    """Upload or replace invoice photo for a buy."""
    buy = Buy.query.get_or_404(id)
    file = request.files.get('invoice_photo')

    if not file or not file.filename:
        flash('Seleccione un archivo.', 'danger')
        return redirect(url_for('buys.show', id=id))

    upload_dir = os.path.join(current_app.config.get('UPLOAD_FOLDER', 'app/static/uploads'), 'buy_invoices')
    os.makedirs(upload_dir, exist_ok=True)

    # Delete old file if exists
    if buy.file_url:
        old_path = os.path.join(upload_dir, buy.file_url)
        if os.path.exists(old_path):
            os.remove(old_path)

    # Save new file
    ext = os.path.splitext(file.filename)[1].lower()
    filename = f"buy_{id}_{uuid.uuid4().hex[:8]}{ext}"
    file.save(os.path.join(upload_dir, filename))

    buy.file_url = filename
    set_audit_fields(buy)
    db.session.commit()
    flash('Foto de factura guardada.', 'success')
    return redirect(url_for('buys.show', id=id))


@buys_bp.route('/productstobuy')
@login_required
@permission_required('buys.productstobuy')
def productstobuy():
    search = request.args.get('search', '').strip()
    warehouse_id = request.args.get('warehouse_id', '')
    page = request.args.get('page', 1, type=int)
    per_page = 20

    # Get stock totals grouped by item and warehouse
    stock_query = db.session.query(
        WarehouseDetail.item_id,
        WarehouseDetail.warehouse_id,
        func.sum(WarehouseDetail.amount).label('current_stock')
    ).filter(
        WarehouseDetail.deleted_at.is_(None)
    ).group_by(WarehouseDetail.item_id, WarehouseDetail.warehouse_id)

    if warehouse_id:
        stock_query = stock_query.filter(WarehouseDetail.warehouse_id == int(warehouse_id))

    stock_rows = stock_query.all()

    # Get all items with min_stock > 0
    items_map = {}
    items_query = Item.query.filter(Item.deleted_at.is_(None), Item.min_stock > 0)
    if search:
        items_query = items_query.filter(
            db.or_(
                Item.code.ilike(f'%{search}%'),
                Item.short_description.ilike(f'%{search}%')
            )
        )
    for item in items_query.all():
        items_map[item.id] = item

    # Get warehouses map
    warehouses_all = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    warehouses_map = {w.id: w for w in warehouses_all}

    # Preload suppliers for all items in ONE query
    all_item_ids = list(items_map.keys())
    supplier_map = {}
    if all_item_ids:
        from app.models import Supplier as Sup
        item_suppliers = db.session.query(
            ItemSupplier.item_id, Sup.name
        ).join(Sup, ItemSupplier.supplier_id == Sup.id
        ).filter(ItemSupplier.item_id.in_(all_item_ids)).all()
        for is_row in item_suppliers:
            if is_row.item_id not in supplier_map:
                supplier_map[is_row.item_id] = is_row.name

    # Build products to buy list (only items below min stock)
    products_to_buy = []
    for row in stock_rows:
        item = items_map.get(row.item_id)
        if not item:
            continue
        current_stock = float(row.current_stock or 0)
        min_stock = float(item.min_stock or 0)
        if current_stock < min_stock:
            warehouse = warehouses_map.get(row.warehouse_id)
            products_to_buy.append({
                'code': item.code,
                'name': item.short_description or item.code,
                'warehouse_name': warehouse.name if warehouse else '',
                'current_stock': current_stock,
                'min_stock': min_stock,
                'quantity_to_buy': min_stock - current_stock,
                'suggested_supplier': supplier_map.get(item.id),
            })

    # Sort by quantity_to_buy descending (most urgent first)
    products_to_buy.sort(key=lambda x: x['quantity_to_buy'], reverse=True)

    # Manual pagination
    total = len(products_to_buy)
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = min(page, total_pages)
    start = (page - 1) * per_page
    paginated = products_to_buy[start:start + per_page]

    return render_template('buys/productstobuy.html',
        products_to_buy=paginated,
        warehouses=warehouses_all,
        page=page,
        total_pages=total_pages,
        total=total,
        search=search,
        warehouse_id=warehouse_id,
    )
