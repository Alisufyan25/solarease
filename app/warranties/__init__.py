from flask import Blueprint
warranties_bp = Blueprint("warranties", __name__)
from app.warranties import routes  # noqa: E402,F401
