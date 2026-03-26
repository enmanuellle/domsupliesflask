from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, make_response
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import (
    Guide, GuideDetail, Warehouse, WarehouseDetail, Item, UnitType, ItemUnitType
)
from sqlalchemy import func
from datetime import datetime

guides_bp = Blueprint('guides', __name__)


@guides_bp.route('/')
@login_required
@permission_required('guides.index')
def index():
    search = request.args.get('search', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')

    query = Guide.query.filter(Guide.deleted_at.is_(None))

    if search:
        query = query.filter(
            db.or_(
                Guide.observation.ilike(f'%{search}%'),
                Guide.id == int(search) if search.isdigit() else False
            )
        )
    if date_from:
        query = query.filter(Guide.created_at >= datetime.strptime(date_from, '%Y-%m-%d'))
    if date_to:
        query = query.filter(Guide.created_at <= datetime.strptime(date_to, '%Y-%m-%d').replace(hour=23, minute=59, second=59))

    page = request.args.get('page', 1, type=int)
    pagination = query.order_by(Guide.id.desc()).paginate(page=page, per_page=15, error_out=False)
    guides = pagination.items

    g_ids = [g.id for g in guides]
    if g_ids:
        totals = db.session.query(
            GuideDetail.guide_id,
            func.sum(GuideDetail.amount).label('total_amount'),
            func.count().label('detail_count')
        ).filter(
            GuideDetail.guide_id.in_(g_ids),
            GuideDetail.deleted_at.is_(None)
        ).group_by(GuideDetail.guide_id).all()
        totals_map = {t.guide_id: t for t in totals}
    else:
        totals_map = {}

    for g in guides:
        row = totals_map.get(g.id)
        g.detail_count = row.detail_count if row else 0
        g.total_amount = float(row.total_amount or 0) if row else 0

    return render_template('guides/index.html', guides=guides, pagination=pagination,
                           search=search, date_from=date_from, date_to=date_to)


@guides_bp.route('/create')
@login_required
@permission_required('guides.create')
def create():
    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    return render_template('guides/create.html', warehouses=warehouses)


@guides_bp.route('/store', methods=['POST'])
@login_required
@permission_required('guides.create')
def store():
    warehouse_id = request.form.get('warehouse_id')
    if not warehouse_id:
        flash('El almacén es requerido.', 'danger')
        return redirect(url_for('guides.create'))

    last = Guide.query.order_by(Guide.id.desc()).first()
    code = f"GR-{(last.id + 1) if last else 1:06d}"

    guide = Guide(
        code=code,
        warehouse_id=int(warehouse_id),
        observation=request.form.get('observation', '').strip(),
        status=request.form.get('status', 'pending'),
        driver=request.form.get('driver', '').strip(),
        vehicle=request.form.get('vehicle', '').strip(),
        destination=request.form.get('destination', '').strip(),
    )
    set_audit_fields(guide, is_create=True)
    db.session.add(guide)
    db.session.commit()
    flash('Guía creada. Agregue productos.', 'success')
    return redirect(url_for('guides.show', id=guide.id))


@guides_bp.route('/<int:id>')
@login_required
@permission_required('guides.show')
def show(id):
    guide = Guide.query.get_or_404(id)
    details = GuideDetail.query.filter_by(guide_id=id).filter(GuideDetail.deleted_at.is_(None)).all()

    item_ids = list(set(d.item_id for d in details))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    for d in details:
        d.item = items_map.get(d.item_id)

    # Available stock in guide warehouse
    available_stock = db.session.query(
        WarehouseDetail.item_id,
        func.sum(WarehouseDetail.amount).label('available')
    ).filter(
        WarehouseDetail.warehouse_id == guide.warehouse_id,
        WarehouseDetail.deleted_at.is_(None)
    ).group_by(WarehouseDetail.item_id).having(
        func.sum(WarehouseDetail.amount) > 0
    ).all()

    avail_item_ids = [s.item_id for s in available_stock]
    avail_items = Item.query.filter(Item.id.in_(avail_item_ids)).all() if avail_item_ids else []
    avail_map = {s.item_id: float(s.available) for s in available_stock}

    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    unit_types = UnitType.query.filter(UnitType.deleted_at.is_(None)).all()

    return render_template('guides/show.html',
        guide=guide, details=details,
        avail_items=avail_items, avail_map=avail_map,
        warehouses=warehouses, unit_types=unit_types
    )


@guides_bp.route('/<int:id>/store_product', methods=['POST'])
@login_required
@permission_required('guides.update')
def store_product(id):
    """Add a product to a guide - removes stock from warehouse."""
    guide = Guide.query.get_or_404(id)
    item_id = request.form.get('item_id')

    if not item_id:
        flash('Producto es requerido.', 'danger')
        return redirect(url_for('guides.show', id=id))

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

    # Check stock
    available = db.session.query(
        func.sum(WarehouseDetail.amount)
    ).filter(
        WarehouseDetail.warehouse_id == guide.warehouse_id,
        WarehouseDetail.item_id == item.id,
        WarehouseDetail.deleted_at.is_(None)
    ).scalar() or 0

    if float(available) < amount:
        flash(f'Stock insuficiente. Disponible: {available}', 'danger')
        return redirect(url_for('guides.show', id=id))

    detail = GuideDetail(
        guide_id=id,
        item_id=item.id,
        warehouse_id=guide.warehouse_id,
        unit_type_id=int(unit_type_id) if unit_type_id else None,
        amount_unit=amount_unit,
        unit_value=unit_value,
        amount=amount,
        weight=float(item.weight or 0) * amount,
    )
    set_audit_fields(detail, is_create=True)
    db.session.add(detail)

    # Remove stock from warehouse
    wh_out = WarehouseDetail(
        warehouse_id=guide.warehouse_id,
        item_id=item.id,
        amount=-amount,
        guide_detail_id=None,
    )
    set_audit_fields(wh_out, is_create=True)
    db.session.add(wh_out)
    db.session.flush()
    wh_out.guide_detail_id = detail.id

    db.session.commit()
    flash('Producto agregado a la guía.', 'success')
    return redirect(url_for('guides.show', id=id))


@guides_bp.route('/<int:id>/destroy_detail/<int:detail_id>', methods=['POST'])
@login_required
@permission_required('guides.update')
def destroy_detail(id, detail_id):
    """Remove a product from a guide and return stock."""
    detail = GuideDetail.query.get_or_404(detail_id)
    if detail.guide_id != id:
        flash('Detalle no pertenece a esta guía.', 'danger')
        return redirect(url_for('guides.show', id=id))

    # Return stock
    wh_return = WarehouseDetail(
        warehouse_id=detail.warehouse_id,
        item_id=detail.item_id,
        amount=float(detail.amount or 0),
        guide_detail_id=detail.id,
    )
    set_audit_fields(wh_return, is_create=True)
    db.session.add(wh_return)

    detail.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Detalle eliminado y stock devuelto.', 'success')
    return redirect(url_for('guides.show', id=id))


@guides_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('guides.update')
def update(id):
    guide = Guide.query.get_or_404(id)
    guide.observation = request.form.get('observation', guide.observation or '').strip()
    guide.status = request.form.get('status', guide.status)
    guide.driver = request.form.get('driver', guide.driver or '').strip()
    guide.vehicle = request.form.get('vehicle', guide.vehicle or '').strip()
    guide.destination = request.form.get('destination', guide.destination or '').strip()
    set_audit_fields(guide)
    db.session.commit()
    flash('Guía actualizada.', 'success')
    return redirect(url_for('guides.show', id=id))


@guides_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('guides.destroy')
def destroy(id):
    guide = Guide.query.get_or_404(id)
    details = GuideDetail.query.filter_by(guide_id=id).filter(GuideDetail.deleted_at.is_(None)).all()

    for detail in details:
        db.session.add(WarehouseDetail(
            warehouse_id=detail.warehouse_id, item_id=detail.item_id,
            amount=float(detail.amount or 0), guide_detail_id=detail.id,
            created_at=datetime.utcnow()
        ))
        detail.deleted_at = datetime.utcnow()

    guide.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Guía eliminada y stock devuelto.', 'success')
    return redirect(url_for('guides.index'))


@guides_bp.route('/<int:id>/details')
@login_required
@permission_required('guides.show')
def details_report(id):
    """Detailed report of a guide."""
    guide = Guide.query.get_or_404(id)
    details = GuideDetail.query.filter_by(guide_id=id).filter(GuideDetail.deleted_at.is_(None)).all()

    item_ids = list(set(d.item_id for d in details))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    for d in details:
        d.item = items_map.get(d.item_id)

    total_weight = sum(float(d.weight or 0) for d in details)
    total_amount = sum(float(d.amount or 0) for d in details)

    return render_template('guides/details.html',
        guide=guide, details=details,
        total_weight=total_weight, total_amount=total_amount
    )


@guides_bp.route('/<int:id>/pdf')
@login_required
@permission_required('guides.show')
def pdf(id):
    """Generate PDF for a guide."""
    guide = Guide.query.get_or_404(id)
    details = GuideDetail.query.filter_by(guide_id=id).filter(GuideDetail.deleted_at.is_(None)).all()

    item_ids = list(set(d.item_id for d in details))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    for d in details:
        d.item = items_map.get(d.item_id)

    total_weight = sum(float(d.weight or 0) for d in details)
    total_amount = sum(float(d.amount or 0) for d in details)

    warehouse = Warehouse.query.get(guide.warehouse_id)

    html = render_template('guides/pdf.html',
        guide=guide, details=details, warehouse=warehouse,
        total_weight=total_weight, total_amount=total_amount
    )

    # If weasyprint or pdfkit is available, generate PDF
    try:
        import pdfkit
        pdf_content = pdfkit.from_string(html, False)
        response = make_response(pdf_content)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'inline; filename=guia-{guide.code}.pdf'
        return response
    except ImportError:
        # Fallback to HTML view
        return html


@guides_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('guides.update')
def restore(id):
    guide = Guide.query.get_or_404(id)
    guide.deleted_at = None
    db.session.commit()
    flash('Guía restaurada.', 'success')
    return redirect(url_for('guides.index'))
