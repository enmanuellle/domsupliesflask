from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import Supplier, Country, Buy
from sqlalchemy import func
from datetime import datetime

suppliers_bp = Blueprint('suppliers', __name__)


@suppliers_bp.route('/')
@login_required
@permission_required('suppliers.index')
def index():
    search = request.args.get('search', '')
    query = Supplier.query.filter(Supplier.deleted_at.is_(None))
    if search:
        query = query.filter(
            db.or_(
                Supplier.name.ilike(f'%{search}%'),
                Supplier.document_number.ilike(f'%{search}%'),
                Supplier.email.ilike(f'%{search}%')
            )
        )
    suppliers = query.order_by(Supplier.id.desc()).all()
    return render_template('suppliers/index.html', suppliers=suppliers, search=search)


@suppliers_bp.route('/create')
@login_required
@permission_required('suppliers.create')
def create():
    countries = Country.query.order_by(Country.name).all()
    return render_template('suppliers/create.html', countries=countries)


@suppliers_bp.route('/store', methods=['POST'])
@login_required
@permission_required('suppliers.create')
def store():
    name = request.form.get('name', '').strip()
    if not name:
        flash('El nombre del proveedor es requerido.', 'danger')
        return redirect(url_for('suppliers.create'))

    supplier = Supplier(
        supplier_type=request.form.get('supplier_type', '').strip(),
        document_number=request.form.get('document_number', '').strip(),
        name=name,
        email=request.form.get('email', '').strip(),
        phone=request.form.get('phone', '').strip(),
        website=request.form.get('website', '').strip(),
        zip_code=request.form.get('zip_code', '').strip(),
        address=request.form.get('address', '').strip(),
        country_id=request.form.get('country_id') or None,
        credit=bool(request.form.get('credit')),
        credit_amount=request.form.get('credit_amount', 0) or 0,
        observation=request.form.get('observation', '').strip(),
    )
    set_audit_fields(supplier, is_create=True)
    db.session.add(supplier)
    db.session.commit()
    flash('Proveedor creado exitosamente.', 'success')
    return redirect(url_for('suppliers.show', id=supplier.id))


@suppliers_bp.route('/<int:id>')
@login_required
@permission_required('suppliers.show')
def show(id):
    supplier = Supplier.query.get_or_404(id)
    buys = Buy.query.filter_by(supplier_id=id).filter(Buy.deleted_at.is_(None)).order_by(Buy.id.desc()).all()
    countries = Country.query.order_by(Country.name).all()
    return render_template('suppliers/show.html', supplier=supplier, buys=buys, countries=countries)


@suppliers_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('suppliers.update')
def update(id):
    supplier = Supplier.query.get_or_404(id)
    supplier.supplier_type = request.form.get('supplier_type', supplier.supplier_type).strip()
    supplier.document_number = request.form.get('document_number', supplier.document_number).strip()
    supplier.name = request.form.get('name', supplier.name).strip()
    supplier.email = request.form.get('email', supplier.email).strip()
    supplier.phone = request.form.get('phone', supplier.phone).strip()
    supplier.website = request.form.get('website', supplier.website).strip()
    supplier.zip_code = request.form.get('zip_code', supplier.zip_code).strip()
    supplier.address = request.form.get('address', supplier.address).strip()
    supplier.country_id = request.form.get('country_id') or supplier.country_id
    supplier.credit = bool(request.form.get('credit'))
    supplier.credit_amount = request.form.get('credit_amount', supplier.credit_amount) or 0
    supplier.observation = request.form.get('observation', supplier.observation).strip()
    set_audit_fields(supplier)
    db.session.commit()
    flash('Proveedor actualizado.', 'success')
    return redirect(url_for('suppliers.show', id=id))


@suppliers_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('suppliers.destroy')
def destroy(id):
    supplier = Supplier.query.get_or_404(id)
    supplier.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Proveedor eliminado.', 'success')
    return redirect(url_for('suppliers.index'))


@suppliers_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('suppliers.update')
def restore(id):
    supplier = Supplier.query.get_or_404(id)
    supplier.deleted_at = None
    db.session.commit()
    flash('Proveedor restaurado.', 'success')
    return redirect(url_for('suppliers.index'))
