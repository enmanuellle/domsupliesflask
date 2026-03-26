from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.utils.decorators import permission_required
from app.extensions import db
from app.models import (
    Transfer, TransferDetail, NoteDelivery, NoteDeliveryDetail,
    Warehouse, WarehouseDetail, Item, Client
)
from sqlalchemy import func
from datetime import datetime

customer_area_bp = Blueprint('customer_area', __name__)


@customer_area_bp.route('/')
@login_required
@permission_required('customer_area.index')
def index():
    """Customer dashboard showing summary of transfers, notes, and products."""
    # Get warehouses assigned to current user
    user_warehouses = current_user.warehouses if hasattr(current_user, 'warehouses') else []
    warehouse_ids = [w.id for w in user_warehouses]

    # Get client linked to user (if any)
    client = Client.query.filter_by(
        email=current_user.email,
        deleted_at=None
    ).first()

    # Transfer summary for user's warehouses
    transfers_query = Transfer.query.filter(Transfer.deleted_at.is_(None))
    if warehouse_ids:
        transfers_query = transfers_query.filter(
            db.or_(
                Transfer.warehouse_a_id.in_(warehouse_ids),
                Transfer.warehouse_b_id.in_(warehouse_ids)
            )
        )
    if client:
        transfers_query = transfers_query.filter(Transfer.client_id == client.id)

    total_transfers = transfers_query.count()
    recent_transfers = transfers_query.order_by(Transfer.id.desc()).limit(5).all()

    # Calculate transfer totals
    for t in recent_transfers:
        details = TransferDetail.query.filter_by(transfer_id=t.id).filter(TransferDetail.deleted_at.is_(None)).all()
        t.total_cost = sum(float(d.cost or 0) * float(d.stock or 0) for d in details)
        t.total_price = sum(float(d.price or 0) * float(d.stock or 0) for d in details)
        t.detail_count = len(details)

    # Note delivery summary
    notes_query = NoteDelivery.query.filter(NoteDelivery.deleted_at.is_(None))
    if client:
        notes_query = notes_query.filter(NoteDelivery.client_id == client.id)

    total_notes = notes_query.count()
    recent_notes = notes_query.order_by(NoteDelivery.id.desc()).limit(5).all()

    for n in recent_notes:
        details = NoteDeliveryDetail.query.filter_by(note_delivery_id=n.id).filter(NoteDeliveryDetail.deleted_at.is_(None)).all()
        n.total_amount = sum(float(d.total or 0) for d in details)
        n.detail_count = len(details)

    # Stock in user's warehouses
    stock_summary = []
    if warehouse_ids:
        stock_summary = db.session.query(
            WarehouseDetail.warehouse_id,
            func.count(func.distinct(WarehouseDetail.item_id)).label('item_count'),
            func.sum(WarehouseDetail.amount).label('total_amount')
        ).filter(
            WarehouseDetail.warehouse_id.in_(warehouse_ids),
            WarehouseDetail.deleted_at.is_(None)
        ).group_by(WarehouseDetail.warehouse_id).having(
            func.sum(WarehouseDetail.amount) > 0
        ).all()

    warehouses_map = {w.id: w for w in Warehouse.query.filter(Warehouse.id.in_(warehouse_ids)).all()} if warehouse_ids else {}

    return render_template('customerarea/index.html',
        client=client,
        total_transfers=total_transfers,
        recent_transfers=recent_transfers,
        total_notes=total_notes,
        recent_notes=recent_notes,
        stock_summary=stock_summary,
        warehouses_map=warehouses_map,
    )


