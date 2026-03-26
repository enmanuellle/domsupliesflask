from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import User, Role, Warehouse
from sqlalchemy import func
from datetime import datetime

users_bp = Blueprint('users', __name__)


@users_bp.route('/')
@login_required
@permission_required('users.index')
def index():
    search = request.args.get('search', '')
    query = User.query.filter(User.deleted_at.is_(None))
    if search:
        query = query.filter(
            db.or_(
                User.name.ilike(f'%{search}%'),
                User.email.ilike(f'%{search}%')
            )
        )
    users = query.order_by(User.id.desc()).all()
    return render_template('users/index.html', users=users, search=search)


@users_bp.route('/create')
@login_required
@permission_required('users.create')
def create():
    roles = Role.query.filter().order_by(Role.name).all()
    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).order_by(Warehouse.name).all()
    return render_template('users/create.html', roles=roles, warehouses=warehouses)


@users_bp.route('/store', methods=['POST'])
@login_required
@permission_required('users.create')
def store():
    name = request.form.get('name', '').strip()
    email = request.form.get('email', '').strip()
    password = request.form.get('password', '')

    if not name or not email or not password:
        flash('Nombre, email y contraseña son requeridos.', 'danger')
        return redirect(url_for('users.create'))

    if User.query.filter_by(email=email).first():
        flash('Este email ya está registrado.', 'danger')
        return redirect(url_for('users.create'))

    user = User(
        name=name,
        email=email,
        is_active=bool(request.form.get('is_active', True)),
    )
    user.set_password(password)
    set_audit_fields(user, is_create=True)
    db.session.add(user)
    db.session.flush()

    # Assign roles
    role_ids = request.form.getlist('roles')
    if role_ids:
        roles = Role.query.filter(Role.id.in_(role_ids)).all()
        user.roles = roles

    # Assign warehouses
    warehouse_ids = request.form.getlist('warehouses')
    if warehouse_ids:
        warehouses = Warehouse.query.filter(Warehouse.id.in_(warehouse_ids)).all()
        user.warehouses = warehouses

    db.session.commit()
    flash('Usuario creado exitosamente.', 'success')
    return redirect(url_for('users.show', id=user.id))


@users_bp.route('/<int:id>')
@login_required
@permission_required('users.show')
def show(id):
    user = User.query.get_or_404(id)
    roles = Role.query.filter().order_by(Role.name).all()
    warehouses = Warehouse.query.filter(Warehouse.deleted_at.is_(None)).order_by(Warehouse.name).all()
    return render_template('users/show.html', user=user, roles=roles, warehouses=warehouses)


@users_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('users.update')
def update(id):
    user = User.query.get_or_404(id)
    user.name = request.form.get('name', user.name).strip()
    user.email = request.form.get('email', user.email).strip()
    user.is_active = bool(request.form.get('is_active'))

    password = request.form.get('password', '')
    if password:
        user.set_password(password)

    # Update roles
    role_ids = request.form.getlist('roles')
    if role_ids:
        roles = Role.query.filter(Role.id.in_(role_ids)).all()
        user.roles = roles
    else:
        user.roles = []

    # Update warehouses
    warehouse_ids = request.form.getlist('warehouses')
    if warehouse_ids:
        warehouses = Warehouse.query.filter(Warehouse.id.in_(warehouse_ids)).all()
        user.warehouses = warehouses
    else:
        user.warehouses = []

    set_audit_fields(user)
    db.session.commit()
    flash('Usuario actualizado.', 'success')
    return redirect(url_for('users.show', id=id))


@users_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('users.destroy')
def destroy(id):
    user = User.query.get_or_404(id)
    if user.id == current_user.id:
        flash('No puedes eliminar tu propio usuario.', 'danger')
        return redirect(url_for('users.index'))
    user.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Usuario eliminado.', 'success')
    return redirect(url_for('users.index'))


@users_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('users.update')
def restore(id):
    user = User.query.get_or_404(id)
    user.deleted_at = None
    db.session.commit()
    flash('Usuario restaurado.', 'success')
    return redirect(url_for('users.index'))
