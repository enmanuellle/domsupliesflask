from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import Role, Permission
from sqlalchemy import func

roles_bp = Blueprint('roles', __name__)

# Module definitions with Spanish labels and icons
MODULES = [
    ('dashboard', 'Dashboard', 'fa-gauge'),
    ('users', 'Usuarios', 'fa-users'),
    ('roles', 'Roles', 'fa-unlock-keyhole'),
    ('clients', 'Clientes', 'fa-users-line'),
    ('suppliers', 'Proveedores', 'fa-people-carry-box'),
    ('warehouses', 'Almacenes', 'fa-warehouse'),
    ('inventory', 'Inventario', 'fa-cubes'),
    ('items', 'Productos', 'fa-box-open'),
    ('categories', 'Categorias', 'fa-diagram-project'),
    ('brands', 'Marcas', 'fa-certificate'),
    ('models', 'Modelos', 'fa-tags'),
    ('colors', 'Colores', 'fa-swatchbook'),
    ('unittypes', 'Tipos de Unidad', 'fa-clipboard-list'),
    ('buys', 'Compras', 'fa-cart-shopping'),
    ('transfers', 'Transferencias', 'fa-arrow-right-arrow-left'),
    ('guides', 'Guias', 'fa-book'),
    ('notedelivery', 'Facturas', 'fa-file-invoice'),
    ('notereturn', 'Devoluciones', 'fa-arrow-rotate-left'),
    ('lossinvoice', 'Perdidas', 'fa-box-archive'),
    ('finance', 'Finanzas', 'fa-coins'),
    ('customerarea', 'Area de Clientes', 'fa-users-rectangle'),
    ('reports', 'Reportes', 'fa-folder-tree'),
    ('taxs', 'Impuestos', 'fa-filter-circle-dollar'),
    ('shippingrates', 'Tarifas de Envio', 'fa-truck-fast'),
]


def get_module_permissions():
    """Get module-level permissions (no dot in name) with labels."""
    module_perms = []
    all_perms = Permission.query.order_by(Permission.name).all()
    module_map = {m[0]: m for m in MODULES}

    for p in all_perms:
        if '.' not in p.name and p.name in module_map:
            mod = module_map[p.name]
            module_perms.append({
                'id': p.id,
                'key': p.name,
                'label': mod[1],
                'icon': mod[2],
            })
    return module_perms


@roles_bp.route('/')
@login_required
@permission_required('roles.index')
def index():
    search = request.args.get('search', '')
    query = Role.query
    if search:
        query = query.filter(Role.name.ilike(f'%{search}%'))
    roles = query.order_by(Role.id.desc()).all()

    # Count module permissions per role
    for role in roles:
        role.module_count = sum(1 for p in role.permissions if '.' not in p.name)

    return render_template('roles/index.html', roles=roles, search=search)


@roles_bp.route('/create')
@login_required
@permission_required('roles.create')
def create():
    modules = get_module_permissions()
    return render_template('roles/create.html', modules=modules)


@roles_bp.route('/store', methods=['POST'])
@login_required
@permission_required('roles.create')
def store():
    name = request.form.get('name', '').strip()
    if not name:
        flash('El nombre del rol es requerido.', 'danger')
        return redirect(url_for('roles.create'))

    if Role.query.filter(func.lower(Role.name) == name.lower()).first():
        flash('Este rol ya existe.', 'danger')
        return redirect(url_for('roles.create'))

    role = Role(name=name)
    db.session.add(role)
    db.session.flush()

    # Assign module permissions
    permission_ids = request.form.getlist('permissions')
    if permission_ids:
        perms = Permission.query.filter(Permission.id.in_(permission_ids)).all()
        role.permissions = perms

    db.session.commit()
    flash('Rol creado exitosamente.', 'success')
    return redirect(url_for('roles.show', id=role.id))


@roles_bp.route('/<int:id>')
@login_required
@permission_required('roles.show')
def show(id):
    role = Role.query.get_or_404(id)
    modules = get_module_permissions()
    role_perm_ids = set(p.id for p in role.permissions)

    from app.models.user import user_roles
    user_count = db.session.query(func.count()).select_from(user_roles).filter(
        user_roles.c.role_id == id
    ).scalar() or 0

    return render_template('roles/show.html', role=role, modules=modules,
                           role_perm_ids=role_perm_ids, user_count=user_count)


@roles_bp.route('/<int:id>/update', methods=['POST'])
@login_required
@permission_required('roles.update')
def update(id):
    role = Role.query.get_or_404(id)
    role.name = request.form.get('name', role.name).strip()

    permission_ids = request.form.getlist('permissions')
    if permission_ids:
        perms = Permission.query.filter(Permission.id.in_(permission_ids)).all()
        role.permissions = perms
    else:
        role.permissions = []

    db.session.commit()
    flash('Rol actualizado.', 'success')
    return redirect(url_for('roles.show', id=id))


@roles_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('roles.destroy')
def destroy(id):
    role = Role.query.get_or_404(id)
    db.session.delete(role)
    db.session.commit()
    flash('Rol eliminado.', 'success')
    return redirect(url_for('roles.index'))
