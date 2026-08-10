from datetime import datetime, timezone

from flask import render_template, redirect, url_for, flash, request, abort
from flask_login import current_user

from app.warranties import warranties_bp
from app.auth.decorators import customer_required, staff_required
from app.extensions import db
from app.models import (Warranty, WarrantyClaim, MaintenanceRequest,
                        MaintenanceStatus, Staff, User, Role, Notification)
from app.models.enums import UserRole
from app.services.operations import next_number

ISSUE_TYPES = [
    "Solar panel cleaning", "Low power production", "Inverter error",
    "Battery problem", "Wiring problem", "Monitoring system issue",
    "Breaker problem", "General inspection",
]


@warranties_bp.route("/mine")
@customer_required
def my_warranties():
    rows = (Warranty.query.filter_by(customer_id=current_user.customer.id)
            .order_by(Warranty.expiry_date).all())
    return render_template("warranties/my_warranties.html", warranties=rows)


@warranties_bp.route("/<int:warranty_id>/claim", methods=["POST"])
@customer_required
def claim(warranty_id):
    w = Warranty.query.filter_by(
        id=warranty_id, customer_id=current_user.customer.id).first_or_404()

    if w.is_expired:
        flash("That warranty has expired.", "warning")
        return redirect(url_for("warranties.my_warranties"))

    desc = (request.form.get("issue_description") or "").strip()
    if not desc:
        flash("Describe the problem so an engineer can prepare.", "danger")
        return redirect(url_for("warranties.my_warranties"))

    c = WarrantyClaim(
        claim_number=next_number(WarrantyClaim, WarrantyClaim.claim_number, "CLM"),
        warranty_id=w.id, customer_id=w.customer_id, issue_description=desc)
    db.session.add(c)
    db.session.commit()
    flash(f"Claim {c.claim_number} submitted.", "success")
    return redirect(url_for("warranties.my_warranties"))


@warranties_bp.route("/claims")
@staff_required
def claims():
    rows = WarrantyClaim.query.order_by(WarrantyClaim.created_at.desc()).all()
    return render_template("warranties/claims.html", claims=rows)


# ------------------------------------------------------- maintenance
@warranties_bp.route("/maintenance/new", methods=["GET", "POST"])
@customer_required
def new_request():
    customer = current_user.customer
    if request.method == "POST":
        issue = request.form.get("issue_type")
        if issue not in ISSUE_TYPES:
            flash("Pick what's wrong from the list.", "danger")
            return redirect(url_for("warranties.new_request"))

        m = MaintenanceRequest(
            request_number=next_number(MaintenanceRequest,
                                       MaintenanceRequest.request_number, "MNT"),
            customer_id=customer.id,
            project_id=request.form.get("project_id", type=int) or None,
            issue_type=issue,
            description=request.form.get("description"),
            priority=request.form.get("priority") or "normal",
        )
        db.session.add(m)
        db.session.commit()
        flash(f"Request {m.request_number} logged. Support will review it.", "success")
        return redirect(url_for("warranties.my_requests"))

    from app.models import InstallationProject
    projects = InstallationProject.query.filter_by(customer_id=customer.id).all()
    return render_template("warranties/maintenance_form.html",
                           issue_types=ISSUE_TYPES, projects=projects)


@warranties_bp.route("/maintenance/mine")
@customer_required
def my_requests():
    rows = (MaintenanceRequest.query.filter_by(customer_id=current_user.customer.id)
            .order_by(MaintenanceRequest.created_at.desc()).all())
    return render_template("warranties/my_requests.html", requests=rows)


@warranties_bp.route("/maintenance")
@staff_required
def maintenance_queue():
    q = MaintenanceRequest.query
    status = request.args.get("status")
    if status:
        try:
            q = q.filter_by(status=MaintenanceStatus(status))
        except ValueError:
            pass
    rows = q.order_by(MaintenanceRequest.created_at.desc()).all()
    techs = Staff.query.join(User).join(Role).filter(
        Role.name == UserRole.TECHNICIAN).all()
    return render_template("warranties/maintenance_queue.html", requests=rows,
                           statuses=list(MaintenanceStatus), technicians=techs,
                           current_status=status)


@warranties_bp.route("/maintenance/<int:req_id>/update", methods=["POST"])
@staff_required
def update_request(req_id):
    m = MaintenanceRequest.query.get_or_404(req_id)
    try:
        m.status = MaintenanceStatus(request.form.get("status"))
    except ValueError:
        flash("That status doesn't exist.", "danger")
        return redirect(url_for("warranties.maintenance_queue"))

    tech = request.form.get("technician_id", type=int)
    if tech:
        m.assigned_technician_id = tech
    if request.form.get("work_performed"):
        m.work_performed = request.form.get("work_performed")
    if m.status == MaintenanceStatus.RESOLVED:
        m.resolved_at = datetime.now(timezone.utc)

    Notification.send(m.customer.user_id, f"{m.request_number}: {m.status.label}",
                      f"Your service request is now {m.status.label.lower()}.",
                      kind="maintenance_update")
    db.session.commit()
    flash("Request updated.", "success")
    return redirect(url_for("warranties.maintenance_queue"))
