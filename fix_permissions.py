"""Fix all missing permissions and assign to SuperUser role."""
import re, os
from app import create_app
from app.extensions import db
from app.models.user import Permission, Role

app = create_app()

with app.app_context():
    # Collect all permissions used in route decorators
    route_perms = set()
    routes_dir = os.path.join('app', 'routes')
    for fname in os.listdir(routes_dir):
        if fname.endswith('.py'):
            with open(os.path.join(routes_dir, fname), encoding='utf-8') as f:
                content = f.read()
                matches = re.findall(r"permission_required\('([^']+)'\)", content)
                route_perms.update(matches)

    # Also collect permissions used in templates with can()
    for root, dirs, files in os.walk(os.path.join('app', 'templates')):
        for fname in files:
            if fname.endswith('.html'):
                with open(os.path.join(root, fname), encoding='utf-8') as f:
                    content = f.read()
                    matches = re.findall(r"can\('([^']+)'\)", content)
                    route_perms.update(matches)

    # Add all missing permissions to DB
    added = 0
    for pn in sorted(route_perms):
        if not Permission.query.filter_by(name=pn).first():
            db.session.add(Permission(name=pn, guard_name='web'))
            added += 1
            print(f"  + {pn}")
    db.session.flush()
    print(f"\nAdded {added} new permissions")

    # Assign ALL permissions to SuperUser role
    role = Role.query.filter_by(name='SuperUser').first()
    if role:
        existing = set(p.id for p in role.permissions)
        all_perms = Permission.query.all()
        assigned = 0
        for p in all_perms:
            if p.id not in existing:
                role.permissions.append(p)
                assigned += 1
        db.session.commit()
        total = role.permissions.count()
        print(f"Assigned {assigned} new permissions to SuperUser")
        print(f"SuperUser role now has {total} total permissions")
    else:
        print("SuperUser role not found!")
