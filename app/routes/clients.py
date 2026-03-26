from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import Client, Country, Warehouse
from sqlalchemy import func
from datetime import datetime

clients_bp = Blueprint('clients', __name__)


@clients_bp.route('/')
@login_required
@permission_required('clients.index')
def index():
    search = request.args.get('search', '')
    query = Client.query.filter(Client.deleted_at.is_(None))
    if search:
        query = query.filter(
            db.or_(
                Client.name.ilike(f'%{search}%'),
                Client.document_number.ilike(f'%{search}%'),
                Client.email.ilike(f'%{search}%')
            )
        )
    clients = query.order_by(Client.id.desc()).all()
    return render_template('clients/index.html', clients=clients, search=search)


@clients_bp.route('/create')
@login_required
@permission_required('clients.create')
def create():
    countries = Country.query.order_by(Country.name).all()
    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    return render_template('clients/create.html', countries=countries, warehouses=warehouses)


@clients_bp.route('/store', methods=['POST'])
@login_required
@permission_required('clients.create')
def store():
    name = request.form.get('name', '').strip()
    if not name:
        flash('El nombre del cliente es requerido.', 'danger')
        return redirect(url_for('clients.create'))

    client = Client(
        client_type=request.form.get('client_type', '').strip(),
        document_number=request.form.get('document_number', '').strip(),
        name=name,
        email=request.form.get('email', '').strip(),
        phone=request.form.get('phone', '').strip(),
        address=request.form.get('address', '').strip(),
        website=request.form.get('website', '').strip(),
        zip_code=request.form.get('zip_code', '').strip(),
        country_id=request.form.get('country_id') or None,
        credit=bool(request.form.get('credit')),
        credit_amount=request.form.get('credit_amount', 0) or 0,
        observation=request.form.get('observation', '').strip(),
        warehouse_id=request.form.get('warehouse_id') or None,
    )
    set_audit_fields(client, is_create=True)
    db.session.add(client)
    db.session.commit()
    flash('Cliente creado exitosamente.', 'success')
    return redirect(url_for('clients.show', id=client.id))


@clients_bp.route('/<int:id>')
@login_required
@permission_required('clients.show')
def show(id):
    client = Client.query.get_or_404(id)
    countries = Country.query.order_by(Country.name).all()
    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).all()
    return render_template('clients/show.html', client=client, countries=countries, warehouses=warehouses)


@clients_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('clients.update')
def update(id):
    client = Client.query.get_or_404(id)
    client.client_type = request.form.get('client_type', client.client_type).strip()
    client.document_number = request.form.get('document_number', client.document_number).strip()
    client.name = request.form.get('name', client.name).strip()
    client.email = request.form.get('email', client.email).strip()
    client.phone = request.form.get('phone', client.phone).strip()
    client.address = request.form.get('address', client.address).strip()
    client.website = request.form.get('website', client.website).strip()
    client.zip_code = request.form.get('zip_code', client.zip_code).strip()
    client.country_id = request.form.get('country_id') or client.country_id
    client.credit = bool(request.form.get('credit'))
    client.credit_amount = request.form.get('credit_amount', client.credit_amount) or 0
    client.observation = request.form.get('observation', client.observation).strip()
    client.warehouse_id = request.form.get('warehouse_id') or client.warehouse_id
    set_audit_fields(client)
    db.session.commit()
    flash('Cliente actualizado.', 'success')
    return redirect(url_for('clients.show', id=id))


@clients_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('clients.destroy')
def destroy(id):
    client = Client.query.get_or_404(id)
    client.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Cliente eliminado.', 'success')
    return redirect(url_for('clients.index'))


@clients_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('clients.update')
def restore(id):
    client = Client.query.get_or_404(id)
    client.deleted_at = None
    db.session.commit()
    flash('Cliente restaurado.', 'success')
    return redirect(url_for('clients.index'))
