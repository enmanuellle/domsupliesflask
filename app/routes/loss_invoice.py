from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import (
    LossInvoice, LossInvoiceDetail, Warehouse, WarehouseDetail,
    Item, UnitType, ItemUnitType, LossReason
)
from sqlalchemy import func
from datetime import datetime

loss_invoice_bp = Blueprint('loss_invoice', __name__)


@loss_invoice_bp.route('/')
@login_required
@permission_required('loss_invoice.index')
def index():
    search = request.args.get('search', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')

    query = LossInvoice.query.filter(LossInvoice.deleted_at.is_(None))

    if search:
        query = query.filter(
            db.or_(
                LossInvoice.invoice_number.ilike(f'%{search}%'),
                LossInvoice.id == int(search) if search.isdigit() else False
            )
        )
    if date_from:
        query = query.filter(LossInvoice.created_at >= datetime.strptime(date_from, '%Y-%m-%d'))
    if date_to:
        query = query.filter(LossInvoice.created_at <= datetime.strptime(date_to, '%Y-%m-%d').replace(hour=23, minute=59, second=59))

    page = request.args.get('page', 1, type=int)
    pagination = query.order_by(LossInvoice.id.desc()).paginate(page=page, per_page=15, error_out=False)
    invoices = pagination.items

    inv_ids = [inv.id for inv in invoices]
    if inv_ids:
        totals = db.session.query(
            LossInvoiceDetail.loss_invoice_id,
            func.sum(LossInvoiceDetail.total).label('total_cost'),
            func.count().label('detail_count')
        ).filter(
            LossInvoiceDetail.loss_invoice_id.in_(inv_ids),
            LossInvoiceDetail.deleted_at.is_(None)
        ).group_by(LossInvoiceDetail.loss_invoice_id).all()
        totals_map = {t.loss_invoice_id: t for t in totals}
    else:
        totals_map = {}

    for inv in invoices:
        row = totals_map.get(inv.id)
        inv.detail_count = row.detail_count if row else 0
        inv.total_cost = float(row.total_cost or 0) if row else 0

    return render_template('lossinvoice/index.html', invoices=invoices, pagination=pagination,
                           search=search, date_from=date_from, date_to=date_to)


@loss_invoice_bp.route('/create')
@login_required
@permission_required('loss_invoice.create')
def create():
    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    return render_template('lossinvoice/create.html', warehouses=warehouses)


@loss_invoice_bp.route('/store', methods=['POST'])
@login_required
@permission_required('loss_invoice.create')
def store():
    warehouse_id = request.form.get('warehouse_id')
    if not warehouse_id:
        flash('El almacén es requerido.', 'danger')
        return redirect(url_for('loss_invoice.create'))

    last = LossInvoice.query.order_by(LossInvoice.id.desc()).first()
    code = f"LP-{(last.id + 1) if last else 1:06d}"

    invoice = LossInvoice(
        invoice_number=code,
        warehouse_id=int(warehouse_id),
        price_type=request.form.get('price_type', 'price_1'),
    )
    set_audit_fields(invoice, is_create=True)
    db.session.add(invoice)
    db.session.commit()
    flash('Factura de pérdida creada. Registre los productos.', 'success')
    return redirect(url_for('loss_invoice.show', id=invoice.id))


@loss_invoice_bp.route('/<int:id>')
@login_required
@permission_required('loss_invoice.show')
def show(id):
    invoice = LossInvoice.query.get_or_404(id)
    details = LossInvoiceDetail.query.filter_by(loss_invoice_id=id).filter(LossInvoiceDetail.deleted_at.is_(None)).all()

    item_ids = list(set(d.item_id for d in details))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    for d in details:
        d.item = items_map.get(d.item_id)

    # Available stock in invoice warehouse
    available_stock = db.session.query(
        WarehouseDetail.item_id,
        func.sum(WarehouseDetail.amount).label('available')
    ).filter(
        WarehouseDetail.warehouse_id == invoice.warehouse_id,
        WarehouseDetail.deleted_at.is_(None)
    ).group_by(WarehouseDetail.item_id).having(
        func.sum(WarehouseDetail.amount) > 0
    ).all()

    avail_item_ids = [s.item_id for s in available_stock]
    avail_items = Item.query.filter(Item.id.in_(avail_item_ids)).all() if avail_item_ids else []
    avail_map = {s.item_id: float(s.available) for s in available_stock}

    total_cost = sum(float(d.total or 0) for d in details)
    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    unit_types = UnitType.query.filter(UnitType.deleted_at.is_(None)).all()

    loss_reasons = LossReason.query.filter_by(is_active=True).order_by(LossReason.name).all()
    return render_template('lossinvoice/show.html',
        invoice=invoice, details=details, total_cost=total_cost,
        avail_items=avail_items, avail_map=avail_map,
        warehouses=warehouses, unit_types=unit_types, loss_reasons=loss_reasons
    )


@loss_invoice_bp.route('/<int:id>/store_product', methods=['POST'])
@login_required
@permission_required('loss_invoice.update')
def store_product(id):
    """Record a product loss - removes stock from warehouse with cost tracking."""
    invoice = LossInvoice.query.get_or_404(id)
    item_id = request.form.get('item_id')

    if not item_id:
        flash('Producto es requerido.', 'danger')
        return redirect(url_for('loss_invoice.show', id=id))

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

    amount = amount_unit * unit_value

    # Check stock availability
    available = db.session.query(
        func.sum(WarehouseDetail.amount)
    ).filter(
        WarehouseDetail.warehouse_id == invoice.warehouse_id,
        WarehouseDetail.item_id == item.id,
        WarehouseDetail.deleted_at.is_(None)
    ).scalar() or 0

    if float(available) < amount:
        flash(f'Stock insuficiente. Disponible: {available}', 'danger')
        return redirect(url_for('loss_invoice.show', id=id))

    # Determine loss cost based on cost_type (Laravel logic)
    cost_type = request.form.get('cost_type', 'COST1')
    supplier_cost = float(item.cost or 0)
    item_shipping = float(item.shipping or 0)

    if cost_type == 'COST2':
        loss_cost = supplier_cost + item_shipping
    else:
        loss_cost = supplier_cost

    loss_reason = request.form.get('loss_reason', '').strip()
    total = amount * loss_cost

    detail = LossInvoiceDetail(
        loss_invoice_id=id,
        item_id=item.id,
        warehouse_a_id=invoice.warehouse_id,
        loss_cost=loss_cost,
        cost_type=cost_type,
        loss_reason=loss_reason,
        amount=amount,
        total=total,
    )
    set_audit_fields(detail, is_create=True)
    db.session.add(detail)
    db.session.flush()

    # Remove stock from warehouse (loss)
    wh_loss = WarehouseDetail(
        warehouse_id=invoice.warehouse_id,
        item_id=item.id,
        amount=-amount,
        loss_invoices_id=invoice.id,
        unit_type_id=int(unit_type_id) if unit_type_id else None,
        unit_value=unit_value,
        amount_unit=amount_unit,
        supplier_id=item.supplier_id,
    )
    set_audit_fields(wh_loss, is_create=True)
    db.session.add(wh_loss)

    db.session.commit()
    flash('Pérdida registrada y stock actualizado.', 'success')
    return redirect(url_for('loss_invoice.show', id=id))


@loss_invoice_bp.route('/<int:id>/destroy_detail/<int:detail_id>', methods=['POST'])
@login_required
@permission_required('loss_invoice.update')
def destroy_detail(id, detail_id):
    """Remove a loss detail and return stock."""
    detail = LossInvoiceDetail.query.get_or_404(detail_id)
    if detail.loss_invoice_id != id:
        flash('Detalle no pertenece a esta factura.', 'danger')
        return redirect(url_for('loss_invoice.show', id=id))

    # Remove warehouse detail entry (returns stock automatically)
    invoice = LossInvoice.query.get(id)
    WarehouseDetail.query.filter_by(
        loss_invoices_id=invoice.id,
        item_id=detail.item_id
    ).delete()

    detail.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Detalle eliminado y stock devuelto.', 'success')
    return redirect(url_for('loss_invoice.show', id=id))


@loss_invoice_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('loss_invoice.update')
def update(id):
    invoice = LossInvoice.query.get_or_404(id)
    invoice.price_type = request.form.get('price_type', invoice.price_type or 'price_1')
    set_audit_fields(invoice)
    db.session.commit()
    flash('Factura de pérdida actualizada.', 'success')
    return redirect(url_for('loss_invoice.show', id=id))


@loss_invoice_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('loss_invoice.destroy')
def destroy(id):
    invoice = LossInvoice.query.get_or_404(id)
    details = LossInvoiceDetail.query.filter_by(loss_invoice_id=id).filter(LossInvoiceDetail.deleted_at.is_(None)).all()

    for detail in details:
        # Return stock
        db.session.add(WarehouseDetail(
            warehouse_id=detail.warehouse_id, item_id=detail.item_id,
            amount=float(detail.amount or 0), loss_invoice_detail_id=detail.id,
            created_at=datetime.utcnow()
        ))
        detail.deleted_at = datetime.utcnow()

    invoice.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Factura de pérdida eliminada y stock devuelto.', 'success')
    return redirect(url_for('loss_invoice.index'))


@loss_invoice_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('loss_invoice.update')
def restore(id):
    invoice = LossInvoice.query.get_or_404(id)
    invoice.deleted_at = None
    db.session.commit()
    flash('Pérdida restaurada.', 'success')
    return redirect(url_for('loss_invoice.index'))


# ============ LOSS REASONS CONFIGURATION ============

@loss_invoice_bp.route('/reasons')
@login_required
@permission_required('loss_invoice.update')
def reasons():
    reasons = LossReason.query.order_by(LossReason.name).all()
    return render_template('lossinvoice/reasons.html', reasons=reasons)


@loss_invoice_bp.route('/reasons/store', methods=['POST'])
@login_required
@permission_required('loss_invoice.update')
def store_reason():
    name = request.form.get('name', '').strip()
    if not name:
        flash('El nombre es requerido.', 'danger')
        return redirect(url_for('loss_invoice.reasons'))
    db.session.add(LossReason(name=name, is_active=bool(request.form.get('is_active'))))
    db.session.commit()
    flash('Motivo creado.', 'success')
    return redirect(url_for('loss_invoice.reasons'))


@loss_invoice_bp.route('/reasons/<int:id>/update', methods=['POST'])
@login_required
@permission_required('loss_invoice.update')
def update_reason(id):
    reason = LossReason.query.get_or_404(id)
    reason.name = request.form.get('name', reason.name).strip()
    reason.is_active = bool(request.form.get('is_active'))
    db.session.commit()
    flash('Motivo actualizado.', 'success')
    return redirect(url_for('loss_invoice.reasons'))


@loss_invoice_bp.route('/reasons/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('loss_invoice.update')
def destroy_reason(id):
    reason = LossReason.query.get_or_404(id)
    db.session.delete(reason)
    db.session.commit()
    flash('Motivo eliminado.', 'success')
    return redirect(url_for('loss_invoice.reasons'))
