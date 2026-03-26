from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import (
    Transfer, TransferDetail, Warehouse, WarehouseDetail, Item,
    UnitType, ItemUnitType, Client, TransferStatus
)
from sqlalchemy import func
from datetime import datetime

transfers_bp = Blueprint('transfers', __name__)


@transfers_bp.route('/')
@login_required
@permission_required('transfers.index')
def index():
    search = request.args.get('search', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    status_id = request.args.get('status_id', '')

    query = Transfer.query.filter(Transfer.deleted_at.is_(None))

    if search:
        query = query.filter(
            db.or_(
                Transfer.observation.ilike(f'%{search}%'),
                Transfer.id == int(search) if search.isdigit() else False
            )
        )
    if status_id:
        query = query.filter(Transfer.status_id == int(status_id))
    if date_from:
        query = query.filter(Transfer.created_at >= datetime.strptime(date_from, '%Y-%m-%d'))
    if date_to:
        query = query.filter(Transfer.created_at <= datetime.strptime(date_to, '%Y-%m-%d').replace(hour=23, minute=59, second=59))

    page = request.args.get('page', 1, type=int)
    pagination = query.order_by(Transfer.id.desc()).paginate(page=page, per_page=15, error_out=False)
    transfers = pagination.items

    t_ids = [t.id for t in transfers]
    if t_ids:
        totals = db.session.query(
            TransferDetail.transfer_id,
            func.sum(TransferDetail.cost * TransferDetail.stock).label('total_cost'),
            func.sum(TransferDetail.price * TransferDetail.stock).label('total_price'),
            func.count().label('detail_count')
        ).filter(
            TransferDetail.transfer_id.in_(t_ids),
            TransferDetail.deleted_at.is_(None)
        ).group_by(TransferDetail.transfer_id).all()
        totals_map = {t.transfer_id: t for t in totals}
    else:
        totals_map = {}

    for t in transfers:
        row = totals_map.get(t.id)
        t.total_cost = float(row.total_cost or 0) if row else 0
        t.total_price = float(row.total_price or 0) if row else 0
        t.detail_count = row.detail_count if row else 0

    statuses = TransferStatus.query.filter_by(is_active=True).order_by(TransferStatus.sort_order).all()
    return render_template('transfers/index.html', transfers=transfers, pagination=pagination,
                           search=search, date_from=date_from, date_to=date_to,
                           status_id=status_id, statuses=statuses)


@transfers_bp.route('/create')
@login_required
@permission_required('transfers.create')
def create():
    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    clients = Client.query.filter(Client.deleted_at.is_(None)).order_by(Client.name).all()
    return render_template('transfers/create.html', warehouses=warehouses, clients=clients)


@transfers_bp.route('/store', methods=['POST'])
@login_required
@permission_required('transfers.create')
def store():
    warehouse_a_id = request.form.get('warehouse_a_id')
    warehouse_b_id = request.form.get('warehouse_b_id')

    if not warehouse_a_id or not warehouse_b_id:
        flash('Almacén origen y destino son requeridos.', 'danger')
        return redirect(url_for('transfers.create'))

    if warehouse_a_id == warehouse_b_id:
        flash('Almacén origen y destino deben ser diferentes.', 'danger')
        return redirect(url_for('transfers.create'))

    # Default to first status (Iniciado)
    first_status = TransferStatus.query.filter_by(is_active=True).order_by(TransferStatus.sort_order).first()

    transfer = Transfer(
        warehouse_a_id=int(warehouse_a_id),
        warehouse_b_id=int(warehouse_b_id),
        status_id=first_status.id if first_status else None,
        price_type=request.form.get('price_type', 'price_1'),
        observation=request.form.get('observation', '').strip(),
    )
    set_audit_fields(transfer, is_create=True)
    db.session.add(transfer)
    db.session.commit()
    flash('Transferencia creada. Agregue productos.', 'success')
    return redirect(url_for('transfers.show', id=transfer.id))


@transfers_bp.route('/<int:id>')
@login_required
@permission_required('transfers.show')
def show(id):
    transfer = Transfer.query.get_or_404(id)
    details = TransferDetail.query.filter_by(transfer_id=id).filter(TransferDetail.deleted_at.is_(None)).all()

    # Enrich details
    item_ids = list(set(d.item_id for d in details))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    for d in details:
        d.item = items_map.get(d.item_id)

    # Available stock in source warehouse
    available_stock = db.session.query(
        WarehouseDetail.item_id,
        func.sum(WarehouseDetail.amount).label('available')
    ).filter(
        WarehouseDetail.warehouse_id == transfer.warehouse_a_id,
        WarehouseDetail.deleted_at.is_(None)
    ).group_by(WarehouseDetail.item_id).having(
        func.sum(WarehouseDetail.amount) > 0
    ).all()

    avail_item_ids = [s.item_id for s in available_stock]
    avail_items = Item.query.filter(Item.id.in_(avail_item_ids)).all() if avail_item_ids else []
    avail_map = {s.item_id: float(s.available) for s in available_stock}

    # Totals
    subtotal_cost = sum(float(d.cost or 0) * float(d.stock or 0) for d in details)
    subtotal_price = sum(float(d.price or 0) * float(d.stock or 0) for d in details)

    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    unit_types = UnitType.query.filter(UnitType.deleted_at.is_(None)).all()

    statuses = TransferStatus.query.filter_by(is_active=True).order_by(TransferStatus.sort_order).all()
    return render_template('transfers/show.html',
        transfer=transfer, details=details,
        subtotal_cost=subtotal_cost, subtotal_price=subtotal_price,
        avail_items=avail_items, avail_map=avail_map,
        warehouses=warehouses, unit_types=unit_types, statuses=statuses
    )


@transfers_bp.route('/<int:id>/store_product', methods=['POST'])
@login_required
@permission_required('transfers.update')
def store_product(id):
    """Add a product to a transfer - moves stock from warehouse A to warehouse B."""
    transfer = Transfer.query.get_or_404(id)
    item_id = request.form.get('item_id')

    if not item_id:
        flash('Producto es requerido.', 'danger')
        return redirect(url_for('transfers.show', id=id))

    item = Item.query.get_or_404(int(item_id))

    amount_unit = float(request.form.get('amount_unit', 1) or 1)
    unit_type_id = request.form.get('unit_type_id')
    unit_value = 1.0

    if unit_type_id:
        item_ut = ItemUnitType.query.filter_by(
            item_id=item.id, unit_type_id=int(unit_type_id)
        ).first()
        if item_ut:
            unit_value = float(item_ut.unit_value or 1)

    stock = amount_unit * unit_value

    # Check available stock in source warehouse
    available = db.session.query(
        func.sum(WarehouseDetail.amount)
    ).filter(
        WarehouseDetail.warehouse_id == transfer.warehouse_a_id,
        WarehouseDetail.item_id == item.id,
        WarehouseDetail.deleted_at.is_(None)
    ).scalar() or 0

    if float(available) < stock:
        flash(f'Stock insuficiente. Disponible: {available}', 'danger')
        return redirect(url_for('transfers.show', id=id))

    # Get pricing from ItemUnitType if available (like Laravel)
    cost = 0
    shipping = 0
    price = 0
    item_ut = None

    if unit_type_id:
        item_ut = ItemUnitType.query.filter_by(
            item_id=item.id, unit_type_id=int(unit_type_id)
        ).first()

    if item_ut:
        cost = float(item_ut.cost or item.cost or 0)
        shipping = float(item_ut.shipping or item.shipping or 0)
        # Select price based on transfer.price_type (Laravel logic)
        pt = transfer.price_type
        if pt == 'price_1' or pt == '1':
            price = float(item_ut.price_1 or 0)
        elif pt == 'price_2' or pt == '2':
            price = float(item_ut.price_2 or 0)
        elif pt == 'price_3' or pt == '3':
            price = float(item_ut.price_3 or 0)
        elif pt == 'cost' or pt == '4':
            price = cost
        elif pt == 'cost_shipping' or pt == '5':
            price = cost + shipping
        else:
            price = float(item_ut.price_1 or 0)
    else:
        cost = float(request.form.get('cost', item.cost) or 0)
        shipping = float(request.form.get('shipping', item.shipping) or 0)
        price = float(request.form.get('price', item.price) or 0)

    due_date = request.form.get('due_date')
    due_date_parsed = datetime.strptime(due_date, '%Y-%m-%d') if due_date else None

    detail = TransferDetail(
        transfer_id=id,
        item_id=item.id,
        warehouse_a_id=transfer.warehouse_a_id,
        warehouse_b_id=transfer.warehouse_b_id,
        supplier_id=item.supplier_id,
        unit_type_id=int(unit_type_id) if unit_type_id else None,
        amount_unit=amount_unit,
        unit_value=unit_value,
        amount=stock,
        stock=stock,
        note_amount=0,
        cost=cost,
        shipping=shipping,
        price=price,
        total=price * amount_unit,
        total_cost=cost * amount_unit,
        total_shipping=shipping * amount_unit,
        due_at=due_date_parsed,
    )
    set_audit_fields(detail, is_create=True)
    db.session.add(detail)
    db.session.flush()

    # Remove stock from source warehouse
    wh_out = WarehouseDetail(
        warehouse_id=transfer.warehouse_a_id,
        item_id=item.id,
        amount=-stock,
        transfer_id=transfer.id,
        unit_type_id=int(unit_type_id) if unit_type_id else None,
        unit_value=unit_value,
        amount_unit=amount_unit,
        supplier_id=item.supplier_id,
    )
    set_audit_fields(wh_out, is_create=True)
    db.session.add(wh_out)

    # Add stock to destination warehouse
    wh_in = WarehouseDetail(
        warehouse_id=transfer.warehouse_b_id,
        item_id=item.id,
        amount=stock,
        transfer_id=transfer.id,
        unit_type_id=int(unit_type_id) if unit_type_id else None,
        unit_value=unit_value,
        amount_unit=amount_unit,
        supplier_id=item.supplier_id,
    )
    set_audit_fields(wh_in, is_create=True)
    db.session.add(wh_in)

    db.session.commit()
    flash('Producto agregado a la transferencia.', 'success')
    return redirect(url_for('transfers.show', id=id))


@transfers_bp.route('/<int:id>/update_row/<int:detail_id>', methods=['POST'])
@login_required
@permission_required('transfers.update')
def update_row(id, detail_id):
    """Update a transfer detail row."""
    detail = TransferDetail.query.get_or_404(detail_id)
    if detail.transfer_id != id:
        flash('Detalle no pertenece a esta transferencia.', 'danger')
        return redirect(url_for('transfers.show', id=id))

    old_stock = float(detail.stock or 0)

    amount_unit = float(request.form.get('amount_unit', detail.amount_unit) or 1)
    unit_value = float(detail.unit_value or 1)
    new_stock = amount_unit * unit_value
    stock_diff = new_stock - old_stock

    # Check available stock if increasing
    if stock_diff > 0:
        available = db.session.query(
            func.sum(WarehouseDetail.amount)
        ).filter(
            WarehouseDetail.warehouse_id == detail.warehouse_a_id,
            WarehouseDetail.item_id == detail.item_id,
            WarehouseDetail.deleted_at.is_(None)
        ).scalar() or 0
        if float(available) < stock_diff:
            flash(f'Stock insuficiente. Disponible: {available}', 'danger')
            return redirect(url_for('transfers.show', id=id))

    cost = float(request.form.get('cost', detail.cost) or 0)
    shipping = float(request.form.get('shipping', detail.shipping) or 0)
    percentage = float(request.form.get('percentage', 0) or 0)
    base_price = cost + shipping
    price = base_price + (base_price * percentage / 100) if percentage else float(request.form.get('price', detail.price) or 0)

    due_date = request.form.get('due_date')
    if due_date:
        detail.due_at = datetime.strptime(due_date, '%Y-%m-%d')

    # Adjust warehouse stock
    if stock_diff != 0:
        wh_out = WarehouseDetail(
            warehouse_id=detail.warehouse_a_id,
            item_id=detail.item_id,
            amount=-stock_diff,
            transfer_detail_id=detail.id,
        )
        set_audit_fields(wh_out, is_create=True)
        db.session.add(wh_out)

        wh_in = WarehouseDetail(
            warehouse_id=detail.warehouse_b_id,
            item_id=detail.item_id,
            amount=stock_diff,
            transfer_detail_id=detail.id,
        )
        set_audit_fields(wh_in, is_create=True)
        db.session.add(wh_in)

    detail.amount_unit = amount_unit
    detail.amount = new_stock
    detail.stock = new_stock
    detail.cost = cost
    detail.shipping = shipping
    detail.price = price
    detail.total = price * new_stock
    detail.total_cost = cost * new_stock
    detail.total_shipping = (shipping or 0) * new_stock
    set_audit_fields(detail)
    db.session.commit()
    flash('Detalle actualizado.', 'success')
    return redirect(url_for('transfers.show', id=id))


@transfers_bp.route('/<int:id>/destroy_detail/<int:detail_id>', methods=['POST'])
@login_required
@permission_required('transfers.update')
def destroy_detail(id, detail_id):
    """Soft delete a transfer detail and reverse stock movements."""
    detail = TransferDetail.query.get_or_404(detail_id)
    if detail.transfer_id != id:
        flash('Detalle no pertenece a esta transferencia.', 'danger')
        return redirect(url_for('transfers.show', id=id))

    stock = float(detail.stock or 0)

    # Return stock to source warehouse
    wh_return = WarehouseDetail(
        warehouse_id=detail.warehouse_a_id,
        item_id=detail.item_id,
        amount=stock,
        transfer_detail_id=detail.id,
    )
    set_audit_fields(wh_return, is_create=True)
    db.session.add(wh_return)

    # Remove stock from destination warehouse
    wh_remove = WarehouseDetail(
        warehouse_id=detail.warehouse_b_id,
        item_id=detail.item_id,
        amount=-stock,
        transfer_detail_id=detail.id,
    )
    set_audit_fields(wh_remove, is_create=True)
    db.session.add(wh_remove)

    detail.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Detalle eliminado y stock revertido.', 'success')
    return redirect(url_for('transfers.show', id=id))


@transfers_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('transfers.destroy')
def destroy(id):
    transfer = Transfer.query.get_or_404(id)
    details = TransferDetail.query.filter_by(transfer_id=id).filter(TransferDetail.deleted_at.is_(None)).all()

    for detail in details:
        stock = float(detail.stock or 0)
        # Reverse stock
        db.session.add(WarehouseDetail(
            warehouse_id=detail.warehouse_a_id, item_id=detail.item_id,
            amount=stock, transfer_detail_id=detail.id,
            created_at=datetime.utcnow()
        ))
        db.session.add(WarehouseDetail(
            warehouse_id=detail.warehouse_b_id, item_id=detail.item_id,
            amount=-stock, transfer_detail_id=detail.id,
            created_at=datetime.utcnow()
        ))
        detail.deleted_at = datetime.utcnow()

    transfer.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Transferencia eliminada y stock revertido.', 'success')
    return redirect(url_for('transfers.index'))


@transfers_bp.route('/<int:id>/details')
@login_required
@permission_required('transfers.show')
def details_report(id):
    """Detailed report of a transfer."""
    transfer = Transfer.query.get_or_404(id)
    details = TransferDetail.query.filter_by(transfer_id=id).filter(TransferDetail.deleted_at.is_(None)).all()

    item_ids = list(set(d.item_id for d in details))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    ut_ids = list(set(d.unit_type_id for d in details if d.unit_type_id))
    ut_map = {u.id: u for u in UnitType.query.filter(UnitType.id.in_(ut_ids)).all()} if ut_ids else {}

    for d in details:
        d.item = items_map.get(d.item_id)
        d.unit_type_name = ut_map[d.unit_type_id].name if d.unit_type_id and d.unit_type_id in ut_map else 'Unidad'
        d.total_cost = float(d.cost or 0) * float(d.amount_unit or d.stock or 0)
        d.total_price = float(d.price or 0) * float(d.amount_unit or d.stock or 0)

    subtotal_cost = sum(d.total_cost for d in details)
    subtotal_price = sum(d.total_price for d in details)

    statuses = TransferStatus.query.filter_by(is_active=True).order_by(TransferStatus.sort_order).all()

    return render_template('transfers/details.html',
        transfer=transfer, details=details,
        subtotal_cost=subtotal_cost, subtotal_price=subtotal_price,
        statuses=statuses,
    )


@transfers_bp.route('/<int:id>/pdf')
@login_required
@permission_required('transfers.show')
def pdf(id):
    """Generate PDF for a transfer."""
    transfer = Transfer.query.get_or_404(id)
    details = TransferDetail.query.filter_by(transfer_id=id).filter(TransferDetail.deleted_at.is_(None)).all()

    for d in details:
        d.total_cost = float(d.cost or 0) * float(d.stock or 0)
        d.total_price = float(d.price or 0) * float(d.stock or 0)

    subtotal_cost = sum(float(d.cost or 0) * float(d.stock or 0) for d in details)
    subtotal_price = sum(float(d.price or 0) * float(d.stock or 0) for d in details)

    html = render_template('transfers/pdf.html',
        transfer=transfer, details=details,
        subtotal_cost=subtotal_cost, subtotal_price=subtotal_price,
        now=datetime.utcnow()
    )

    try:
        from weasyprint import HTML
        pdf_bytes = HTML(string=html).write_pdf()
        from flask import make_response
        response = make_response(pdf_bytes)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'inline; filename=transferencia_{id}.pdf'
        return response
    except Exception:
        # Fallback: return HTML version
        return html


@transfers_bp.route('/reportsdue')
@login_required
@permission_required('transfers.reportsdue')
def reportsdue():
    """General report of all transfer details with due dates."""
    from datetime import timedelta
    search = request.args.get('search', '').strip()
    warehouse_id = request.args.get('warehouse_id', '')
    status = request.args.get('status', '')
    now = datetime.utcnow()
    thirty_days = now + timedelta(days=30)

    query = TransferDetail.query.filter(
        TransferDetail.deleted_at.is_(None),
        TransferDetail.due_at.isnot(None)
    )

    if warehouse_id:
        query = query.filter(TransferDetail.warehouse_b_id == int(warehouse_id))

    details = query.order_by(TransferDetail.due_at).all()

    # Build report data
    item_ids = list(set(d.item_id for d in details))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}

    warehouses_all = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    warehouses_map = {w.id: w for w in warehouses_all}

    reports = []
    expired_count = 0
    expiring_soon_count = 0
    valid_count = 0

    for d in details:
        item = items_map.get(d.item_id)
        if not item:
            continue
        if search and search.lower() not in (item.code or '').lower() and search.lower() not in (item.short_description or '').lower():
            continue

        days_remaining = (d.due_at - now.date()).days if d.due_at else 0

        if days_remaining < 0:
            expired_count += 1
            row_status = 'expired'
        elif days_remaining <= 30:
            expiring_soon_count += 1
            row_status = 'expiring_soon'
        else:
            valid_count += 1
            row_status = 'valid'

        if status and status != row_status:
            continue

        warehouse = warehouses_map.get(d.warehouse_b_id)
        reports.append({
            'code': item.code,
            'name': item.short_description or item.code,
            'warehouse_name': warehouse.name if warehouse else '—',
            'stock': float(d.stock or 0),
            'expiration_date': d.due_at,
            'days_remaining': days_remaining,
        })

    return render_template('transfers/reportsdue.html',
        reports=reports, warehouses=warehouses_all,
        expired_count=expired_count, expiring_soon_count=expiring_soon_count,
        valid_count=valid_count
    )


