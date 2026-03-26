from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import Color, Item
from sqlalchemy import func

colors_bp = Blueprint('colors', __name__)


@colors_bp.route('/')
@login_required
@permission_required('colors.index')
def index():
    search = request.args.get('search', '')
    query = Color.query.filter(Color.deleted_at.is_(None))
    if search:
        query = query.filter(Color.name.ilike(f'%{search}%'))
    colors = query.order_by(Color.id.desc()).all()
    counts = db.session.query(
        Item.color_id, func.count().label('cnt')
    ).filter(Item.deleted_at.is_(None), Item.color_id.isnot(None)
    ).group_by(Item.color_id).all()
    count_map = {c.color_id: c.cnt for c in counts}
    for c in colors:
        c.item_count = count_map.get(c.id, 0)
    return render_template('colors/index.html', colors=colors, search=search)


@colors_bp.route('/store', methods=['POST'])
@login_required
@permission_required('colors.create')
def store():
    name = request.form.get('name', '').strip()
    hex_val = request.form.get('hex', '').strip()
    if not name:
        flash('El nombre del color es requerido.', 'danger')
        return redirect(url_for('colors.index'))
    if Color.query.filter(func.lower(Color.name) == name.lower(), Color.deleted_at.is_(None)).first():
        flash('Este color ya existe.', 'danger')
        return redirect(url_for('colors.index'))
    color = Color(name=name, hex=hex_val)
    set_audit_fields(color, is_create=True)
    db.session.add(color)
    db.session.commit()
    flash('Color creado exitosamente.', 'success')
    return redirect(url_for('colors.index'))


@colors_bp.route('/<int:id>')
@login_required
@permission_required('colors.show')
def show(id):
    color = Color.query.get_or_404(id)
    items = Item.query.filter_by(color_id=id).filter(Item.deleted_at.is_(None)).all()
    return render_template('colors/show.html', color=color, items=items)


@colors_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('colors.update')
def update(id):
    color = Color.query.get_or_404(id)
    color.name = request.form.get('name', color.name).strip()
    color.hex = request.form.get('hex', color.hex).strip()
    set_audit_fields(color)
    db.session.commit()
    flash('Color actualizado.', 'success')
    return redirect(url_for('colors.show', id=id))


@colors_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('colors.destroy')
def destroy(id):
    color = Color.query.get_or_404(id)
    from datetime import datetime
    color.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Color eliminado.', 'success')
    return redirect(url_for('colors.index'))


@colors_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('colors.update')
def restore(id):
    color = Color.query.get_or_404(id)
    color.deleted_at = None
    db.session.commit()
    flash('Color restaurado.', 'success')
    return redirect(url_for('colors.index'))
