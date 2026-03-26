from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import UnitType
from sqlalchemy import func

unit_types_bp = Blueprint('unit_types', __name__)


@unit_types_bp.route('/')
@login_required
@permission_required('unit_types.index')
def index():
    search = request.args.get('search', '')
    query = UnitType.query.filter(UnitType.deleted_at.is_(None))
    if search:
        query = query.filter(UnitType.name.ilike(f'%{search}%'))
    unit_types = query.order_by(UnitType.id.desc()).all()
    return render_template('unittypes/index.html', unit_types=unit_types, search=search)


@unit_types_bp.route('/store', methods=['POST'])
@login_required
@permission_required('unit_types.create')
def store():
    name = request.form.get('name', '').strip()
    description = request.form.get('description', '').strip()
    if not name:
        flash('El nombre del tipo de unidad es requerido.', 'danger')
        return redirect(url_for('unit_types.index'))
    if UnitType.query.filter(func.lower(UnitType.name) == name.lower(), UnitType.deleted_at.is_(None)).first():
        flash('Este tipo de unidad ya existe.', 'danger')
        return redirect(url_for('unit_types.index'))
    unit_type = UnitType(name=name, description=description)
    set_audit_fields(unit_type, is_create=True)
    db.session.add(unit_type)
    db.session.commit()
    flash('Tipo de unidad creado exitosamente.', 'success')
    return redirect(url_for('unit_types.index'))


@unit_types_bp.route('/<int:id>')
@login_required
@permission_required('unit_types.show')
def show(id):
    unit_type = UnitType.query.get_or_404(id)
    return render_template('unittypes/show.html', unit_type=unit_type)


@unit_types_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('unit_types.update')
def update(id):
    unit_type = UnitType.query.get_or_404(id)
    unit_type.name = request.form.get('name', unit_type.name).strip()
    unit_type.description = request.form.get('description', unit_type.description).strip()
    set_audit_fields(unit_type)
    db.session.commit()
    flash('Tipo de unidad actualizado.', 'success')
    return redirect(url_for('unit_types.show', id=id))


@unit_types_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('unit_types.destroy')
def destroy(id):
    unit_type = UnitType.query.get_or_404(id)
    from datetime import datetime
    unit_type.deleted_at = datetime.utcnow()
    db.session.commit()
    flash('Tipo de unidad eliminado.', 'success')
    return redirect(url_for('unit_types.index'))


@unit_types_bp.route('/<int:id>/restore', methods=['POST'])
@login_required
@permission_required('unit_types.update')
def restore(id):
    unit_type = UnitType.query.get_or_404(id)
    unit_type.deleted_at = None
    db.session.commit()
    flash('Tipo de unidad restaurado.', 'success')
    return redirect(url_for('unit_types.index'))
