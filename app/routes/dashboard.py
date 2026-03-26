from flask import Blueprint, render_template
from flask_login import login_required
from app.utils.decorators import permission_required
from app.extensions import db
from app.models import (
    WarehouseDetail, Warehouse, Item, Buy, BuyDetail,
    Transfer, TransferDetail, NoteDeliveryDetail,
    Client, Supplier
)
from sqlalchemy import func
from datetime import datetime, timedelta
import json

dashboard_bp = Blueprint('dashboard', __name__)


@dashboard_bp.route('/')
@dashboard_bp.route('/dashboard')
@login_required
@permission_required('dashboard.index')
def index():
    # --- Stats ---
    total_items = Item.query.filter(Item.deleted_at.is_(None)).count()
    total_warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).count()
    total_clients = Client.query.filter(Client.deleted_at.is_(None)).count()
    total_suppliers = Supplier.query.filter(Supplier.deleted_at.is_(None)).count()

    stats = {
        'total_items': total_items,
        'total_warehouses': total_warehouses,
        'total_clients': total_clients,
        'total_suppliers': total_suppliers,
    }

    # --- Low stock alerts ---
    stock_by_item = db.session.query(
        WarehouseDetail.item_id,
        WarehouseDetail.warehouse_id,
        func.sum(WarehouseDetail.amount).label('current_stock')
    ).filter(
        WarehouseDetail.deleted_at.is_(None)
    ).group_by(WarehouseDetail.item_id, WarehouseDetail.warehouse_id).all()

    item_ids = list(set(s.item_id for s in stock_by_item))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    warehouses_map = {w.id: w for w in warehouses}

    low_stock_alerts = []
    for row in stock_by_item:
        item = items_map.get(row.item_id)
        if not item or not item.min_stock:
            continue
        current = float(row.current_stock or 0)
        minimum = float(item.min_stock or 0)
        if current < minimum:
            wh = warehouses_map.get(row.warehouse_id)
            low_stock_alerts.append({
                'item_name': item.name,
                'warehouse_name': wh.name if wh else '—',
                'current_stock': current,
                'min_stock': minimum,
            })

    # --- Recent Transfers ---
    recent_transfers_q = Transfer.query.filter(
        Transfer.deleted_at.is_(None)
    ).order_by(Transfer.id.desc()).limit(10).all()

    recent_transfers = []
    for t in recent_transfers_q:
        recent_transfers.append({
            'id': t.id,
            'origin_warehouse': t.warehouse_from.name if t.warehouse_from else '—',
            'destination_warehouse': t.warehouse_to.name if t.warehouse_to else '—',
            'status': 'completed',
            'created_at': t.created_at.strftime('%d/%m/%Y') if t.created_at else '',
        })

    # --- Recent Buys ---
    recent_buys_q = Buy.query.filter(
        Buy.deleted_at.is_(None)
    ).order_by(Buy.id.desc()).limit(10).all()

    recent_buys = []
    for b in recent_buys_q:
        recent_buys.append({
            'id': b.id,
            'supplier_name': b.supplier.name if b.supplier else '—',
            'total': float(b.total or 0),
            'created_at': b.created_at.strftime('%d/%m/%Y') if b.created_at else '',
        })

    # --- Charts: by month ---
    db_url = str(db.engine.url)
    if 'sqlite' in db_url:
        month_expr_buy = func.strftime('%m-%Y', BuyDetail.created_at)
        month_expr_transfer = func.strftime('%m-%Y', TransferDetail.created_at)
    elif 'mysql' in db_url:
        month_expr_buy = func.date_format(BuyDetail.created_at, '%m-%Y')
        month_expr_transfer = func.date_format(TransferDetail.created_at, '%m-%Y')
    else:
        month_expr_buy = func.to_char(BuyDetail.created_at, 'MM-YYYY')
        month_expr_transfer = func.to_char(TransferDetail.created_at, 'MM-YYYY')

    # Transfers by month
    transfers_month = db.session.query(
        func.count().label('quantity'),
        month_expr_transfer.label('date')
    ).filter(
        TransferDetail.deleted_at.is_(None)
    ).group_by(month_expr_transfer).order_by(month_expr_transfer).all()

    chart_labels = [t.date or '' for t in transfers_month]
    transfers_data = [t.quantity for t in transfers_month]

    # Purchases by month
    buys_month = db.session.query(
        func.sum(BuyDetail.total).label('total'),
        month_expr_buy.label('date')
    ).filter(
        BuyDetail.deleted_at.is_(None)
    ).group_by(month_expr_buy).order_by(month_expr_buy).all()

    purchases_data = [float(b.total or 0) for b in buys_month]
    # Use buy months as labels if transfer labels are empty
    if not chart_labels:
        chart_labels = [b.date or '' for b in buys_month]

    # --- Warehouse stock for doughnut chart ---
    warehouse_stock = db.session.query(
        WarehouseDetail.warehouse_id,
        func.sum(WarehouseDetail.amount).label('total_stock')
    ).filter(
        WarehouseDetail.deleted_at.is_(None)
    ).group_by(WarehouseDetail.warehouse_id).having(
        func.sum(WarehouseDetail.amount) > 0
    ).all()

    warehouse_labels = []
    warehouse_data = []
    for ws in warehouse_stock:
        wh = warehouses_map.get(ws.warehouse_id)
        if wh:
            warehouse_labels.append(wh.name)
            warehouse_data.append(float(ws.total_stock or 0))

    # --- Expiration alerts ---
    from datetime import date
    today = date.today()
    expiry_rows = db.session.query(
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
    ).having(func.sum(WarehouseDetail.amount) > 0).order_by(WarehouseDetail.expiration_date).limit(20).all()

    expiry_item_ids = list(set(r.item_id for r in expiry_rows))
    expiry_items_map = {i.id: i for i in Item.query.filter(Item.id.in_(expiry_item_ids)).all()} if expiry_item_ids else {}

    expiry_alerts = []
    expiring_soon = 0
    for r in expiry_rows:
        item = expiry_items_map.get(r.item_id)
        if not item:
            continue
        days = (r.expiration_date - today).days
        if days > 90:
            continue
        wh = warehouses_map.get(r.warehouse_id)
        if days < 0:
            status = 'expired'
        elif days <= 21:
            status = 'red'
        elif days <= 30:
            status = 'yellow'
        else:
            status = 'green'
        expiring_soon += 1
        expiry_alerts.append({
            'item_name': item.name,
            'warehouse_name': wh.name if wh else '',
            'lot': r.lot_number or '',
            'expiration_date': r.expiration_date,
            'days': days,
            'stock': float(r.stock or 0),
            'status': status,
        })

    stats['expiring_soon'] = expiring_soon

    return render_template('dashboard/index.html',
        stats=stats,
        low_stock_alerts=low_stock_alerts,
        expiry_alerts=expiry_alerts,
        recent_transfers=recent_transfers,
        recent_buys=recent_buys,
        chart_labels=chart_labels,
        transfers_data=transfers_data,
        purchases_data=purchases_data,
        warehouse_labels=warehouse_labels,
        warehouse_data=warehouse_data,
    )
