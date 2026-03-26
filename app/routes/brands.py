from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import Brand, Item
from sqlalchemy import func

brands_bp = Blueprint('brands', __name__)


@brands_bp.route('/')
@login_required
@permission_required('brands.index')
def index():
    search = request.args.get('search', '')
    query = Brand.query.filter(Brand.deleted_at.is_(None))
    if search:
        query = query.filter(Brand.brand.ilike(f'%{search}%'))
    brands = query.order_by(Brand.id.desc()).all()
    # Count items per brand in ONE query
    counts = db.session.query(
        Item.brand_id, func.count().label('cnt')
    ).filter(Item.deleted_at.is_(None), Item.brand_id.isnot(None)
    ).group_by(Item.brand_id).all()
    count_map = {c.brand_id: c.cnt for c in counts}
    for b in brands:
        b.item_count = count_map.get(b.id, 0)
    return render_template('brands/index.html', brands=brands, search=search)


@brands_bp.route('/store', methods=['POST'])
@login_required
@permission_required('brands.create')
def store():
    brand_name = request.form.get('brand', '').strip()
    if not brand_name:
        flash('El nombre de la marca es requerido.', 'danger')
        return redirect(url_for('brands.index'))
    if Brand.query.filter(func.lower(Brand.brand) == brand_name.lower(), Brand.deleted_at.is_(None)).first():
        flash('Esta marca ya existe.', 'danger')
        return redirect(url_for('brands.index'))
    brand = Brand(brand=brand_name)
    set_audit_fields(brand, is_create=True)
    db.session.add(brand)
    db.session.commit()
    flash('Marca creada exitosamente.', 'success')
    return redirect(url_for('brands.index'))


@brands_bp.route('/<int:id>')
@login_required
@permission_required('brands.show')
def show(id):
    brand = Brand.query.get_or_404(id)
    items = Item.query.filter_by(brand_id=id).filter(Item.deleted_at.is_(None)).all()
    return render_template('brands/show.html', brand=brand, items=items)


@brands_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('brands.update')
def update(id):
    brand = Brand.query.get_or_404(id)
    brand.brand = request.form.get('brand', brand.brand).strip()
    set_audit_fields(brand)
    db.session.commit()
    flash('Marca actualizada.', 'success')
    return redirect(url_for('brands.show', id=id))


@brands_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('brands.destroy')
def destroy(id):
    brand = Brand.query.get_or_404(id)
    from datetime import datetime
    brand.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Marca eliminada.', 'success')
    return redirect(url_for('brands.index'))


@brands_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('brands.update')
def restore(id):
    brand = Brand.query.get_or_404(id)
    brand.deleted_at = None
    db.session.commit()
    flash('Marca restaurada.', 'success')
    return redirect(url_for('brands.index'))
