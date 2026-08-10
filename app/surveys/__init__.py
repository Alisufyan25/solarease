from flask import Blueprint
surveys_bp = Blueprint("surveys", __name__)
from app.surveys import routes  # noqa: E402,F401
