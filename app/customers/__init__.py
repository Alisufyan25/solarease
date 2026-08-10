from flask import Blueprint

customers_bp = Blueprint("customers", __name__)

from app.customers import routes  # noqa: E402,F401
