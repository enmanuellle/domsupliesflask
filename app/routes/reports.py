from flask import Blueprint, render_template, request, make_response
from flask_login import login_required
from app.utils.decorators import permission_required
from app.extensions import db
from app.models import WarehouseDetail, Warehouse, Item
from sqlalchemy import func
from datetime import date, timedelta

reports_bp = Blueprint('reports', __name__)


@reports_bp.route('/expiration')
@login_required
@permission_required('reports.expiration')
def expiration():
    """Products nearing expiration across all warehouses."""
    search = request.args.get('search', '').strip()
    warehouse_id = request.args.get('warehouse_id', '')
    status_filter = request.args.get('status', '')
    page = request.args.get('page', 1, type=int)
    per_page = 20
    today = date.today()

    # Query warehouse details with expiration dates and positive stock
    query = db.session.query(
        WarehouseDetail.item_id,
        WarehouseDetail.warehouse_id,
        WarehouseDetail.expiration_date,
        WarehouseDetail.lot_number,
        func.sum(WarehouseDetail.amount).label('stock'),
    ).filter(
        WarehouseDetail.deleted_at.is_(None),
        WarehouseDetail.expiration_date.isnot(None),
    ).group_by(
        WarehouseDetail.item_id, WarehouseDetail.warehouse_id,
        WarehouseDetail.expiration_date, WarehouseDetail.lot_number,
    ).having(func.sum(WarehouseDetail.amount) > 0)

    if warehouse_id:
        query = query.filter(WarehouseDetail.warehouse_id == int(warehouse_id))

    rows = query.order_by(WarehouseDetail.expiration_date).all()

    # Enrich with item and warehouse info
    item_ids = list(set(r.item_id for r in rows))
    wh_ids = list(set(r.warehouse_id for r in rows))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    wh_map = {w.id: w for w in Warehouse.query.filter(Warehouse.id.in_(wh_ids)).all()} if wh_ids else {}

    results = []
    expired_count = 0
    red_count = 0
    yellow_count = 0
    green_count = 0

    for r in rows:
        item = items_map.get(r.item_id)
        if not item:
            continue
        if search and search.lower() not in (item.code or '').lower() and search.lower() not in (item.short_description or '').lower():
            continue

        days = (r.expiration_date - today).days
        if days < 0:
            row_status = 'expired'
            expired_count += 1
        elif days <= 21:
            row_status = 'red'
            red_count += 1
        elif days <= 30:
            row_status = 'yellow'
            yellow_count += 1
        elif days <= 90:
            row_status = 'green'
            green_count += 1
        else:
            row_status = 'ok'

        if status_filter and status_filter != row_status:
            continue

        wh = wh_map.get(r.warehouse_id)
        results.append({
            'code': item.code,
            'name': item.name,
            'warehouse': wh.name if wh else '',
            'lot': r.lot_number or '',
            'expiration_date': r.expiration_date,
            'stock': float(r.stock or 0),
            'days': days,
            'status': row_status,
        })

    # Pagination
    total = len(results)
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = min(page, total_pages)
    paginated = results[(page - 1) * per_page: page * per_page]

    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()

    return render_template('reports/expiration.html',
        results=paginated, warehouses=warehouses,
        page=page, total_pages=total_pages, total=total,
        expired_count=expired_count, red_count=red_count,
        yellow_count=yellow_count, green_count=green_count,
        search=search, warehouse_id=warehouse_id, status_filter=status_filter,
    )


@reports_bp.route('/expiration/pdf')
@login_required
@permission_required('reports.expiration')
def expiration_pdf():
    """Export expiration report as PDF."""
    today = date.today()

    rows = db.session.query(
        WarehouseDetail.item_id, WarehouseDetail.warehouse_id,
        WarehouseDetail.expiration_date, WarehouseDetail.lot_number,
        func.sum(WarehouseDetail.amount).label('stock'),
    ).filter(
        WarehouseDetail.deleted_at.is_(None),
        WarehouseDetail.expiration_date.isnot(None),
    ).group_by(
        WarehouseDetail.item_id, WarehouseDetail.warehouse_id,
        WarehouseDetail.expiration_date, WarehouseDetail.lot_number,
    ).having(func.sum(WarehouseDetail.amount) > 0).order_by(WarehouseDetail.expiration_date).all()

    item_ids = list(set(r.item_id for r in rows))
    wh_ids = list(set(r.warehouse_id for r in rows))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    wh_map = {w.id: w for w in Warehouse.query.filter(Warehouse.id.in_(wh_ids)).all()} if wh_ids else {}

    results = []
    for r in rows:
        item = items_map.get(r.item_id)
        wh = wh_map.get(r.warehouse_id)
        if not item:
            continue
        days = (r.expiration_date - today).days
        results.append({
            'code': item.code, 'name': item.name,
            'warehouse': wh.name if wh else '', 'lot': r.lot_number or '',
            'expiration_date': r.expiration_date, 'stock': float(r.stock or 0),
            'days': days,
        })

    html = render_template('reports/expiration_pdf.html', results=results, today=today)
    try:
        from weasyprint import HTML
        pdf_bytes = HTML(string=html).write_pdf()
        response = make_response(pdf_bytes)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'inline; filename=vencimientos_{today}.pdf'
        return response
    except Exception:
        return html
