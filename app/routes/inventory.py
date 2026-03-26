from flask import Blueprint, render_template, request, make_response
from flask_login import login_required
from app.utils.decorators import permission_required
from app.extensions import db
from app.models import WarehouseDetail, Warehouse, Item, Category, Brand
from sqlalchemy import func, case
from datetime import datetime, date

inventory_bp = Blueprint('inventory', __name__)


def get_movement_type(wd):
    """Determine movement type from warehouse_detail source fields."""
    if wd.buy_id:
        return 'Compra'
    elif wd.transfer_id:
        return 'Transferencia'
    elif wd.note_delivery_detail_id:
        return 'Factura'
    elif wd.note_return_detail_id:
        return 'Devolucion'
    elif wd.loss_invoices_id:
        return 'Perdida'
    return 'Otro'


def get_movement_color(mtype):
    colors = {
        'Compra': 'bg-green-100 text-green-700',
        'Transferencia': 'bg-blue-100 text-blue-700',
        'Factura': 'bg-purple-100 text-purple-700',
        'Devolucion': 'bg-yellow-100 text-yellow-700',
        'Perdida': 'bg-red-100 text-red-700',
    }
    return colors.get(mtype, 'bg-gray-100 text-gray-700')


@inventory_bp.route('/')
@login_required
@permission_required('inventory.index')
def index():
    """Inventory summary — stock by warehouse, top products, category breakdown."""
    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()

    # Stock per warehouse
    wh_stock = db.session.query(
        WarehouseDetail.warehouse_id,
        func.sum(WarehouseDetail.amount).label('total_stock'),
        func.count(func.distinct(WarehouseDetail.item_id)).label('product_count'),
    ).filter(WarehouseDetail.deleted_at.is_(None)
    ).group_by(WarehouseDetail.warehouse_id
    ).having(func.sum(WarehouseDetail.amount) > 0).all()

    wh_map = {w.id: w for w in warehouses}
    warehouse_summary = []
    for ws in wh_stock:
        wh = wh_map.get(ws.warehouse_id)
        if wh:
            warehouse_summary.append({
                'warehouse': wh,
                'stock': float(ws.total_stock or 0),
                'products': ws.product_count,
            })

    # Global totals
    total_stock = sum(w['stock'] for w in warehouse_summary)
    total_products = db.session.query(func.count(func.distinct(WarehouseDetail.item_id))).filter(
        WarehouseDetail.deleted_at.is_(None)
    ).scalar() or 0

    # Top 10 products by value
    top_products = db.session.query(
        WarehouseDetail.item_id,
        func.sum(WarehouseDetail.amount).label('stock'),
    ).filter(WarehouseDetail.deleted_at.is_(None)
    ).group_by(WarehouseDetail.item_id
    ).having(func.sum(WarehouseDetail.amount) > 0
    ).order_by(func.sum(WarehouseDetail.amount).desc()).limit(10).all()

    top_item_ids = [t.item_id for t in top_products]
    top_items_map = {i.id: i for i in Item.query.filter(Item.id.in_(top_item_ids)).all()} if top_item_ids else {}
    top_list = []
    total_value = 0
    for t in top_products:
        item = top_items_map.get(t.item_id)
        if item:
            val = float(item.cost or 0) * float(t.stock)
            total_value += val
            top_list.append({'item': item, 'stock': float(t.stock), 'value': val})

    # Stock by category
    cat_stock = db.session.query(
        Item.category_id,
        func.sum(WarehouseDetail.amount).label('stock'),
        func.count(func.distinct(WarehouseDetail.item_id)).label('products'),
    ).join(Item, WarehouseDetail.item_id == Item.id
    ).filter(WarehouseDetail.deleted_at.is_(None), Item.category_id.isnot(None)
    ).group_by(Item.category_id
    ).having(func.sum(WarehouseDetail.amount) > 0).all()

    cat_ids = [c.category_id for c in cat_stock]
    cats_map = {c.id: c for c in Category.query.filter(Category.id.in_(cat_ids)).all()} if cat_ids else {}
    category_summary = []
    for cs in cat_stock:
        cat = cats_map.get(cs.category_id)
        if cat:
            category_summary.append({'category': cat, 'stock': float(cs.stock), 'products': cs.products})
    category_summary.sort(key=lambda x: x['stock'], reverse=True)

    return render_template('inventory/index.html',
        warehouse_summary=warehouse_summary, total_stock=total_stock,
        total_products=total_products, total_value=total_value,
        top_products=top_list, category_summary=category_summary,
    )


