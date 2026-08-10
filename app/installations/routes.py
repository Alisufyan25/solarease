from datetime import datetime, timezone

from flask import render_template, redirect, url_for, flash, request
from flask_login import current_user, login_required

from app.installations import installations_bp
from app.auth.decorators import (staff_required, customer_required,
                                 technician_required, inventory_required)
from app.extensions import db
from app.models import (
    InstallationProject, ProjectStaff, InstallationChecklist, ProgressUpdate,
    ProjectStatus, Staff, User, Role,
)
from app.models.enums import UserRole
from app.services import operations as ops


@installations_bp.route("/")
@staff_required
def listing():
    q = InstallationProject.query
    status = request.args.get("status")
    if status:
        try:
            q = q.filter_by(status=ProjectStatus(status))
        except ValueError:
            pass

    # Technicians only see jobs they're crewed on
    if current_user.has_role(UserRole.TECHNICIAN) and not current_user.is_admin:
        staff = current_user.staff
        q = q.join(ProjectStaff).filter(
            ProjectStaff.staff_id == (staff.id if staff else -1))

    page = request.args.get("page", 1, type=int)
    pg = q.order_by(InstallationProject.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False)
    return render_template("installations/listing.html", pagination=pg,
                           projects=pg.items, statuses=list(ProjectStatus),
                           current_status=status)


@installations_bp.route("/<int:project_id>")
@login_required
def detail(project_id):
    p = InstallationProject.query.get_or_404(project_id)
    if current_user.is_authenticated and current_user.is_customer:
        if p.customer_id != current_user.customer.id:
            from flask import abort
            abort(404)
        return render_template("installations/track.html", p=p)

    technicians = Staff.query.join(User).join(Role).filter(
        Role.name.in_([UserRole.TECHNICIAN, UserRole.ENGINEER])).all()
    return render_template("installations/detail.html", p=p,
                           statuses=list(ProjectStatus), technicians=technicians)


@installations_bp.route("/mine")
@customer_required
def my_projects():
    rows = (InstallationProject.query
            .filter_by(customer_id=current_user.customer.id)
            .order_by(InstallationProject.created_at.desc()).all())
    return render_template("installations/my_projects.html", projects=rows)


@installations_bp.route("/<int:project_id>/status", methods=["POST"])
@staff_required
def set_status(project_id):
    p = InstallationProject.query.get_or_404(project_id)
    try:
        new = ProjectStatus(request.form.get("status"))
    except ValueError:
        flash("That status doesn't exist.", "danger")
        return redirect(url_for("installations.detail", project_id=p.id))

    ops.advance_project(p, new, current_user.id, request.form.get("note"))
    db.session.commit()
    flash(f"Project moved to {new.label}.", "success")
    return redirect(url_for("installations.detail", project_id=p.id))


@installations_bp.route("/<int:project_id>/crew", methods=["POST"])
@staff_required
def assign_crew(project_id):
    p = InstallationProject.query.get_or_404(project_id)
    staff_id = request.form.get("staff_id", type=int)
    if not staff_id:
        flash("Pick someone to assign.", "danger")
        return redirect(url_for("installations.detail", project_id=p.id))

    if ProjectStaff.query.filter_by(project_id=p.id, staff_id=staff_id).first():
        flash("They're already on this crew.", "info")
    else:
        db.session.add(ProjectStaff(
            project_id=p.id, staff_id=staff_id,
            role_on_project=request.form.get("role") or "Technician"))
        if p.status == ProjectStatus.EQUIPMENT_RESERVED:
            ops.advance_project(p, ProjectStatus.TEAM_ASSIGNED, current_user.id)
        db.session.commit()
        flash("Crew member assigned.", "success")
    return redirect(url_for("installations.detail", project_id=p.id))


@installations_bp.route("/<int:project_id>/allocate", methods=["POST"])
@inventory_required
def allocate(project_id):
    p = InstallationProject.query.get_or_404(project_id)
    try:
        ops.allocate_project_equipment(p, current_user.id)
        ops.advance_project(p, ProjectStatus.EQUIPMENT_RESERVED, current_user.id,
                            "Equipment reserved from stock.")
        db.session.commit()
        flash("Equipment reserved and stock reduced.", "success")
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    return redirect(url_for("installations.detail", project_id=p.id))


@installations_bp.route("/<int:project_id>/checklist/<int:item_id>", methods=["POST"])
@technician_required
def toggle_checklist(project_id, item_id):
    item = InstallationChecklist.query.filter_by(
        id=item_id, project_id=project_id).first_or_404()
    item.is_checked = not item.is_checked
    if item.is_checked:
        item.checked_at = datetime.now(timezone.utc)
        item.checked_by = current_user.staff.id if current_user.staff else None
    else:
        item.checked_at = None
        item.checked_by = None
    db.session.commit()
    return redirect(url_for("installations.detail", project_id=project_id))


@installations_bp.route("/<int:project_id>/update", methods=["POST"])
@staff_required
def add_update(project_id):
    p = InstallationProject.query.get_or_404(project_id)
    title = (request.form.get("title") or "").strip()
    if not title:
        flash("Give the update a title.", "danger")
        return redirect(url_for("installations.detail", project_id=p.id))

    db.session.add(ProgressUpdate(
        project_id=p.id, stage=p.status, title=title,
        description=request.form.get("description"),
        progress_percent=p.progress_percent, updated_by=current_user.id))
    db.session.commit()
    flash("Update posted. The customer can see it now.", "success")
    return redirect(url_for("installations.detail", project_id=p.id))
