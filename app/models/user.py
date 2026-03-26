from app.extensions import db, login_manager
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import bcrypt

# --- Association tables ---
role_permissions = db.Table('role_has_permissions',
    db.Column('permission_id', db.BigInteger, db.ForeignKey('permissions.id', ondelete='CASCADE'), primary_key=True),
    db.Column('role_id', db.BigInteger, db.ForeignKey('roles.id', ondelete='CASCADE'), primary_key=True),
)

user_roles = db.Table('model_has_roles',
    db.Column('role_id', db.BigInteger, db.ForeignKey('roles.id', ondelete='CASCADE'), primary_key=True),
    db.Column('model_type', db.String(255), primary_key=True, default='App\\Models\\User'),
    db.Column('model_id', db.BigInteger, primary_key=True),
)


class Permission(db.Model):
    __tablename__ = 'permissions'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(255), unique=True, nullable=False)
    guard_name = db.Column(db.String(255), default='web')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Role(db.Model):
    __tablename__ = 'roles'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(255), unique=True, nullable=False)
    guard_name = db.Column(db.String(255), default='web')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    permissions = db.relationship('Permission', secondary=role_permissions, backref='roles', lazy='dynamic')


class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(255), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    warehouse_id = db.Column(db.BigInteger, db.ForeignKey('warehouses.id'), nullable=True)
    profile_photo_path = db.Column(db.String(2048), nullable=True)
    created_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    updated_by = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    deleted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    warehouse = db.relationship('Warehouse', foreign_keys=[warehouse_id], lazy='select')
    roles = db.relationship('Role', secondary=user_roles,
                            primaryjoin='User.id == model_has_roles.c.model_id',
                            lazy='select')

    def set_password(self, password):
        hashed = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
        self.password = hashed.decode('utf-8')

    def check_password(self, password):
        stored = self.password
        # Laravel bcrypt uses $2y$, Python bcrypt expects $2b$
        if stored.startswith('$2y$'):
            stored = '$2b$' + stored[4:]
        try:
            return bcrypt.checkpw(password.encode('utf-8'), stored.encode('utf-8'))
        except (ValueError, TypeError):
            return False

    def has_role(self, role_name):
        return any(r.name == role_name for r in self.roles)

    def has_permission(self, perm_name):
        # Extract module from permission (e.g., 'items.index' → 'items')
        module = perm_name.split('.')[0] if '.' in perm_name else perm_name
        for role in self.roles:
            for perm in role.permissions:
                # Match exact permission OR module-level permission
                if perm.name == perm_name or perm.name == module:
                    return True
        return False

    def can(self, perm_name):
        return self.has_permission(perm_name)

    def get_all_permissions(self):
        perms = set()
        for role in self.roles:
            for perm in role.permissions:
                perms.add(perm.name)
        return perms

    @property
    def is_active(self):
        return self.deleted_at is None

    @property
    def profile_photo_url(self):
        if self.profile_photo_path:
            return f'/static/uploads/profiles/{self.profile_photo_path}'
        return '/static/img/default_avatar.png'


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))