@transfers_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('transfers.update')
def restore(id):
    transfer = Transfer.query.get_or_404(id)
    transfer.deleted_at = None
    db.session.commit()
    flash('Transferencia restaurada.', 'success')
    return redirect(url_for('transfers.index'))


@transfers_bp.route('/api/search_stock')
@login_required
def api_search_stock():
    """AJAX: Search products with stock in a specific warehouse."""
    q = request.args.get('q', '').strip()
    warehouse_id = request.args.get('warehouse_id', '', type=int)

    if not warehouse_id or len(q) < 1:
        return jsonify([])

    # Get items with stock in this warehouse
    stock_query = db.session.query(
        WarehouseDetail.item_id,
        func.sum(WarehouseDetail.amount).label('stock')
    ).filter(
        WarehouseDetail.warehouse_id == warehouse_id,
        WarehouseDetail.deleted_at.is_(None)
    ).group_by(WarehouseDetail.item_id).having(
        func.sum(WarehouseDetail.amount) > 0
    ).all()

    stock_map = {s.item_id: float(s.stock) for s in stock_query}
    if not stock_map:
        return jsonify([])

    items = Item.query.filter(
        Item.id.in_(stock_map.keys()),
        Item.deleted_at.is_(None),
        db.or_(
            Item.code.ilike(f'%{q}%'),
            Item.barcode.ilike(f'%{q}%'),
            Item.short_description.ilike(f'%{q}%')
        )
    ).limit(20).all()

    return jsonify([{
        'id': i.id,
        'code': i.code or '',
        'name': i.short_description or i.code or '',
        'barcode': i.barcode or '',
        'cost': float(i.cost or 0),
        'price': float(i.price_1 or 0),
        'stock': stock_map.get(i.id, 0),
    } for i in items])


