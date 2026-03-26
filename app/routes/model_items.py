from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import ModelItem, Item
from sqlalchemy import func

model_items_bp = Blueprint('model_items', __name__)


@model_items_bp.route('/')
@login_required
@permission_required('model_items.index')
def index():
    search = request.args.get('search', '')
    query = ModelItem.query.filter(ModelItem.deleted_at.is_(None))
    if search:
        query = query.filter(ModelItem.model_item.ilike(f'%{search}%'))
    model_items = query.order_by(ModelItem.id.desc()).all()
    counts = db.session.query(
        Item.model_items_id, func.count().label('cnt')
    ).filter(Item.deleted_at.is_(None), Item.model_items_id.isnot(None)
    ).group_by(Item.model_items_id).all()
    count_map = {c.model_items_id: c.cnt for c in counts}
    for m in model_items:
        m.item_count = count_map.get(m.id, 0)
    return render_template('modelitems/index.html', model_items=model_items, search=search)


@model_items_bp.route('/store', methods=['POST'])
@login_required
@permission_required('model_items.create')
def store():
    model_item_name = request.form.get('model_item', '').strip()
    if not model_item_name:
        flash('El nombre del modelo es requerido.', 'danger')
        return redirect(url_for('model_items.index'))
    if ModelItem.query.filter(func.lower(ModelItem.model_item) == model_item_name.lower(), ModelItem.deleted_at.is_(None)).first():
        flash('Este modelo ya existe.', 'danger')
        return redirect(url_for('model_items.index'))
    model_item = ModelItem(model_item=model_item_name)
    set_audit_fields(model_item, is_create=True)
    db.session.add(model_item)
    db.session.commit()
    flash('Modelo creado exitosamente.', 'success')
    return redirect(url_for('model_items.index'))


@model_items_bp.route('/<int:id>')
@login_required
@permission_required('model_items.show')
def show(id):
    model_item = ModelItem.query.get_or_404(id)
    items = Item.query.filter_by(model_items_id=id).filter(Item.deleted_at.is_(None)).all()
    return render_template('modelitems/show.html', model_item=model_item, items=items)


@model_items_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('model_items.update')
def update(id):
    model_item = ModelItem.query.get_or_404(id)
    model_item.model_item = request.form.get('model_item', model_item.model_item).strip()
    set_audit_fields(model_item)
    db.session.commit()
    flash('Modelo actualizado.', 'success')
    return redirect(url_for('model_items.show', id=id))


@model_items_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('model_items.destroy')
def destroy(id):
    model_item = ModelItem.query.get_or_404(id)
    from datetime import datetime
    model_item.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Modelo eliminado.', 'success')
    return redirect(url_for('model_items.index'))


@model_items_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('model_items.update')
def restore(id):
    model_item = ModelItem.query.get_or_404(id)
    model_item.deleted_at = None
    db.session.commit()
    flash('Modelo restaurado.', 'success')
    return redirect(url_for('model_items.index'))
