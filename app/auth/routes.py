from datetime import datetime, timezone

from flask import render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from wtforms import ValidationError

from app.auth import auth_bp
from app.auth.forms import (
    LoginForm,
    RegistrationForm,
    ProfileForm,
    ChangePasswordForm,
)
from app.extensions import db
from app.models import User, Role, Customer
from app.models.enums import UserRole, LeadStatus


def _safe_next(target):
    """Only allow relative redirects — blocks open-redirect attacks."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return None


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.lower().strip()
        user = User.query.filter_by(email=email).first()

        if user is None or not user.check_password(form.password.data):
            # Same message either way — don't reveal which emails exist
            flash("Email or password is incorrect.", "danger")
            return render_template("auth/login.html", form=form)

        if not user.is_active:
            flash("This account is inactive. Contact an administrator.", "warning")
            return render_template("auth/login.html", form=form)

        login_user(user, remember=form.remember_me.data)
        user.last_login_at = datetime.now(timezone.utc)
        db.session.commit()

        flash(f"Welcome back, {user.full_name}.", "success")
        return redirect(_safe_next(request.args.get("next")) or url_for("main.dashboard"))

    return render_template("auth/login.html", form=form)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Public registration creates customers only.

    Staff accounts are created by an admin — a public form that could
    mint an engineer account would be a real security hole.
    """
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    form = RegistrationForm()
    if form.validate_on_submit():
        try:
            form.validate_email(form.email)
        except ValueError as exc:
            flash(str(exc), "danger")
            return render_template("auth/register.html", form=form)

        customer_role = Role.query.filter_by(name=UserRole.CUSTOMER).first()
        if customer_role is None:
            flash("Roles are not seeded yet. Run `flask seed-db`.", "danger")
            return render_template("auth/register.html", form=form)

        user = User(
            role_id=customer_role.id,
            full_name=form.full_name.data.strip(),
            email=form.email.data.lower().strip(),
            phone=form.phone.data.strip(),
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.flush()  # get user.id without committing

        customer = Customer(
            user_id=user.id,
            cnic=form.cnic.data or None,
            company_name=form.company_name.data or None,
            lead_source="website",
            lead_status=LeadStatus.NEW,
        )
        db.session.add(customer)
        db.session.commit()

        login_user(user)
        flash("Account created. Add your property to get a system estimate.", "success")
        return redirect(url_for("customers.add_property"))

    return render_template("auth/register.html", form=form)


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("main.index"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    customer = current_user.customer
    form = ProfileForm(obj=current_user)

    if request.method == "GET" and customer:
        form.cnic.data = customer.cnic
        form.company_name.data = customer.company_name

    if form.validate_on_submit():
        current_user.full_name = form.full_name.data.strip()
        current_user.phone = form.phone.data.strip()
        if customer:
            customer.cnic = form.cnic.data or None
            customer.company_name = form.company_name.data or None
        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("auth.profile"))

    return render_template("auth/profile.html", form=form)


@auth_bp.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    form = ChangePasswordForm()
    if form.validate_on_submit():
        if not current_user.check_password(form.current_password.data):
            flash("Current password is incorrect.", "danger")
            return render_template("auth/change_password.html", form=form)
        current_user.set_password(form.new_password.data)
        db.session.commit()
        flash("Password updated.", "success")
        return redirect(url_for("auth.profile"))
    return render_template("auth/change_password.html", form=form)
