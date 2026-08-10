from flask import Blueprint

packages_bp = Blueprint("packages", __name__)

from app.packages import routes  # noqa: E402,F401
