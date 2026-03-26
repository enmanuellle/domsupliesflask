from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import Tax
from sqlalchemy import func
from datetime import datetime

taxes_bp = Blueprint('taxes', __name__)


@taxes_bp.route('/')
@login_required
@permission_required('taxes.index')
def index():
    search = request.args.get('search', '')
    query = Tax.query
    if search:
        query = query.filter(Tax.type.ilike(f'%{search}%'))
    taxes = query.order_by(Tax.id.desc()).all()
    return render_template('taxes/index.html', taxes=taxes, search=search)


@taxes_bp.route('/store', methods=['POST'])
@login_required
@permission_required('taxes.create')
def store():
    tax_type = request.form.get('name', request.form.get('type', '')).strip()
    tax_value = request.form.get('percentage', request.form.get('tax', '')).strip()
    if not tax_type:
        flash('El tipo de impuesto es requerido.', 'danger')
        return redirect(url_for('taxes.index'))
    tax = Tax(type=tax_type, tax=float(tax_value) if tax_value else 0)
    set_audit_fields(tax, is_create=True)
    db.session.add(tax)
    db.session.commit()
    flash('Impuesto creado exitosamente.', 'success')
    return redirect(url_for('taxes.index'))


@taxes_bp.route('/<int:id>')
@login_required
@permission_required('taxes.show')
def show(id):
    tax = Tax.query.get_or_404(id)
    return render_template('taxes/show.html', tax=tax)


@taxes_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('taxes.update')
def update(id):
    tax = Tax.query.get_or_404(id)
    tax.type = request.form.get('name', request.form.get('type', tax.type)).strip()
    tax_value = request.form.get('percentage', request.form.get('tax', ''))
    if tax_value:
        tax.tax = float(tax_value)
    set_audit_fields(tax)
    db.session.commit()
    flash('Impuesto actualizado.', 'success')
    return redirect(url_for('taxes.show', id=id))


@taxes_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('taxes.destroy')
def destroy(id):
    tax = Tax.query.get_or_404(id)
    db.session.delete(tax)
    db.session.commit()
    flash('Impuesto eliminado.', 'success')
    return redirect(url_for('taxes.index'))
