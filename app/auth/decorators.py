"""Role-based access control.

Usage:
    @role_required(UserRole.ADMIN, UserRole.SALES_REP)
    def some_view(): ...

    @admin_required
    def another_view(): ...

Members 2 and 3: import these instead of writing your own checks, so
permissions behave the same everywhere.
"""
from functools import wraps

from flask import abort, redirect, url_for, flash
from flask_login import current_user

from app.models.enums import UserRole


def role_required(*roles):
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                flash("Sign in to continue.", "info")
                return redirect(url_for("auth.login"))
            if not current_user.is_active:
                flash("This account is inactive. Contact an administrator.", "danger")
                return redirect(url_for("auth.logout"))
            if not current_user.has_role(*roles):
                abort(403)
            return view_func(*args, **kwargs)

        return wrapper

    return decorator


admin_required = role_required(UserRole.ADMIN)
customer_required = role_required(UserRole.CUSTOMER)
sales_required = role_required(UserRole.SALES_REP, UserRole.ADMIN)
engineer_required = role_required(UserRole.ENGINEER, UserRole.ADMIN)
technician_required = role_required(UserRole.TECHNICIAN, UserRole.ADMIN)
inventory_required = role_required(UserRole.INVENTORY_MANAGER, UserRole.ADMIN)
finance_required = role_required(UserRole.FINANCE_OFFICER, UserRole.ADMIN)

# Any staff member (i.e. everyone except customers)
staff_required = role_required(
    UserRole.SALES_REP,
    UserRole.ENGINEER,
    UserRole.TECHNICIAN,
    UserRole.INVENTORY_MANAGER,
    UserRole.FINANCE_OFFICER,
    UserRole.ADMIN,
)
