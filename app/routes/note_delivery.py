from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, make_response
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import (
    NoteDelivery, NoteDeliveryDetail, Client, Warehouse, WarehouseDetail,
    Item, ItemUnitType, UnitType, TransferDetail, Transfer
)
from sqlalchemy import func
from datetime import datetime

note_delivery_bp = Blueprint('note_delivery', __name__)


@note_delivery_bp.route('/')
@login_required
@permission_required('note_delivery.index')
def index():
    search = request.args.get('search', '').strip()
    page = request.args.get('page', 1, type=int)

    query = NoteDelivery.query.filter(NoteDelivery.deleted_at.is_(None))
    if search:
        query = query.filter(
            db.or_(
                NoteDelivery.observation.ilike(f'%{search}%'),
                NoteDelivery.id == int(search) if search.isdigit() else False
            )
        )

    pagination = query.order_by(NoteDelivery.id.desc()).paginate(page=page, per_page=15, error_out=False)
    notes = pagination.items

    # Preload totals
    n_ids = [n.id for n in notes]
    if n_ids:
        totals = db.session.query(
            NoteDeliveryDetail.note_delivery_id,
            func.sum(NoteDeliveryDetail.total).label('total_amount'),
            func.count().label('detail_count')
        ).filter(
            NoteDeliveryDetail.note_delivery_id.in_(n_ids),
            NoteDeliveryDetail.deleted_at.is_(None)
        ).group_by(NoteDeliveryDetail.note_delivery_id).all()
        totals_map = {t.note_delivery_id: t for t in totals}
    else:
        totals_map = {}

    for n in notes:
        row = totals_map.get(n.id)
        n.detail_count = row.detail_count if row else 0
        n.total_amount = float(row.total_amount or 0) if row else 0

    return render_template('notedelivery/index.html', notes=notes, pagination=pagination, search=search)


@note_delivery_bp.route('/create')
@login_required
@permission_required('note_delivery.create')
def create():
    clients = Client.query.filter(Client.deleted_at.is_(None)).order_by(Client.name).all()
    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    from app.models import PaymentMethod
    payment_methods = PaymentMethod.query.filter_by(is_active=True).order_by(PaymentMethod.name).all()
    return render_template('notedelivery/create.html', clients=clients, warehouses=warehouses, payment_methods=payment_methods)


@note_delivery_bp.route('/store', methods=['POST'])
@login_required
@permission_required('note_delivery.create')
def store():
    note = NoteDelivery(
        client_id=request.form.get('client_id') or None,
        warehouse_id=request.form.get('warehouse_id') or None,
        payment=request.form.get('payment', '').strip(),
        observation=request.form.get('observation', '').strip(),
    )
    set_audit_fields(note, is_create=True)
    db.session.add(note)
    db.session.commit()
    flash('Factura creada. Agregue productos.', 'success')
    return redirect(url_for('note_delivery.show', id=note.id))


@note_delivery_bp.route('/<int:id>')
@login_required
@permission_required('note_delivery.show')
def show(id):
    note = NoteDelivery.query.get_or_404(id)
    details = NoteDeliveryDetail.query.filter_by(note_delivery_id=id).filter(
        NoteDeliveryDetail.deleted_at.is_(None)
    ).all()

    # Enrich details
    item_ids = list(set(d.item_id for d in details))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    ut_ids = list(set(d.unit_type_id for d in details if d.unit_type_id))
    ut_map = {u.id: u for u in UnitType.query.filter(UnitType.id.in_(ut_ids)).all()} if ut_ids else {}

    for d in details:
        d.item = items_map.get(d.item_id)
        d.unit_type_name = ut_map[d.unit_type_id].name if d.unit_type_id and d.unit_type_id in ut_map else 'Unidad'

    subtotal = sum(float(d.total or 0) for d in details)

    return render_template('notedelivery/show.html',
        note=note, details=details, subtotal=subtotal,
    )


