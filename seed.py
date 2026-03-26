"""
Seed script to initialize the database with roles, permissions and admin user.
Run: python seed.py
"""
from app import create_app
from app.extensions import db
from app.models.user import User, Role, Permission, role_permissions

app = create_app()

# All permissions matching the original Laravel system
PERMISSIONS = [
    'dashboard.index',
    'users.index', 'users.create', 'users.show', 'users.update', 'users.destroy',
    'role.index', 'role.create', 'role.show', 'role.update', 'role.destroy',
    'clients.index', 'clients.create', 'clients.show', 'clients.update', 'clients.destroy',
    'suppliers.index', 'suppliers.create', 'suppliers.show', 'suppliers.update', 'suppliers.destroy',
    'categories.index', 'categories.create', 'categories.show', 'categories.update', 'categories.destroy',
    'brands.index', 'brands.create', 'brands.show', 'brands.update', 'brands.destroy',
    'models.index', 'models.create', 'models.show', 'models.update', 'models.destroy',
    'colors.index', 'colors.create', 'colors.show', 'colors.update', 'colors.destroy',
    'unittypes.index', 'unittypes.create', 'unittypes.show', 'unittypes.update', 'unittypes.destroy',
    'warehouses.index', 'warehouses.create', 'warehouses.show', 'warehouses.update', 'warehouses.destroy',
    'taxs.index', 'taxs.create', 'taxs.show', 'taxs.update', 'taxs.destroy',
    'shippingrates.index', 'shippingrates.create', 'shippingrates.show', 'shippingrates.update', 'shippingrates.destroy',
    'items.index', 'items.create', 'items.show', 'items.update', 'items.destroy',
    'buys.index', 'buys.create', 'buys.show', 'buys.update', 'buys.destroy', 'buys.productstobuy',
    'transfers.index', 'transfers.create', 'transfers.show', 'transfers.update', 'transfers.destroy', 'transfers.reportsdue',
    'notedelivery.index', 'notedelivery.create', 'notedelivery.show', 'notedelivery.update', 'notedelivery.destroy',
    'notereturn.index', 'notereturn.create', 'notereturn.show', 'notereturn.update', 'notereturn.destroy',
    'lossinvoice.index', 'lossinvoice.create', 'lossinvoice.show', 'lossinvoice.update', 'lossinvoice.destroy',
    'customerarea.index',
    'guides.index', 'guides.create', 'guides.show', 'guides.update', 'guides.destroy',
]


def seed():
    with app.app_context():
        db.create_all()
        print('Tables created.')

        # Create permissions - batch insert to avoid autoflush issues
        existing = {p.name for p in Permission.query.all()}
        new_perms = [Permission(name=p, guard_name='web') for p in PERMISSIONS if p not in existing]
        if new_perms:
            for p in new_perms:
                db.session.add(p)
            db.session.commit()
        print(f'{len(PERMISSIONS)} permissions ensured.')

        # Create roles
        roles_data = [
            ('SuperUser', PERMISSIONS),
            ('Admin', [p for p in PERMISSIONS if not p.startswith('role.') and not p.startswith('users.')]),
            ('User', ['dashboard.index', 'items.index', 'items.show', 'warehouses.index', 'warehouses.show',
                       'transfers.index', 'transfers.show', 'buys.index', 'buys.show',
                       'notedelivery.index', 'notedelivery.show', 'customerarea.index']),
            ('Clientes', ['customerarea.index']),
        ]

        for role_name, perm_names in roles_data:
            role = Role.query.filter_by(name=role_name).first()
            if not role:
                role = Role(name=role_name, guard_name='web')
                db.session.add(role)
                db.session.flush()

            # Assign permissions
            perms = Permission.query.filter(Permission.name.in_(perm_names)).all()
            role.permissions = perms
        db.session.commit()
        print('Roles created with permissions.')

        # Create admin user
        admin = User.query.filter_by(email='admin@domsupplies.com').first()
        if not admin:
            admin = User(name='Administrador', email='admin@domsupplies.com')
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.flush()

            # Assign SuperUser role
            superuser_role = Role.query.filter_by(name='SuperUser').first()
            if superuser_role:
                from app.models.user import user_roles
                db.session.execute(
                    user_roles.insert().values(
                        role_id=superuser_role.id,
                        model_type='App\\Models\\User',
                        model_id=admin.id
                    )
                )
            db.session.commit()
            print(f'Admin user created: admin@domsupplies.com / admin123')
        else:
            print('Admin user already exists.')

        print('\nSeed completed successfully!')
        print('Run the app: python run.py')
        print(f'Login: admin@domsupplies.com / admin123')


if __name__ == '__main__':
    seed()
