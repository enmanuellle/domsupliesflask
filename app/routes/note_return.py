from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, make_response
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import (
    NoteReturn, NoteReturnDetail, Transfer, TransferDetail,
    Warehouse, WarehouseDetail, Item, Client, UnitType, ItemUnitType
)
from sqlalchemy import func
from datetime import datetime

note_return_bp = Blueprint('note_return', __name__)


@note_return_bp.route('/')
@login_required
@permission_required('note_return.index')
def index():
    search = request.args.get('search', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')

    query = NoteReturn.query.filter(NoteReturn.deleted_at.is_(None))

    if search:
        query = query.filter(
            db.or_(
                NoteReturn.observation.ilike(f'%{search}%'),
                NoteReturn.id == int(search) if search.isdigit() else False
            )
        )
    if date_from:
        query = query.filter(NoteReturn.created_at >= datetime.strptime(date_from, '%Y-%m-%d'))
    if date_to:
        query = query.filter(NoteReturn.created_at <= datetime.strptime(date_to, '%Y-%m-%d').replace(hour=23, minute=59, second=59))

    page = request.args.get('page', 1, type=int)
    pagination = query.order_by(NoteReturn.id.desc()).paginate(page=page, per_page=15, error_out=False)
    notes = pagination.items

    n_ids = [n.id for n in notes]
    if n_ids:
        totals = db.session.query(
            NoteReturnDetail.note_return_id,
            func.sum(NoteReturnDetail.amount).label('total_amount'),
            func.count().label('detail_count')
        ).filter(
            NoteReturnDetail.note_return_id.in_(n_ids),
            NoteReturnDetail.deleted_at.is_(None)
        ).group_by(NoteReturnDetail.note_return_id).all()
        totals_map = {t.note_return_id: t for t in totals}
    else:
        totals_map = {}

    for n in notes:
        row = totals_map.get(n.id)
        n.detail_count = row.detail_count if row else 0
        n.total_amount = float(row.total_amount or 0) if row else 0

    return render_template('notereturn/index.html', notes=notes, pagination=pagination,
                           search=search, date_from=date_from, date_to=date_to)


@note_return_bp.route('/create')
@login_required
@permission_required('note_return.create')
def create():
    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    transfers = Transfer.query.filter(Transfer.deleted_at.is_(None)).order_by(Transfer.id.desc()).all()
    clients = Client.query.filter(Client.deleted_at.is_(None)).order_by(Client.name).all()
    return render_template('notereturn/create.html', warehouses=warehouses,
                           transfers=transfers, clients=clients)


@note_return_bp.route('/store', methods=['POST'])
@login_required
@permission_required('note_return.create')
def store():
    warehouse_id = request.form.get('warehouse_id')
    if not warehouse_id:
        flash('El almacén es requerido.', 'danger')
        return redirect(url_for('note_return.create'))

    note = NoteReturn(
        warehouse_id=int(warehouse_id),
        warehouse_destination_id=request.form.get('warehouse_destination_id') or None,
        client_id=request.form.get('client_id') or None,
        observation=request.form.get('observation', '').strip(),
    )
    set_audit_fields(note, is_create=True)
    db.session.add(note)
    db.session.commit()
    flash('Nota de devolución creada. Agregue productos.', 'success')
    return redirect(url_for('note_return.show', id=note.id))


@note_return_bp.route('/<int:id>')
@login_required
@permission_required('note_return.show')
def show(id):
    note = NoteReturn.query.get_or_404(id)
    details = NoteReturnDetail.query.filter_by(note_return_id=id).filter(NoteReturnDetail.deleted_at.is_(None)).all()

    item_ids = list(set(d.item_id for d in details))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    for d in details:
        d.item = items_map.get(d.item_id)

    # Available transfer details for return
    avail_transfer_details = []
    if note.transfer_id:
        avail_transfer_details = TransferDetail.query.filter_by(
            transfer_id=note.transfer_id
        ).filter(TransferDetail.deleted_at.is_(None)).all()
        for td in avail_transfer_details:
            td.item = Item.query.get(td.item_id)

    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    unit_types = UnitType.query.filter(UnitType.deleted_at.is_(None)).all()

    return render_template('notereturn/show.html',
        note=note, details=details,
        avail_transfer_details=avail_transfer_details,
        warehouses=warehouses, unit_types=unit_types
    )


@note_return_bp.route('/<int:id>/store_product', methods=['POST'])
@login_required
@permission_required('note_return.update')
def store_product(id):
    """Add a returned product - adds stock back to warehouse."""
    note = NoteReturn.query.get_or_404(id)
    item_id = request.form.get('item_id')

    if not item_id:
        flash('Producto es requerido.', 'danger')
        return redirect(url_for('note_return.show', id=id))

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
    cost = float(request.form.get('cost', item.cost) or 0)
    total = cost * amount

    transfer_detail_id = request.form.get('transfer_detail_id')
    td = TransferDetail.query.get(int(transfer_detail_id)) if transfer_detail_id else None

    # Validate stock available in transfer detail
    if td:
        remaining = float(td.stock or 0)
        if amount > remaining:
            flash(f'Cantidad excede stock disponible. Restante: {remaining}', 'danger')
            return redirect(url_for('note_return.show', id=id))

    price = float(request.form.get('price', td.price if td else 0) or 0)
    total = price * amount_unit

    detail = NoteReturnDetail(
        note_return_id=id,
        item_id=item.id,
        transfer_detail_id=int(transfer_detail_id) if transfer_detail_id else None,
        supplier_id=td.supplier_id if td else item.supplier_id,
        unit_type_id=int(unit_type_id) if unit_type_id else None,
        amount_unit=amount_unit,
        unit_value=unit_value,
        amount=amount,
        cost=cost,
        price=price,
        total=total,
    )
    set_audit_fields(detail, is_create=True)
    db.session.add(detail)
    db.session.flush()

    # Update transfer detail stock (Laravel logic)
    if td:
        td.note_amount = float(td.note_amount or 0) + amount
        td.stock = float(td.stock or 0) - amount

    # Remove stock from current warehouse (where return originates)
    wh_out = WarehouseDetail(
        warehouse_id=note.warehouse_id,
        item_id=item.id,
        amount=-amount,
        note_return_detail_id=detail.id,
        unit_type_id=int(unit_type_id) if unit_type_id else None,
        unit_value=unit_value,
        amount_unit=amount_unit,
        supplier_id=td.supplier_id if td else item.supplier_id,
    )
    set_audit_fields(wh_out, is_create=True)
    db.session.add(wh_out)

    # Add stock to destination warehouse (where items go back to)
    dest_warehouse_id = note.warehouse_destination_id or (td.warehouse_a_id if td else note.warehouse_id)
    wh_in = WarehouseDetail(
        warehouse_id=dest_warehouse_id,
        item_id=item.id,
        amount=amount,
        note_return_detail_id=detail.id,
        unit_type_id=int(unit_type_id) if unit_type_id else None,
        unit_value=unit_value,
        amount_unit=amount_unit,
        supplier_id=td.supplier_id if td else item.supplier_id,
    )
    set_audit_fields(wh_in, is_create=True)
    db.session.add(wh_in)

    db.session.commit()
    flash('Producto devuelto y stock actualizado.', 'success')
    return redirect(url_for('note_return.show', id=id))


@note_return_bp.route('/<int:id>/destroy_detail/<int:detail_id>', methods=['POST'])
@login_required
@permission_required('note_return.update')
def destroy_detail(id, detail_id):
    """Remove a return detail and reverse stock addition."""
    detail = NoteReturnDetail.query.get_or_404(detail_id)
    if detail.note_return_id != id:
        flash('Detalle no pertenece a esta nota.', 'danger')
        return redirect(url_for('note_return.show', id=id))

    # Revert transfer detail stock
    if detail.transfer_detail_id:
        td = TransferDetail.query.get(detail.transfer_detail_id)
        if td:
            td.note_amount = float(td.note_amount or 0) - float(detail.amount or 0)
            td.stock = float(td.stock or 0) + float(detail.amount or 0)

    # Remove both warehouse detail entries
    WarehouseDetail.query.filter_by(note_return_detail_id=detail.id).delete()

    detail.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Detalle eliminado y stock revertido.', 'success')
    return redirect(url_for('note_return.show', id=id))


@note_return_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('note_return.update')
def update(id):
    note = NoteReturn.query.get_or_404(id)
    note.observation = request.form.get('observation', note.observation or '').strip()
    note.status = request.form.get('status', note.status)
    note.client_id = request.form.get('client_id') or note.client_id
    set_audit_fields(note)
    db.session.commit()
    flash('Nota de devolución actualizada.', 'success')
    return redirect(url_for('note_return.show', id=id))


@note_return_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('note_return.destroy')
def destroy(id):
    note = NoteReturn.query.get_or_404(id)
    details = NoteReturnDetail.query.filter_by(note_return_id=id).filter(NoteReturnDetail.deleted_at.is_(None)).all()

    for detail in details:
        # Reverse stock
        db.session.add(WarehouseDetail(
            warehouse_id=detail.warehouse_id, item_id=detail.item_id,
            amount=-float(detail.amount or 0), note_return_detail_id=detail.id,
            created_at=datetime.utcnow()
        ))
        detail.deleted_at = datetime.utcnow()

    note.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Nota de devolución eliminada y stock revertido.', 'success')
    return redirect(url_for('note_return.index'))


@note_return_bp.route('/<int:id>/pdf')
@login_required
@permission_required('note_return.show')
def pdf(id):
    """Generate PDF for a note return."""
    note = NoteReturn.query.get_or_404(id)
    details = NoteReturnDetail.query.filter_by(note_return_id=id).filter(NoteReturnDetail.deleted_at.is_(None)).all()

    item_ids = list(set(d.item_id for d in details))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    for d in details:
        d.item = items_map.get(d.item_id)

    total = sum(float(d.total or 0) for d in details)
    client = Client.query.get(note.client_id) if note.client_id else None
    warehouse = Warehouse.query.get(note.warehouse_id)

    html = render_template('notereturn/pdf.html',
        note=note, details=details, total=total,
        client=client, warehouse=warehouse
    )

    try:
        import pdfkit
        pdf_content = pdfkit.from_string(html, False)
        response = make_response(pdf_content)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'inline; filename=nota-devolucion-{note.code}.pdf'
        return response
    except ImportError:
        return html


@note_return_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('note_return.update')
def restore(id):
    note = NoteReturn.query.get_or_404(id)
    note.deleted_at = None
    db.session.commit()
    flash('Nota de devolución restaurada.', 'success')
    return redirect(url_for('note_return.index'))