@inventory_bp.route('/products')
@login_required
@permission_required('inventory.index')
def products():
    """All products with stock across warehouses."""
    search = request.args.get('search', '').strip()
    category_id = request.args.get('category_id', '')
    warehouse_id = request.args.get('warehouse_id', '')
    page = request.args.get('page', 1, type=int)
    per_page = 25

    stock_query = db.session.query(
        WarehouseDetail.item_id,
        func.sum(WarehouseDetail.amount).label('stock'),
    ).filter(WarehouseDetail.deleted_at.is_(None))

    if warehouse_id:
        stock_query = stock_query.filter(WarehouseDetail.warehouse_id == int(warehouse_id))

    stock_query = stock_query.group_by(WarehouseDetail.item_id).having(func.sum(WarehouseDetail.amount) > 0)
    stock_rows = stock_query.all()
    stock_map = {s.item_id: float(s.stock) for s in stock_rows}

    # Filter items
    items_query = Item.query.filter(Item.deleted_at.is_(None), Item.id.in_(stock_map.keys()))
    if search:
        items_query = items_query.filter(db.or_(
            Item.code.ilike(f'%{search}%'), Item.short_description.ilike(f'%{search}%')
        ))
    if category_id:
        items_query = items_query.filter(Item.category_id == int(category_id))

    total_items = items_query.count()
    total_pages = max(1, (total_items + per_page - 1) // per_page)
    page = min(page, total_pages)
    items = items_query.order_by(Item.short_description).offset((page - 1) * per_page).limit(per_page).all()

    product_list = []
    for item in items:
        stock = stock_map.get(item.id, 0)
        product_list.append({
            'item': item,
            'stock': stock,
            'value': float(item.cost or 0) * stock,
        })

    categories = Category.query.filter(Category.deleted_at.is_(None)).order_by(Category.category).all()
    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()

    return render_template('inventory/products.html',
        products=product_list, categories=categories, warehouses=warehouses,
        search=search, category_id=category_id, warehouse_id=warehouse_id,
        page=page, total_pages=total_pages, total=total_items,
    )


@inventory_bp.route('/product/<int:item_id>')
@login_required
@permission_required('inventory.index')
def product_detail(item_id):
    """Detailed movement history for a specific product."""
    item = Item.query.get_or_404(item_id)
    warehouse_id = request.args.get('warehouse_id', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    page = request.args.get('page', 1, type=int)
    per_page = 30

    # Current stock per warehouse
    stock_by_wh = db.session.query(
        WarehouseDetail.warehouse_id,
        func.sum(WarehouseDetail.amount).label('stock'),
    ).filter(
        WarehouseDetail.item_id == item_id,
        WarehouseDetail.deleted_at.is_(None),
    ).group_by(WarehouseDetail.warehouse_id).having(func.sum(WarehouseDetail.amount) != 0).all()

    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    wh_map = {w.id: w for w in warehouses}
    stock_summary = [{'warehouse': wh_map.get(s.warehouse_id), 'stock': float(s.stock)} for s in stock_by_wh if wh_map.get(s.warehouse_id)]
    total_stock = sum(s['stock'] for s in stock_summary)

    # Movement history
    mov_query = WarehouseDetail.query.filter(
        WarehouseDetail.item_id == item_id,
        WarehouseDetail.deleted_at.is_(None),
    )
    if warehouse_id:
        mov_query = mov_query.filter(WarehouseDetail.warehouse_id == int(warehouse_id))
    if date_from:
        mov_query = mov_query.filter(WarehouseDetail.created_at >= datetime.strptime(date_from, '%Y-%m-%d'))
    if date_to:
        mov_query = mov_query.filter(WarehouseDetail.created_at <= datetime.strptime(date_to, '%Y-%m-%d').replace(hour=23, minute=59))

    total_movements = mov_query.count()
    total_pages = max(1, (total_movements + per_page - 1) // per_page)
    page = min(page, total_pages)
    movements = mov_query.order_by(WarehouseDetail.created_at.desc()).offset((page - 1) * per_page).limit(per_page).all()

    for m in movements:
        m.warehouse_obj = wh_map.get(m.warehouse_id)
        m.movement_type = get_movement_type(m)
        m.movement_color = get_movement_color(m.movement_type)

    return render_template('inventory/product_detail.html',
        item=item, stock_summary=stock_summary, total_stock=total_stock,
        movements=movements, warehouses=warehouses,
        warehouse_id=warehouse_id, date_from=date_from, date_to=date_to,
        page=page, total_pages=total_pages, total=total_movements,
    )


@inventory_bp.route('/movements')
@login_required
@permission_required('inventory.index')
def movements():
    """All inventory movements across the system."""
    warehouse_id = request.args.get('warehouse_id', '')
    move_type = request.args.get('type', '')
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    page = request.args.get('page', 1, type=int)
    per_page = 30

    query = WarehouseDetail.query.filter(WarehouseDetail.deleted_at.is_(None))

    if warehouse_id:
        query = query.filter(WarehouseDetail.warehouse_id == int(warehouse_id))
    if date_from:
        query = query.filter(WarehouseDetail.created_at >= datetime.strptime(date_from, '%Y-%m-%d'))
    if date_to:
        query = query.filter(WarehouseDetail.created_at <= datetime.strptime(date_to, '%Y-%m-%d').replace(hour=23, minute=59))

    if move_type == 'buy':
        query = query.filter(WarehouseDetail.buy_id.isnot(None))
    elif move_type == 'transfer':
        query = query.filter(WarehouseDetail.transfer_id.isnot(None))
    elif move_type == 'delivery':
        query = query.filter(WarehouseDetail.note_delivery_detail_id.isnot(None))
    elif move_type == 'return':
        query = query.filter(WarehouseDetail.note_return_detail_id.isnot(None))
    elif move_type == 'loss':
        query = query.filter(WarehouseDetail.loss_invoices_id.isnot(None))

    total = query.count()
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = min(page, total_pages)
    rows = query.order_by(WarehouseDetail.created_at.desc()).offset((page - 1) * per_page).limit(per_page).all()

    # Enrich
    item_ids = list(set(r.item_id for r in rows))
    items_map = {i.id: i for i in Item.query.filter(Item.id.in_(item_ids)).all()} if item_ids else {}
    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    wh_map = {w.id: w for w in warehouses}

    for r in rows:
        r.item_obj = items_map.get(r.item_id)
        r.warehouse_obj = wh_map.get(r.warehouse_id)
        r.movement_type = get_movement_type(r)
        r.movement_color = get_movement_color(r.movement_type)

    return render_template('inventory/movements.html',
        movements=rows, warehouses=warehouses,
        warehouse_id=warehouse_id, move_type=move_type,
        date_from=date_from, date_to=date_to,
        page=page, total_pages=total_pages, total=total,
    )
