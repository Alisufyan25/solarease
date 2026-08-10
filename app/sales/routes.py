from flask import render_template, redirect, url_for, flash, request
from flask_login import current_user
from sqlalchemy import or_, func

from app.sales import sales_bp
from app.sales.forms import LeadFilterForm, LeadNoteForm, AssignRepForm
from app.auth.decorators import sales_required
from app.extensions import db
from app.models import Customer, User, Role, EnergyRequirement, SolarPackage
from app.models.enums import LeadStatus, UserRole


# =====================================================================
# Lead list
# =====================================================================

@sales_bp.route("/leads")
@sales_required
def leads():
    query = Customer.query.join(User, Customer.user_id == User.id)

    # A sales rep sees their own leads; an admin sees everything
    mine_only = request.args.get("mine") == "1"
    if mine_only or (current_user.has_role(UserRole.SALES_REP) and not current_user.is_admin):
        query = query.filter(Customer.assigned_sales_rep_id == current_user.id)

    status = request.args.get("status")
    if status:
        try:
            query = query.filter(Customer.lead_status == LeadStatus(status))
        except ValueError:
            pass

    search = request.args.get("q", "").strip()
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            or_(
                User.full_name.ilike(pattern),
                User.email.ilike(pattern),
                User.phone.ilike(pattern),
                Customer.company_name.ilike(pattern),
            )
        )

    page = request.args.get("page", 1, type=int)
    pagination = query.order_by(Customer.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False
    )

    # Counts for the status tabs
    counts = dict(
        db.session.query(Customer.lead_status, func.count(Customer.id))
        .group_by(Customer.lead_status)
        .all()
    )

    return render_template(
        "sales/leads.html",
        pagination=pagination,
        leads=pagination.items,
        statuses=list(LeadStatus),
        counts=counts,
        current_status=status,
        search=search,
        mine_only=mine_only,
    )


@sales_bp.route("/leads/<int:customer_id>")
@sales_required
def lead_detail(customer_id):
    customer = Customer.query.get_or_404(customer_id)
    requirements = customer.energy_requirements
    latest = requirements[0] if requirements else None

    # Suggest packages matching the customer's calculated size
    suggested = []
    if latest and latest.recommended_capacity_kw:
        from app.services import solar_calculator as calc

        packages = SolarPackage.query.filter_by(is_active=True).all()
        suggested = calc.recommend_packages(
            packages,
            recommended_kw=latest.recommended_capacity_kw,
            system_type=(
                latest.preferred_system_type.value
                if latest.preferred_system_type
                else None
            ),
            budget_max=latest.budget_max,
        )[:3]

    sales_reps = (
        User.query.join(Role)
        .filter(Role.name == UserRole.SALES_REP, User.is_active.is_(True))
        .all()
    )

    return render_template(
        "sales/lead_detail.html",
        customer=customer,
        latest=latest,
        requirements=requirements,
        suggested=suggested,
        note_form=LeadNoteForm(),
        assign_form=AssignRepForm(),
        statuses=list(LeadStatus),
        sales_reps=sales_reps,
    )


# =====================================================================
# Lead actions
# =====================================================================

@sales_bp.route("/leads/<int:customer_id>/status", methods=["POST"])
@sales_required
def update_status(customer_id):
    customer = Customer.query.get_or_404(customer_id)
    new_status = request.form.get("lead_status")
    try:
        customer.lead_status = LeadStatus(new_status)
    except ValueError:
        flash("That status does not exist.", "danger")
        return redirect(url_for("sales.lead_detail", customer_id=customer_id))

    db.session.commit()
    flash(f"Lead marked as {customer.lead_status.label}.", "success")
    return redirect(url_for("sales.lead_detail", customer_id=customer_id))


@sales_bp.route("/leads/<int:customer_id>/note", methods=["POST"])
@sales_required
def add_note(customer_id):
    customer = Customer.query.get_or_404(customer_id)
    form = LeadNoteForm()
    if form.validate_on_submit():
        from app.models import utcnow

        stamp = utcnow().strftime("%d %b %Y %H:%M")
        entry = f"[{stamp}] {current_user.full_name}: {form.note.data.strip()}"
        customer.notes = f"{customer.notes}\n{entry}" if customer.notes else entry
        db.session.commit()
        flash("Note added.", "success")
    return redirect(url_for("sales.lead_detail", customer_id=customer_id))


@sales_bp.route("/leads/<int:customer_id>/assign", methods=["POST"])
@sales_required
def assign_rep(customer_id):
    customer = Customer.query.get_or_404(customer_id)
    rep_id = request.form.get("sales_rep_id", type=int)

    if rep_id:
        rep = User.query.get(rep_id)
        if not rep or not rep.has_role(UserRole.SALES_REP):
            flash("Select a valid sales representative.", "danger")
            return redirect(url_for("sales.lead_detail", customer_id=customer_id))
        customer.assigned_sales_rep_id = rep_id
        flash(f"Lead assigned to {rep.full_name}.", "success")
    else:
        customer.assigned_sales_rep_id = None
        flash("Lead unassigned.", "info")

    db.session.commit()
    return redirect(url_for("sales.lead_detail", customer_id=customer_id))


# =====================================================================
# Handoff to Member 2's quotation module
# =====================================================================

@sales_bp.route("/leads/<int:customer_id>/quote")
@sales_required
def start_quotation(customer_id):
    """INTEGRATION POINT (Member 2).

    This is where the sales module hands off. Once your quotations
    blueprint exists, replace the placeholder below with:

        return redirect(url_for(
            "quotations.create",
            customer_id=customer.id,
            requirement_id=latest.id,
            package_id=request.args.get("package_id", type=int),
        ))

    Everything you need is already on the customer record:
      customer.latest_requirement.recommended_capacity_kw
      customer.latest_requirement.estimated_panel_count
      customer.latest_requirement.preferred_system_type
      customer.default_address
    """
    customer = Customer.query.get_or_404(customer_id)
    latest = customer.latest_requirement

    if not latest or not latest.is_calculated:
        flash(
            "This lead has no calculated system size yet. "
            "Ask the customer to complete the requirement form.",
            "warning",
        )
        return redirect(url_for("sales.lead_detail", customer_id=customer_id))

    customer.lead_status = LeadStatus.QUOTED
    db.session.commit()

    flash(
        "Lead marked as quoted. The quotation module is not wired up yet.",
        "info",
    )
    return redirect(url_for("sales.lead_detail", customer_id=customer_id))


# =====================================================================
# Sales performance
# =====================================================================

@sales_bp.route("/performance")
@sales_required
def performance():
    base = Customer.query
    if not current_user.is_admin:
        base = base.filter(Customer.assigned_sales_rep_id == current_user.id)

    total = base.count()
    by_status = {
        status: base.filter(Customer.lead_status == status).count()
        for status in LeadStatus
    }
    won_count = by_status.get(LeadStatus.WON, 0)
    conversion = round((won_count / total) * 100, 1) if total else 0.0

    return render_template(
        "sales/performance.html",
        total=total,
        by_status=by_status,
        won_count=won_count,
        conversion=conversion,
    )
