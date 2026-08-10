import os

from flask import Flask, render_template

from config import config_map
from app.extensions import db, migrate, login_manager, csrf, bcrypt


def create_app(config_name=None):
    config_name = config_name or os.environ.get("FLASK_CONFIG", "default")

    app = Flask(__name__)
    app.config.from_object(config_map[config_name])

    # --- extensions -------------------------------------------------------
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    bcrypt.init_app(app)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # Models must be imported before migrate can see them
    from app import models  # noqa: F401

    # --- blueprints (Member 1) -------------------------------------------
    from app.auth import auth_bp
    from app.customers import customers_bp
    from app.packages import packages_bp
    from app.sales import sales_bp
    from app.main import main_bp
    from app.api import api_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(api_bp, url_prefix="/api/v1")
    # API clients send bearer tokens, not session cookies, so CSRF
    # protection doesn't apply and would just reject valid requests.
    csrf.exempt(api_bp)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(customers_bp, url_prefix="/customer")
    app.register_blueprint(packages_bp, url_prefix="/packages")
    app.register_blueprint(sales_bp, url_prefix="/sales")

    # --- operations: survey -> quotation -> installation -----------------
    from app.surveys import surveys_bp
    from app.quotations import quotations_bp
    from app.installations import installations_bp

    app.register_blueprint(surveys_bp, url_prefix="/surveys")
    app.register_blueprint(quotations_bp, url_prefix="/quotations")
    app.register_blueprint(installations_bp, url_prefix="/installations")

    # --- resources: payments, inventory, warranty, admin -----------------
    from app.payments import payments_bp
    from app.inventory import inventory_bp
    from app.warranties import warranties_bp
    from app.admin import admin_bp

    app.register_blueprint(payments_bp, url_prefix="/payments")
    app.register_blueprint(inventory_bp, url_prefix="/inventory")
    app.register_blueprint(warranties_bp, url_prefix="/warranties")
    app.register_blueprint(admin_bp, url_prefix="/admin")

    register_error_handlers(app)
    register_template_helpers(app)

    return app


def register_error_handlers(app):
    @app.errorhandler(403)
    def forbidden(e):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(e):
        db.session.rollback()
        return render_template("errors/500.html"), 500


def register_template_helpers(app):
    @app.template_filter("pkr")
    def format_pkr(value):
        try:
            return f"PKR {float(value):,.0f}"
        except (TypeError, ValueError):
            return "PKR 0"

    @app.context_processor
    def inject_globals():
        from app.models.enums import UserRole
        from app.models import (SurveyStatus, QuotationStatus, ProjectStatus,
                                PaymentStatus, MaintenanceStatus, StockTxnType)
        ctx = {"UserRole": UserRole, "app_name": "SolarEase",
               "SurveyStatusEnum": SurveyStatus,
               "QuotationStatusEnum": QuotationStatus,
               "ProjectStatusEnum": ProjectStatus,
               "PaymentStatusEnum": PaymentStatus,
               "MaintenanceStatusEnum": MaintenanceStatus,
               "StockTxnTypeEnum": StockTxnType,
               "unread_count": 0}
        from flask_login import current_user
        if current_user.is_authenticated:
            from app.models import Notification
            ctx["unread_count"] = Notification.query.filter_by(
                user_id=current_user.id, is_read=False).count()
        return ctx
