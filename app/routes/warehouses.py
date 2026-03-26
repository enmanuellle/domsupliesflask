from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, make_response
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import Warehouse, WarehouseDetail, Item
from sqlalchemy import func
from datetime import datetime

warehouses_bp = Blueprint('warehouses', __name__)


@warehouses_bp.route('/')
@login_required
@permission_required('warehouses.index')
def index():
    search = request.args.get('search', '')
    query = Warehouse.query.filter(Warehouse.deleted_at.is_(None))
    if search:
        query = query.filter(
            db.or_(
                Warehouse.name.ilike(f'%{search}%'),
                Warehouse.location.ilike(f'%{search}%')
            )
        )
    warehouses = query.order_by(Warehouse.id.desc()).all()

    # Calculate stock for each warehouse
    stock_summary = db.session.query(
        WarehouseDetail.warehouse_id,
        func.sum(WarehouseDetail.amount).label('total_amount'),
        func.count(func.distinct(WarehouseDetail.item_id)).label('item_count')
    ).filter(
        WarehouseDetail.deleted_at.is_(None)
    ).group_by(WarehouseDetail.warehouse_id).all()

    stock_map = {s.warehouse_id: s for s in stock_summary}
    for w in warehouses:
        s = stock_map.get(w.id)
        w.total_stock = float(s.total_amount or 0) if s else 0
        w.item_count = int(s.item_count or 0) if s else 0

    return render_template('warehouses/index.html', warehouses=warehouses, search=search)


@warehouses_bp.route('/create')
@login_required
@permission_required('warehouses.create')
def create():
    return render_template('warehouses/create.html')


@warehouses_bp.route('/store', methods=['POST'])
@login_required
@permission_required('warehouses.create')
def store():
    name = request.form.get('name', '').strip()
    if not name:
        flash('El nombre del almacén es requerido.', 'danger')
        return redirect(url_for('warehouses.create'))

    warehouse = Warehouse(
        name=name,
        location=request.form.get('location', '').strip(),
        description=request.form.get('description', '').strip(),
        price_type=request.form.get('price_type', '').strip(),
        type=request.form.get('type', '').strip(),
    )
    set_audit_fields(warehouse, is_create=True)
    db.session.add(warehouse)
    db.session.commit()
    flash('Almacén creado exitosamente.', 'success')
    return redirect(url_for('warehouses.show', id=warehouse.id))


@warehouses_bp.route('/<int:id>')
@login_required
@permission_required('warehouses.show')
def show(id):
    warehouse = Warehouse.query.get_or_404(id)
    search = request.args.get('search', '').strip()

    # Get stock details grouped by item
    stock_query = db.session.query(
        WarehouseDetail.item_id,
        func.sum(WarehouseDetail.amount).label('total_amount'),
        func.min(WarehouseDetail.expiration_date).label('nearest_expiry'),
    ).filter(
        WarehouseDetail.warehouse_id == id,
        WarehouseDetail.deleted_at.is_(None)
    ).group_by(WarehouseDetail.item_id).having(
        func.sum(WarehouseDetail.amount) > 0
    ).all()

    item_ids = [s.item_id for s in stock_query]
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}

    from datetime import date
    today = date.today()
    stock_items = []
    total_value = 0
    total_units = 0
    expiring_count = 0

    for s in stock_query:
        item = items_map.get(s.item_id)
        if not item:
            continue
        if search and search.lower() not in (item.code or '').lower() and search.lower() not in (item.short_description or '').lower():
            continue
        amount = float(s.total_amount or 0)
        unit_cost = float(item.cost or 0)
        value = unit_cost * amount
        total_value += value
        total_units += amount

        days_to_expiry = None
        if s.nearest_expiry:
            days_to_expiry = (s.nearest_expiry - today).days
            if days_to_expiry <= 21:
                expiring_count += 1

        stock_items.append({
            'item': item,
            'amount': amount,
            'unit_cost': unit_cost,
            'value': value,
            'nearest_expiry': s.nearest_expiry,
            'days_to_expiry': days_to_expiry,
        })

    stock_items.sort(key=lambda x: x['value'], reverse=True)

    return render_template('warehouses/show.html',
        warehouse=warehouse, stock_items=stock_items,
        total_value=total_value, total_units=total_units,
        total_products=len(stock_items), expiring_count=expiring_count,
        search=search, today=today,
    )


@warehouses_bp.route('/<int:id>/pdf')
@login_required
@permission_required('warehouses.show')
def inventory_pdf(id):
    """Export warehouse inventory as PDF."""
    warehouse = Warehouse.query.get_or_404(id)
    from datetime import date
    today = date.today()

    stock_query = db.session.query(
        WarehouseDetail.item_id,
        func.sum(WarehouseDetail.amount).label('total_amount'),
        func.min(WarehouseDetail.expiration_date).label('nearest_expiry'),
    ).filter(
        WarehouseDetail.warehouse_id == id,
        WarehouseDetail.deleted_at.is_(None)
    ).group_by(WarehouseDetail.item_id).having(func.sum(WarehouseDetail.amount) > 0).all()

    item_ids = [s.item_id for s in stock_query]
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}

    stock_items = []
    total_value = 0
    total_units = 0
    for s in stock_query:
        item = items_map.get(s.item_id)
        if not item:
            continue
        amount = float(s.total_amount or 0)
        unit_cost = float(item.cost or 0)
        value = unit_cost * amount
        total_value += value
        total_units += amount
        stock_items.append({
            'code': item.code, 'name': item.name, 'amount': amount,
            'unit_cost': unit_cost, 'value': value, 'expiry': s.nearest_expiry,
        })

    stock_items.sort(key=lambda x: x['value'], reverse=True)

    html = render_template('warehouses/inventory_pdf.html',
        warehouse=warehouse, stock_items=stock_items,
        total_value=total_value, total_units=total_units, today=today,
    )
    try:
        from weasyprint import HTML
        pdf_bytes = HTML(string=html).write_pdf()
        response = make_response(pdf_bytes)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'inline; filename=inventario_{warehouse.name}_{today}.pdf'
        return response
    except Exception:
        return html


@warehouses_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('warehouses.update')
def update(id):
    warehouse = Warehouse.query.get_or_404(id)
    warehouse.name = request.form.get('name', warehouse.name).strip()
    warehouse.location = request.form.get('location', warehouse.location).strip()
    warehouse.description = request.form.get('description', warehouse.description).strip()
    warehouse.price_type = request.form.get('price_type', warehouse.price_type).strip()
    warehouse.type = request.form.get('type', warehouse.type).strip()
    set_audit_fields(warehouse)
    db.session.commit()
    flash('Almacén actualizado.', 'success')
    return redirect(url_for('warehouses.show', id=id))


@warehouses_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('warehouses.destroy')
def destroy(id):
    warehouse = Warehouse.query.get_or_404(id)
    warehouse.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Almacén eliminado.', 'success')
    return redirect(url_for('warehouses.index'))


@warehouses_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('warehouses.update')
def restore(id):
    warehouse = Warehouse.query.get_or_404(id)
    warehouse.deleted_at = None
    db.session.commit()
    flash('Almacén restaurado.', 'success')
    return redirect(url_for('warehouses.index'))
