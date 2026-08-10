from flask import Blueprint
installations_bp = Blueprint("installations", __name__)
from app.installations import routes  # noqa: E402,F401
