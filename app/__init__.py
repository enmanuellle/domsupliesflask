from flask import Flask
from app.config import Config
from app.extensions import db, login_manager, csrf, migrate


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    migrate.init_app(app, db)

    # Import models so they are registered
    from app import models  # noqa: F401

    # Register blueprints
    from app.routes.auth import auth_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.brands import brands_bp
    from app.routes.categories import categories_bp
    from app.routes.colors import colors_bp
    from app.routes.model_items import model_items_bp
    from app.routes.unit_types import unit_types_bp
    from app.routes.suppliers import suppliers_bp
    from app.routes.clients import clients_bp
    from app.routes.warehouses import warehouses_bp
    from app.routes.taxes import taxes_bp
    from app.routes.shipping_rates import shipping_rates_bp
    from app.routes.items import items_bp
    from app.routes.buys import buys_bp
    from app.routes.transfers import transfers_bp
    from app.routes.guides import guides_bp
    from app.routes.note_delivery import note_delivery_bp
    from app.routes.note_return import note_return_bp
    from app.routes.loss_invoice import loss_invoice_bp
    from app.routes.users import users_bp
    from app.routes.roles import roles_bp
    from app.routes.customer_area import customer_area_bp
    from app.routes.reports import reports_bp
    from app.routes.finance import finance_bp
    from app.routes.inventory import inventory_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(brands_bp, url_prefix='/brands')
    app.register_blueprint(categories_bp, url_prefix='/categories')
    app.register_blueprint(colors_bp, url_prefix='/colors')
    app.register_blueprint(model_items_bp, url_prefix='/models')
    app.register_blueprint(unit_types_bp, url_prefix='/unittypes')
    app.register_blueprint(suppliers_bp, url_prefix='/suppliers')
    app.register_blueprint(clients_bp, url_prefix='/clients')
    app.register_blueprint(warehouses_bp, url_prefix='/warehouses')
    app.register_blueprint(taxes_bp, url_prefix='/taxs')
    app.register_blueprint(shipping_rates_bp, url_prefix='/shippingrates')
    app.register_blueprint(items_bp, url_prefix='/items')
    app.register_blueprint(buys_bp, url_prefix='/buys')
    app.register_blueprint(transfers_bp, url_prefix='/transfers')
    app.register_blueprint(guides_bp, url_prefix='/guides')
    app.register_blueprint(note_delivery_bp, url_prefix='/notedelivery')
    app.register_blueprint(note_return_bp, url_prefix='/notereturn')
    app.register_blueprint(loss_invoice_bp, url_prefix='/lossinvoice')
    app.register_blueprint(users_bp, url_prefix='/users')
    app.register_blueprint(roles_bp, url_prefix='/role')
    app.register_blueprint(customer_area_bp, url_prefix='/customerarea')
    app.register_blueprint(reports_bp, url_prefix='/reports')
    app.register_blueprint(finance_bp, url_prefix='/finance')
    app.register_blueprint(inventory_bp, url_prefix='/inventory')

    # Context processors - make permissions available in all templates
    @app.context_processor
    def inject_permissions():
        from flask_login import current_user
        def can(perm_name):
            if current_user.is_authenticated:
                return current_user.has_permission(perm_name)
            return False
        return dict(can=can)

    # Template filters
    @app.template_filter('currency')
    def currency_filter(value):
        from app.utils.helpers import format_currency
        return format_currency(value)

    @app.template_filter('number')
    def number_filter(value, decimals=2):
        from app.utils.helpers import format_number
        return format_number(value, decimals)

    # Error handlers
    @app.errorhandler(403)
    def forbidden(e):
        return 'Acceso denegado', 403

    @app.errorhandler(404)
    def not_found(e):
        return 'Página no encontrada', 404

    # Create tables when DB is available
    with app.app_context():
        try:
            db.create_all()
        except Exception as e:
            app.logger.warning(f'Could not create tables: {e}')

    return app
