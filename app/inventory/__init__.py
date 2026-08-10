from flask import Blueprint
inventory_bp = Blueprint("inventory", __name__)
from app.inventory import routes  # noqa: E402,F401
