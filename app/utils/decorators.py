from functools import wraps
from flask import abort, flash, redirect, url_for
from flask_login import current_user


def permission_required(perm_name):
    """Decorator to check if user has a specific permission (replaces Laravel's @can)."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for('auth.login'))
            if not current_user.has_permission(perm_name):
                abort(403)
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def set_audit_fields(model_instance, is_create=False):
    """Set created_by/updated_by fields automatically (replaces Laravel boot hooks)."""
    from flask_login import current_user
    if current_user and current_user.is_authenticated:
        if is_create and hasattr(model_instance, 'created_by'):
            model_instance.created_by = current_user.id
        if hasattr(model_instance, 'updated_by'):
            model_instance.updated_by = current_user.id