@transfers_bp.route('/<int:id>/change_status', methods=['POST'])
@login_required
@permission_required('transfers.update')
def change_status(id):
    transfer = Transfer.query.get_or_404(id)
    new_status_id = request.form.get('status_id')
    if new_status_id:
        transfer.status_id = int(new_status_id)
        set_audit_fields(transfer)
        db.session.commit()
        flash('Status actualizado.', 'success')
    return redirect(url_for('transfers.show', id=id))


# ============ STATUS CONFIGURATION ============

@transfers_bp.route('/statuses')
@login_required
@permission_required('transfers.update')
def statuses():
    statuses = TransferStatus.query.order_by(TransferStatus.sort_order).all()
    return render_template('transfers/statuses.html', statuses=statuses)


@transfers_bp.route('/statuses/store', methods=['POST'])
@login_required
@permission_required('transfers.update')
def store_status():
    name = request.form.get('name', '').strip()
    if not name:
        flash('El nombre es requerido.', 'danger')
        return redirect(url_for('transfers.statuses'))
    last = TransferStatus.query.order_by(TransferStatus.sort_order.desc()).first()
    status = TransferStatus(
        name=name,
        color=request.form.get('color', 'gray'),
        sort_order=(last.sort_order + 1) if last else 1,
        is_active=bool(request.form.get('is_active')),
    )
    db.session.add(status)
    db.session.commit()
    flash('Status creado.', 'success')
    return redirect(url_for('transfers.statuses'))


@transfers_bp.route('/statuses/<int:id>/update', methods=['POST'])
@login_required
@permission_required('transfers.update')
def update_status(id):
    status = TransferStatus.query.get_or_404(id)
    status.name = request.form.get('name', status.name).strip()
    status.color = request.form.get('color', status.color)
    status.is_active = bool(request.form.get('is_active'))
    db.session.commit()
    flash('Status actualizado.', 'success')
    return redirect(url_for('transfers.statuses'))


@transfers_bp.route('/statuses/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('transfers.update')
def destroy_status(id):
    status = TransferStatus.query.get_or_404(id)
    db.session.delete(status)
    db.session.commit()
    flash('Status eliminado.', 'success')
    return redirect(url_for('transfers.statuses'))
