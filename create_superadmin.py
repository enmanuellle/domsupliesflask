"""Create superadmin user with all permissions."""
from app import create_app
from app.extensions import db
from app.models.user import User, Role, Permission, user_roles

app = create_app()

PERMISSIONS = [
    'dashboard.index',
    'users.index', 'users.create', 'users.show', 'users.update', 'users.destroy', 'users.edit',
    'role.index', 'role.create', 'role.show', 'role.update', 'role.destroy', 'role.edit',
    'clients.index', 'clients.create', 'clients.show', 'clients.update', 'clients.destroy', 'clients.edit',
    'suppliers.index', 'suppliers.create', 'suppliers.show', 'suppliers.update', 'suppliers.destroy', 'suppliers.edit',
    'categories.index', 'categories.create', 'categories.show', 'categories.update', 'categories.destroy', 'categories.edit',
    'brands.index', 'brands.create', 'brands.show', 'brands.update', 'brands.destroy', 'brands.edit',
    'models.index', 'models.create', 'models.show', 'models.update', 'models.destroy', 'models.edit',
    'colors.index', 'colors.create', 'colors.show', 'colors.update', 'colors.destroy', 'colors.edit',
    'unittypes.index', 'unittypes.create', 'unittypes.show', 'unittypes.update', 'unittypes.destroy', 'unittypes.edit',
    'warehouses.index', 'warehouses.create', 'warehouses.show', 'warehouses.update', 'warehouses.destroy', 'warehouses.edit',
    'taxs.index', 'taxs.create', 'taxs.show', 'taxs.update', 'taxs.destroy', 'taxs.edit',
    'shippingrates.index', 'shippingrates.create', 'shippingrates.show', 'shippingrates.update', 'shippingrates.destroy', 'shippingrates.edit',
    'items.index', 'items.create', 'items.show', 'items.update', 'items.destroy', 'items.edit',
    'buys.index', 'buys.create', 'buys.show', 'buys.update', 'buys.destroy', 'buys.edit', 'buys.productstobuy',
    'transfers.index', 'transfers.create', 'transfers.show', 'transfers.update', 'transfers.destroy', 'transfers.edit', 'transfers.reportsdue',
    'notedelivery.index', 'notedelivery.create', 'notedelivery.show', 'notedelivery.update', 'notedelivery.destroy', 'notedelivery.edit',
    'notereturn.index', 'notereturn.create', 'notereturn.show', 'notereturn.update', 'notereturn.destroy', 'notereturn.edit',
    'lossinvoice.index', 'lossinvoice.create', 'lossinvoice.show', 'lossinvoice.update', 'lossinvoice.destroy', 'lossinvoice.edit',
    'customerarea.index',
    'guides.index', 'guides.create', 'guides.show', 'guides.update', 'guides.destroy', 'guides.edit',
]

with app.app_context():
    existing = User.query.filter_by(email='superadmin@domsupplies.com').first()
    if existing:
        print(f'Usuario existe id={existing.id}. Actualizando clave...')
        existing.set_password('123456')
        db.session.commit()
    else:
        user = User(name='Super Administrador', email='superadmin@domsupplies.com')
        user.set_password('123456')
        db.session.add(user)
        db.session.flush()
        print(f'Usuario creado id={user.id}')

        role = Role.query.filter_by(name='SuperUser').first()
        if not role:
            for pn in PERMISSIONS:
                if not Permission.query.filter_by(name=pn).first():
                    db.session.add(Permission(name=pn, guard_name='web'))
            db.session.flush()

            role = Role(name='SuperUser', guard_name='web')
            db.session.add(role)
            db.session.flush()

            for pn in PERMISSIONS:
                p = Permission.query.filter_by(name=pn).first()
                if p:
                    role.permissions.append(p)
            db.session.flush()
            print(f'Rol SuperUser creado con {len(PERMISSIONS)} permisos')
        else:
            # Ensure all permissions exist and are assigned
            for pn in PERMISSIONS:
                p = Permission.query.filter_by(name=pn).first()
                if not p:
                    p = Permission(name=pn, guard_name='web')
                    db.session.add(p)
                    db.session.flush()
                if p not in role.permissions.all():
                    role.permissions.append(p)
            db.session.flush()
            print(f'Rol SuperUser encontrado id={role.id}, permisos actualizados')

        model_type = r'App\Models\User'
        db.session.execute(
            user_roles.insert().values(role_id=role.id, model_type=model_type, model_id=user.id)
        )
        db.session.commit()
        print('Rol asignado.')

    print()
    print('=== CREDENCIALES ===')
    print('Email: superadmin@domsupplies.com')
    print('Clave: 123456')
    print('====================')
