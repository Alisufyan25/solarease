from datetime import datetime, timezone

from flask import render_template, redirect, url_for, flash, request
from flask_login import current_user

from app.surveys import surveys_bp
from app.surveys.forms import SurveyRequestForm, AssignEngineerForm, SurveyReportForm
from app.auth.decorators import customer_required, engineer_required, staff_required
from app.extensions import db
from app.models import (
    SurveyRequest, SurveyReport, SurveyStatus, Staff, User, Role,
    Notification, SystemType,
)
from app.models.enums import UserRole


# ----------------------------------------------------------- customer
@surveys_bp.route("/request", methods=["GET", "POST"])
@customer_required
def request_survey():
    customer = current_user.customer
    if not customer.properties:
        flash("Add a property before booking a survey.", "info")
        return redirect(url_for("customers.add_property"))

    form = SurveyRequestForm()
    form.property_id.choices = [
        (p.id, f"{p.display_name} — {p.address.city}") for p in customer.properties
    ]

    if form.validate_on_submit():
        latest = customer.latest_requirement
        sr = SurveyRequest(
            customer_id=customer.id,
            property_id=form.property_id.data,
            energy_requirement_id=latest.id if latest else None,
            preferred_date=form.preferred_date.data,
            preferred_time_slot=form.preferred_time_slot.data,
            contact_person=form.contact_person.data or current_user.full_name,
            contact_phone=form.contact_phone.data or current_user.phone,
            special_instructions=form.special_instructions.data,
        )
        db.session.add(sr)
        db.session.commit()
        flash("Survey requested. We'll confirm a date shortly.", "success")
        return redirect(url_for("surveys.my_surveys"))

    return render_template("surveys/request.html", form=form)


@surveys_bp.route("/mine")
@customer_required
def my_surveys():
    rows = (SurveyRequest.query
            .filter_by(customer_id=current_user.customer.id)
            .order_by(SurveyRequest.created_at.desc()).all())
    return render_template("surveys/my_surveys.html", surveys=rows)


# -------------------------------------------------------------- staff
@surveys_bp.route("/")
@staff_required
def queue():
    q = SurveyRequest.query

    status = request.args.get("status")
    if status:
        try:
            q = q.filter_by(status=SurveyStatus(status))
        except ValueError:
            pass

    # An engineer sees their own visits; admins see everything
    if current_user.has_role(UserRole.ENGINEER) and not current_user.is_admin:
        staff = current_user.staff
        q = q.filter_by(assigned_engineer_id=staff.id if staff else -1)

    page = request.args.get("page", 1, type=int)
    pg = q.order_by(SurveyRequest.preferred_date).paginate(
        page=page, per_page=20, error_out=False)

    return render_template("surveys/queue.html", pagination=pg, surveys=pg.items,
                           statuses=list(SurveyStatus), current_status=status)


@surveys_bp.route("/<int:survey_id>")
@staff_required
def detail(survey_id):
    sr = SurveyRequest.query.get_or_404(survey_id)
    form = AssignEngineerForm()
    form.engineer_id.choices = [
        (s.id, s.full_name) for s in
        Staff.query.join(User).join(Role).filter(Role.name == UserRole.ENGINEER).all()
    ]
    return render_template("surveys/detail.html", sr=sr, form=form)


@surveys_bp.route("/<int:survey_id>/assign", methods=["POST"])
@staff_required
def assign(survey_id):
    sr = SurveyRequest.query.get_or_404(survey_id)
    form = AssignEngineerForm()
    form.engineer_id.choices = [
        (s.id, s.full_name) for s in
        Staff.query.join(User).join(Role).filter(Role.name == UserRole.ENGINEER).all()
    ]

    if form.validate_on_submit():
        sr.assigned_engineer_id = form.engineer_id.data
        sr.scheduled_date = form.scheduled_date.data
        sr.scheduled_time = form.scheduled_time.data
        sr.status = SurveyStatus.ENGINEER_ASSIGNED
        sr.assigned_at = datetime.now(timezone.utc)
        Notification.send(
            sr.customer.user_id, "Survey scheduled",
            f"An engineer will visit on {sr.scheduled_date:%d %b %Y}.",
            kind="survey_scheduled")
        db.session.commit()
        flash("Engineer assigned and customer notified.", "success")
    else:
        flash("Pick an engineer and a visit date.", "danger")

    return redirect(url_for("surveys.detail", survey_id=survey_id))


@surveys_bp.route("/<int:survey_id>/report", methods=["GET", "POST"])
@engineer_required
def submit_report(survey_id):
    sr = SurveyRequest.query.get_or_404(survey_id)

    if sr.report:
        flash("A report has already been filed for this survey.", "info")
        return redirect(url_for("surveys.detail", survey_id=survey_id))

    form = SurveyReportForm()

    if request.method == "GET":
        # Pre-fill from the customer's own calculation so the engineer
        # adjusts a number rather than inventing one
        req = sr.energy_requirement
        if req and req.recommended_capacity_kw:
            form.recommended_capacity_kw.data = req.recommended_capacity_kw
            if req.preferred_system_type:
                form.recommended_system_type.data = req.preferred_system_type.value
        if sr.property.roof_area_sqft:
            form.usable_area_sqft.data = sr.property.roof_area_sqft
        if sr.property.roof_material:
            form.roof_material.data = sr.property.roof_material

    if form.validate_on_submit():
        staff = current_user.staff
        report = SurveyReport(
            survey_request_id=sr.id,
            engineer_id=staff.id if staff else sr.assigned_engineer_id,
            roof_length_ft=form.roof_length_ft.data,
            roof_width_ft=form.roof_width_ft.data,
            usable_area_sqft=form.usable_area_sqft.data,
            roof_material=form.roof_material.data,
            roof_direction=form.roof_direction.data,
            shading_conditions=form.shading_conditions.data,
            distance_roof_to_inverter_ft=form.distance_roof_to_inverter_ft.data,
            meter_type=form.meter_type.data,
            earthing_available=form.earthing_available.data,
            recommended_capacity_kw=form.recommended_capacity_kw.data,
            recommended_system_type=SystemType(form.recommended_system_type.data),
            required_structure_type=form.required_structure_type.data,
            safety_requirements=form.safety_requirements.data,
            installation_challenges=form.installation_challenges.data,
            engineer_notes=form.engineer_notes.data,
            is_feasible=form.is_feasible.data,
            submitted_at=datetime.now(timezone.utc),
        )
        db.session.add(report)
        sr.status = SurveyStatus.REPORT_SUBMITTED
        Notification.send(
            sr.customer.user_id, "Survey complete",
            "Your site survey is done. A quotation follows shortly.",
            kind="survey_completed")
        db.session.commit()
        flash("Report submitted. Sales can now raise a quotation.", "success")
        return redirect(url_for("surveys.detail", survey_id=survey_id))

    return render_template("surveys/report_form.html", form=form, sr=sr)


@surveys_bp.route("/<int:survey_id>/status", methods=["POST"])
@staff_required
def set_status(survey_id):
    sr = SurveyRequest.query.get_or_404(survey_id)
    try:
        sr.status = SurveyStatus(request.form.get("status"))
        db.session.commit()
        flash(f"Survey marked {sr.status.label}.", "success")
    except ValueError:
        flash("That status doesn't exist.", "danger")
    return redirect(url_for("surveys.detail", survey_id=survey_id))
