from datetime import date, timedelta

from flask import render_template, request
from sqlalchemy import func

from app.admin import admin_bp
from app.auth.decorators import admin_required, staff_required
from app.extensions import db
from app.models import (
    User, Customer, SurveyRequest, Quotation, InstallationProject, Payment,
    Product, MaintenanceRequest, Warranty, Notification,
    SurveyStatus, QuotationStatus, ProjectStatus, PaymentStatus, LeadStatus,
)


@admin_bp.route("/")
@admin_required
def dashboard():
    def count(model, **kw):
        return model.query.filter_by(**kw).count() if kw else model.query.count()

    payments = Payment.query.all()
    revenue = sum(float(p.amount_paid) for p in payments)
    outstanding = sum(float(p.balance_due) for p in payments)

    quotes = Quotation.query.all()
    approved = [q for q in quotes if q.status == QuotationStatus.APPROVED]
    conversion = round(len(approved) / len(quotes) * 100, 1) if quotes else 0.0
    pipeline_value = sum(float(q.final_amount) for q in quotes
                         if q.status in (QuotationStatus.SENT,
                                         QuotationStatus.UNDER_REVIEW))

    low_stock = [p for p in Product.query.all() if p.is_low]

    projects = InstallationProject.query.all()
    active = [p for p in projects
              if p.status not in (ProjectStatus.COMPLETED, ProjectStatus.CANCELLED)]

    by_project_status = {}
    for p in projects:
        by_project_status[p.status] = by_project_status.get(p.status, 0) + 1

    expiring = (Warranty.query
                .filter(Warranty.expiry_date <= date.today() + timedelta(days=90),
                        Warranty.expiry_date >= date.today())
                .order_by(Warranty.expiry_date).limit(10).all())

    return render_template(
        "admin/dashboard.html",
        customers=count(Customer),
        new_leads=count(Customer, lead_status=LeadStatus.NEW),
        surveys_pending=SurveyRequest.query.filter(
            SurveyRequest.status.in_([SurveyStatus.REQUESTED,
                                      SurveyStatus.ENGINEER_ASSIGNED])).count(),
        quotes_pending=count(Quotation, status=QuotationStatus.SENT),
        quotes_total=len(quotes),
        conversion=conversion,
        pipeline_value=pipeline_value,
        revenue=revenue,
        outstanding=outstanding,
        active_projects=len(active),
        completed_projects=count(InstallationProject, status=ProjectStatus.COMPLETED),
        by_project_status=by_project_status,
        low_stock=low_stock,
        maintenance_open=MaintenanceRequest.query.filter(
            MaintenanceRequest.status.notin_([])).count(),
        expiring=expiring,
    )


@admin_bp.route("/reports")
@admin_required
def reports():
    # Sales by city — joins customer -> address
    from app.models import Address
    by_city = (db.session.query(Address.city, func.count(Customer.id))
               .join(Customer, Customer.id == Address.customer_id)
               .group_by(Address.city).order_by(func.count(Customer.id).desc())
               .limit(10).all())

    quotes = Quotation.query.all()
    by_status = {}
    for q in quotes:
        by_status[q.status] = by_status.get(q.status, 0) + 1

    packages = (db.session.query(Quotation.package_id, func.count(Quotation.id))
                .filter(Quotation.package_id.isnot(None))
                .group_by(Quotation.package_id)
                .order_by(func.count(Quotation.id).desc()).limit(5).all())
    from app.models import SolarPackage
    popular = [(db.session.get(SolarPackage, pid), n) for pid, n in packages]

    avg_value = (sum(float(q.final_amount) for q in quotes) / len(quotes)) if quotes else 0

    projects = InstallationProject.query.filter(
        InstallationProject.actual_completion_date.isnot(None)).all()
    durations = [(p.actual_completion_date - p.start_date).days
                 for p in projects if p.start_date]
    avg_days = round(sum(durations) / len(durations), 1) if durations else 0

    return render_template("admin/reports.html", by_city=by_city,
                           by_status=by_status, popular=popular,
                           avg_value=avg_value, avg_days=avg_days,
                           completed=len(projects))


@admin_bp.route("/notifications")
@staff_required
def notifications():
    from flask_login import current_user
    rows = (Notification.query.filter_by(user_id=current_user.id)
            .order_by(Notification.created_at.desc()).limit(50).all())
    for n in rows:
        n.is_read = True
    db.session.commit()
    return render_template("admin/notifications.html", notifications=rows)