@customer_area_bp.route('/transfers')
@login_required
@permission_required('customer_area.transfers')
def transfers():
    """List of transfers for the customer."""
    search = request.args.get('search', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')

    user_warehouses = current_user.warehouses if hasattr(current_user, 'warehouses') else []
    warehouse_ids = [w.id for w in user_warehouses]

    client = Client.query.filter_by(email=current_user.email, deleted_at=None).first()

    query = Transfer.query.filter(Transfer.deleted_at.is_(None))

    if warehouse_ids:
        query = query.filter(
            db.or_(
                Transfer.warehouse_a_id.in_(warehouse_ids),
                Transfer.warehouse_b_id.in_(warehouse_ids)
            )
        )
    if client:
        query = query.filter(Transfer.client_id == client.id)
    if search:
        query = query.filter(
            db.or_(
                Transfer.observation.ilike(f'%{search}%'),
                Transfer.id == int(search) if search.isdigit() else False
            )
        )
    if date_from:
        query = query.filter(Transfer.created_at >= datetime.strptime(date_from, '%Y-%m-%d'))
    if date_to:
        query = query.filter(Transfer.created_at <= datetime.strptime(date_to, '%Y-%m-%d').replace(hour=23, minute=59, second=59))

    transfers_list = query.order_by(Transfer.id.desc()).all()

    for t in transfers_list:
        details = TransferDetail.query.filter_by(transfer_id=t.id).filter(TransferDetail.deleted_at.is_(None)).all()
        t.total_cost = sum(float(d.cost or 0) * float(d.stock or 0) for d in details)
        t.total_price = sum(float(d.price or 0) * float(d.stock or 0) for d in details)
        t.detail_count = len(details)

    warehouses_map = {w.id: w for w in Warehouse.query.all()}

    return render_template('customerarea/transfers.html',
        transfers=transfers_list, search=search,
        date_from=date_from, date_to=date_to,
        warehouses_map=warehouses_map
    )


@customer_area_bp.route('/transfers/<int:id>')
@login_required
@permission_required('customer_area.transfers')
def transfer_show(id):
    """View a specific transfer."""
    transfer = Transfer.query.get_or_404(id)
    details = TransferDetail.query.filter_by(transfer_id=id).filter(TransferDetail.deleted_at.is_(None)).all()

    item_ids = list(set(d.item_id for d in details))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    for d in details:
        d.item = items_map.get(d.item_id)
        d.total_cost = float(d.cost or 0) * float(d.stock or 0)
        d.total_price = float(d.price or 0) * float(d.stock or 0)

    subtotal_cost = sum(d.total_cost for d in details)
    subtotal_price = sum(d.total_price for d in details)

    warehouses_map = {w.id: w for w in Warehouse.query.all()}

    return render_template('customerarea/transfer_show.html',
        transfer=transfer, details=details,
        subtotal_cost=subtotal_cost, subtotal_price=subtotal_price,
        warehouses_map=warehouses_map
    )


@customer_area_bp.route('/notes')
@login_required
@permission_required('customer_area.notes')
def notes():
    """List of note deliveries for the customer."""
    search = request.args.get('search', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')

    client = Client.query.filter_by(email=current_user.email, deleted_at=None).first()

    query = NoteDelivery.query.filter(NoteDelivery.deleted_at.is_(None))
    if client:
        query = query.filter(NoteDelivery.client_id == client.id)
    if search:
        query = query.filter(
            db.or_(
                NoteDelivery.observation.ilike(f'%{search}%'),
                NoteDelivery.id == int(search) if search.isdigit() else False
            )
        )
    if date_from:
        query = query.filter(NoteDelivery.created_at >= datetime.strptime(date_from, '%Y-%m-%d'))
    if date_to:
        query = query.filter(NoteDelivery.created_at <= datetime.strptime(date_to, '%Y-%m-%d').replace(hour=23, minute=59, second=59))

    notes_list = query.order_by(NoteDelivery.id.desc()).all()

    for n in notes_list:
        details = NoteDeliveryDetail.query.filter_by(note_delivery_id=n.id).filter(NoteDeliveryDetail.deleted_at.is_(None)).all()
        n.total_amount = sum(float(d.total or 0) for d in details)
        n.detail_count = len(details)

    return render_template('customerarea/notes.html',
        notes=notes_list, search=search,
        date_from=date_from, date_to=date_to
    )


@customer_area_bp.route('/notes/<int:id>')
@login_required
@permission_required('customer_area.notes')
def note_show(id):
    """View a specific note delivery."""
    note = NoteDelivery.query.get_or_404(id)
    details = NoteDeliveryDetail.query.filter_by(note_delivery_id=id).filter(NoteDeliveryDetail.deleted_at.is_(None)).all()

    item_ids = list(set(d.item_id for d in details))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    for d in details:
        d.item = items_map.get(d.item_id)

    subtotal = sum(float(d.total or 0) for d in details)

    return render_template('customerarea/note_show.html',
        note=note, details=details, subtotal=subtotal
    )


@customer_area_bp.route('/products')
@login_required
@permission_required('customer_area.products')
def products():
    """List of products available in customer's warehouses."""
    search = request.args.get('search', '')

    user_warehouses = current_user.warehouses if hasattr(current_user, 'warehouses') else []
    warehouse_ids = [w.id for w in user_warehouses]

    if not warehouse_ids:
        return render_template('customerarea/products.html',
            products=[], search=search, warehouses_map={}
        )

    # Get stock per item across user's warehouses
    stock_query = db.session.query(
        WarehouseDetail.item_id,
        WarehouseDetail.warehouse_id,
        func.sum(WarehouseDetail.amount).label('total_amount')
    ).filter(
        WarehouseDetail.warehouse_id.in_(warehouse_ids),
        WarehouseDetail.deleted_at.is_(None)
    ).group_by(
        WarehouseDetail.item_id, WarehouseDetail.warehouse_id
    ).having(func.sum(WarehouseDetail.amount) > 0).all()

    item_ids = list(set(s.item_id for s in stock_query))

    items_query = Item.query.filter(Item.id.in_(item_ids), Item.deleted_at.is_(None))
    if search:
        items_query = items_query.filter(
            db.or_(
                Item.code.ilike(f'%{search}%'),
                Item.short_description.ilike(f'%{search}%'),
                Item.barcode.ilike(f'%{search}%')
            )
        )

    items = items_query.order_by(Item.short_description).all()

    # Build stock map: {item_id: {warehouse_id: amount}}
    stock_map = {}
    for s in stock_query:
        if s.item_id not in stock_map:
            stock_map[s.item_id] = {}
        stock_map[s.item_id][s.warehouse_id] = float(s.total_amount)

    for item in items:
        item.stock_by_warehouse = stock_map.get(item.id, {})
        item.total_stock = sum(item.stock_by_warehouse.values())

    warehouses_map = {w.id: w for w in Warehouse.query.filter(Warehouse.id.in_(warehouse_ids)).all()}

    return render_template('customerarea/products.html',
        products=items, search=search, warehouses_map=warehouses_map
    )