@note_delivery_bp.route('/<int:id>/store_product', methods=['POST'])
@login_required
@permission_required('note_delivery.update')
def store_product(id):
    note = NoteDelivery.query.get_or_404(id)
    item_id = request.form.get('item_id')

    if not item_id:
        flash('Producto es requerido.', 'danger')
        return redirect(url_for('note_delivery.show', id=id))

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

    # Check warehouse stock
    if note.warehouse_id:
        available = db.session.query(
            func.sum(WarehouseDetail.amount)
        ).filter(
            WarehouseDetail.warehouse_id == note.warehouse_id,
            WarehouseDetail.item_id == item.id,
            WarehouseDetail.deleted_at.is_(None)
        ).scalar() or 0
        if float(available) < amount:
            avail_ut = int(float(available) / unit_value) if unit_value > 1 else int(float(available))
            flash(f'Stock insuficiente. Disponible: {int(available)} unidades ({avail_ut} en tipo seleccionado)', 'danger')
            return redirect(url_for('note_delivery.show', id=id))

    price = float(request.form.get('price', item.price) or 0)
    total = price * amount_unit

    detail = NoteDeliveryDetail(
        note_delivery_id=id,
        item_id=item.id,
        supplier_id=item.supplier_id,
        unit_type_id=int(unit_type_id) if unit_type_id else None,
        amount_unit=amount_unit,
        unit_value=unit_value,
        amount=amount,
        cost=float(item.cost or 0),
        price=price,
        total=total,
    )
    set_audit_fields(detail, is_create=True)
    db.session.add(detail)
    db.session.flush()

    # Reduce warehouse stock
    if note.warehouse_id:
        wh = WarehouseDetail(
            warehouse_id=note.warehouse_id,
            item_id=item.id,
            amount=-amount,
            note_delivery_detail_id=detail.id,
            unit_type_id=int(unit_type_id) if unit_type_id else None,
            unit_value=unit_value,
            amount_unit=amount_unit,
            supplier_id=item.supplier_id,
        )
        set_audit_fields(wh, is_create=True)
        db.session.add(wh)

    db.session.commit()
    flash('Producto agregado.', 'success')
    return redirect(url_for('note_delivery.show', id=id))


@note_delivery_bp.route('/<int:id>/destroy_detail/<int:detail_id>', methods=['POST'])
@login_required
@permission_required('note_delivery.update')
def destroy_detail(id, detail_id):
    detail = NoteDeliveryDetail.query.get_or_404(detail_id)
    if detail.note_delivery_id != id:
        flash('Detalle no pertenece a esta factura.', 'danger')
        return redirect(url_for('note_delivery.show', id=id))

    # Revert warehouse stock
    WarehouseDetail.query.filter_by(note_delivery_detail_id=detail.id).delete()
    detail.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Producto eliminado y stock devuelto.', 'success')
    return redirect(url_for('note_delivery.show', id=id))


@note_delivery_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('note_delivery.update')
def update(id):
    note = NoteDelivery.query.get_or_404(id)
    note.client_id = request.form.get('client_id') or note.client_id
    note.observation = request.form.get('observation', note.observation or '').strip()
    note.payment = request.form.get('payment', note.payment or '').strip()
    set_audit_fields(note)
    db.session.commit()
    flash('Factura actualizada.', 'success')
    return redirect(url_for('note_delivery.show', id=id))


@note_delivery_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('note_delivery.destroy')
def destroy(id):
    note = NoteDelivery.query.get_or_404(id)
    details = NoteDeliveryDetail.query.filter_by(note_delivery_id=id).filter(
        NoteDeliveryDetail.deleted_at.is_(None)
    ).all()
    for d in details:
        WarehouseDetail.query.filter_by(note_delivery_detail_id=d.id).delete()
        d.deleted_at = datetime.utcnow()
    note.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Factura eliminada y stock devuelto.', 'success')
    return redirect(url_for('note_delivery.index'))


@note_delivery_bp.route('/<int:id>/pdf')
@login_required
@permission_required('note_delivery.show')
def pdf(id):
    note = NoteDelivery.query.get_or_404(id)
    details = NoteDeliveryDetail.query.filter_by(note_delivery_id=id).filter(
        NoteDeliveryDetail.deleted_at.is_(None)
    ).all()

    item_ids = list(set(d.item_id for d in details))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    ut_ids = list(set(d.unit_type_id for d in details if d.unit_type_id))
    ut_map = {u.id: u for u in UnitType.query.filter(UnitType.id.in_(ut_ids)).all()} if ut_ids else {}

    for d in details:
        d.item = items_map.get(d.item_id)
        d.unit_type_name = ut_map[d.unit_type_id].name if d.unit_type_id and d.unit_type_id in ut_map else 'Unidad'

    subtotal = sum(float(d.total or 0) for d in details)
    from datetime import date
    html = render_template('notedelivery/pdf.html',
        note=note, details=details, subtotal=subtotal, today=date.today(),
    )
    try:
        from weasyprint import HTML
        pdf_bytes = HTML(string=html).write_pdf()
        response = make_response(pdf_bytes)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'inline; filename=factura_{id}.pdf'
        return response
    except Exception:
        return html


@note_delivery_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('note_delivery.update')
def restore(id):
    note = NoteDelivery.query.get_or_404(id)
    note.deleted_at = None
    db.session.commit()
    flash('Factura restaurada.', 'success')
    return redirect(url_for('note_delivery.index'))
