from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import Category, Item
from sqlalchemy import func

categories_bp = Blueprint('categories', __name__)


@categories_bp.route('/')
@login_required
@permission_required('categories.index')
def index():
    search = request.args.get('search', '')
    query = Category.query.filter(Category.deleted_at.is_(None))
    if search:
        query = query.filter(Category.category.ilike(f'%{search}%'))
    categories = query.order_by(Category.id.desc()).all()
    counts = db.session.query(
        Item.category_id, func.count().label('cnt')
    ).filter(Item.deleted_at.is_(None), Item.category_id.isnot(None)
    ).group_by(Item.category_id).all()
    count_map = {c.category_id: c.cnt for c in counts}
    for c in categories:
        c.item_count = count_map.get(c.id, 0)
    return render_template('categories/index.html', categories=categories, search=search)


@categories_bp.route('/store', methods=['POST'])
@login_required
@permission_required('categories.create')
def store():
    category_name = request.form.get('category', '').strip()
    if not category_name:
        flash('El nombre de la categoría es requerido.', 'danger')
        return redirect(url_for('categories.index'))
    if Category.query.filter(func.lower(Category.category) == category_name.lower(), Category.deleted_at.is_(None)).first():
        flash('Esta categoría ya existe.', 'danger')
        return redirect(url_for('categories.index'))
    category = Category(category=category_name)
    set_audit_fields(category, is_create=True)
    db.session.add(category)
    db.session.commit()
    flash('Categoría creada exitosamente.', 'success')
    return redirect(url_for('categories.index'))


@categories_bp.route('/<int:id>')
@login_required
@permission_required('categories.show')
def show(id):
    category = Category.query.get_or_404(id)
    items = Item.query.filter_by(category_id=id).filter(Item.deleted_at.is_(None)).all()
    return render_template('categories/show.html', category=category, items=items)


@categories_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('categories.update')
def update(id):
    category = Category.query.get_or_404(id)
    category.category = request.form.get('category', category.category).strip()
    set_audit_fields(category)
    db.session.commit()
    flash('Categoría actualizada.', 'success')
    return redirect(url_for('categories.show', id=id))


@categories_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('categories.destroy')
def destroy(id):
    category = Category.query.get_or_404(id)
    from datetime import datetime
    category.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Categoría eliminada.', 'success')
    return redirect(url_for('categories.index'))


@categories_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('categories.update')
def restore(id):
    category = Category.query.get_or_404(id)
    category.deleted_at = None
    db.session.commit()
    flash('Categoría restaurada.', 'success')
    return redirect(url_for('categories.index'))
