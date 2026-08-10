from flask import render_template, redirect, url_for
from flask_login import current_user

from app.main import main_bp
from app.models import SolarPackage
from app.models.enums import UserRole


@main_bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    featured = (
        SolarPackage.query.filter_by(is_active=True)
        .order_by(SolarPackage.capacity_kw)
        .limit(3)
        .all()
    )
    return render_template("main/index.html", featured=featured)


@main_bp.route("/dashboard")
def dashboard():
    """Single entry point that forwards each role to its own home."""
    if not current_user.is_authenticated:
        return redirect(url_for("auth.login"))

    role = current_user.role.name
    if role == UserRole.CUSTOMER:
        return redirect(url_for("customers.dashboard"))
    if role == UserRole.SALES_REP:
        return redirect(url_for("sales.leads"))
    if role == UserRole.ADMIN:
        return redirect(url_for("packages.manage"))
    return render_template("main/staff_home.html")
