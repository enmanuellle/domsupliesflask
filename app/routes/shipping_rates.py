from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import ShippingRate, Supplier
from sqlalchemy import func
from datetime import datetime

shipping_rates_bp = Blueprint('shipping_rates', __name__)


@shipping_rates_bp.route('/')
@login_required
@permission_required('shipping_rates.index')
def index():
    search = request.args.get('search', '')
    query = ShippingRate.query
    if search:
        query = query.join(Supplier).filter(Supplier.name.ilike(f'%{search}%'))
    shipping_rates = query.order_by(ShippingRate.id.desc()).all()
    return render_template('shippingrates/index.html', shipping_rates=shipping_rates, search=search)


@shipping_rates_bp.route('/store', methods=['POST'])
@login_required
@permission_required('shipping_rates.create')
def store():
    rate = request.form.get('price', request.form.get('rate', '')).strip()
    supplier_id = request.form.get('supplier_id')
    if not rate:
        flash('La tarifa es requerida.', 'danger')
        return redirect(url_for('shipping_rates.index'))
    shipping_rate = ShippingRate(
        rate=float(rate) if rate else 0,
        supplier_id=supplier_id or None
    )
    set_audit_fields(shipping_rate, is_create=True)
    db.session.add(shipping_rate)
    db.session.commit()
    flash('Tarifa de envío creada exitosamente.', 'success')
    return redirect(url_for('shipping_rates.index'))


@shipping_rates_bp.route('/<int:id>')
@login_required
@permission_required('shipping_rates.show')
def show(id):
    shipping_rate = ShippingRate.query.get_or_404(id)
    suppliers = Supplier.query.filter(Supplier.deleted_at.is_(None)).order_by(Supplier.name).all()
    return render_template('shippingrates/show.html', shipping_rate=shipping_rate, suppliers=suppliers)


@shipping_rates_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('shipping_rates.update')
def update(id):
    shipping_rate = ShippingRate.query.get_or_404(id)
    rate = request.form.get('price', request.form.get('rate', ''))
    if rate:
        shipping_rate.rate = float(rate)
    shipping_rate.supplier_id = request.form.get('supplier_id') or shipping_rate.supplier_id
    set_audit_fields(shipping_rate)
    db.session.commit()
    flash('Tarifa de envío actualizada.', 'success')
    return redirect(url_for('shipping_rates.show', id=id))


@shipping_rates_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('shipping_rates.destroy')
def destroy(id):
    shipping_rate = ShippingRate.query.get_or_404(id)
    db.session.delete(shipping_rate)
    db.session.commit()
    flash('Tarifa de envio eliminada.', 'success')
    return redirect(url_for('shipping_rates.index'))
