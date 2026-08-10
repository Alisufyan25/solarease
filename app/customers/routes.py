from flask import render_template, redirect, url_for, flash, request, jsonify
from flask_login import current_user

from app.customers import customers_bp
from app.customers.forms import AddressPropertyForm, EnergyRequirementForm
from app.auth.decorators import customer_required
from app.extensions import db
from app.models import (
    Address,
    Property,
    EnergyRequirement,
    Appliance,
    CustomerAppliance,
    SolarPackage,
)
from app.models.enums import PropertyType, SystemType, ConnectionType, LeadStatus
from app.services import solar_calculator as calc


# =====================================================================
# Dashboard
# =====================================================================

@customers_bp.route("/dashboard")
@customer_required
def dashboard():
    customer = current_user.customer
    requirements = customer.energy_requirements
    latest = requirements[0] if requirements else None
    return render_template(
        "customers/dashboard.html",
        customer=customer,
        latest=latest,
        properties=customer.properties,
        requirement_count=len(requirements),
    )


# =====================================================================
# Properties
# =====================================================================

@customers_bp.route("/properties")
@customer_required
def properties():
    return render_template(
        "customers/properties.html", properties=current_user.customer.properties
    )


@customers_bp.route("/properties/add", methods=["GET", "POST"])
@customer_required
def add_property():
    form = AddressPropertyForm()
    if form.validate_on_submit():
        customer = current_user.customer

        address = Address(
            customer_id=customer.id,
            label=form.property_name.data or "Installation site",
            street=form.street.data.strip(),
            area=form.area.data or None,
            city=form.city.data.strip(),
            province=form.province.data,
            postal_code=form.postal_code.data or None,
            is_default=not customer.addresses,
        )
        db.session.add(address)
        db.session.flush()

        prop = Property(
            customer_id=customer.id,
            address_id=address.id,
            property_name=form.property_name.data or None,
            property_type=PropertyType(form.property_type.data),
            number_of_floors=form.number_of_floors.data,
            roof_area_sqft=form.roof_area_sqft.data,
            roof_material=form.roof_material.data or None,
        )
        db.session.add(prop)
        db.session.commit()

        flash("Property saved. Now tell us about your electricity use.", "success")
        return redirect(url_for("customers.energy_requirement"))

    return render_template("customers/property_form.html", form=form, mode="add")


@customers_bp.route("/properties/<int:property_id>/edit", methods=["GET", "POST"])
@customer_required
def edit_property(property_id):
    prop = Property.query.filter_by(
        id=property_id, customer_id=current_user.customer.id
    ).first_or_404()

    form = AddressPropertyForm(obj=prop)
    if request.method == "GET":
        form.property_type.data = prop.property_type.value
        addr = prop.address
        form.street.data = addr.street
        form.area.data = addr.area
        form.city.data = addr.city
        form.province.data = addr.province
        form.postal_code.data = addr.postal_code

    if form.validate_on_submit():
        addr = prop.address
        addr.street = form.street.data.strip()
        addr.area = form.area.data or None
        addr.city = form.city.data.strip()
        addr.province = form.province.data
        addr.postal_code = form.postal_code.data or None

        prop.property_name = form.property_name.data or None
        prop.property_type = PropertyType(form.property_type.data)
        prop.number_of_floors = form.number_of_floors.data
        prop.roof_area_sqft = form.roof_area_sqft.data
        prop.roof_material = form.roof_material.data or None

        db.session.commit()
        flash("Property updated.", "success")
        return redirect(url_for("customers.properties"))

    return render_template(
        "customers/property_form.html", form=form, mode="edit", property=prop
    )


# =====================================================================
# Energy requirement + calculation
# =====================================================================

@customers_bp.route("/requirement", methods=["GET", "POST"])
@customer_required
def energy_requirement():
    customer = current_user.customer

    if not customer.properties:
        flash("Add a property first.", "info")
        return redirect(url_for("customers.add_property"))

    form = EnergyRequirementForm()
    form.property_id.choices = [
        (p.id, f"{p.display_name} — {p.address.city}") for p in customer.properties
    ]

    appliances = Appliance.query.filter_by(is_active=True).order_by(Appliance.name).all()

    if form.validate_on_submit():
        req = EnergyRequirement(
            customer_id=customer.id,
            property_id=form.property_id.data,
            monthly_units_kwh=form.monthly_units_kwh.data,
            avg_monthly_bill=form.avg_monthly_bill.data,
            available_roof_area=form.available_roof_area.data,
            required_backup_hours=form.required_backup_hours.data or 0,
            budget_min=form.budget_min.data,
            budget_max=form.budget_max.data,
            preferred_system_type=(
                SystemType(form.preferred_system_type.data)
                if form.preferred_system_type.data
                else None
            ),
            connection_type=(
                ConnectionType(form.connection_type.data)
                if form.connection_type.data
                else None
            ),
            preferred_install_date=form.preferred_install_date.data,
        )
        db.session.add(req)
        db.session.flush()

        # Appliance quantities arrive as appliance_<id> fields
        appliance_rows = []
        for appliance in appliances:
            raw = request.form.get(f"appliance_{appliance.id}", "").strip()
            if not raw:
                continue
            try:
                qty = int(raw)
            except ValueError:
                continue
            if qty <= 0:
                continue

            db.session.add(
                CustomerAppliance(
                    energy_requirement_id=req.id,
                    appliance_id=appliance.id,
                    quantity=qty,
                )
            )
            appliance_rows.append(
                {"watts": appliance.default_watts, "quantity": qty}
            )

        result = calc.calculate_requirement(
            monthly_units_kwh=req.monthly_units_kwh,
            backup_hours=req.required_backup_hours,
            appliance_rows=appliance_rows,
            available_roof_area=req.available_roof_area,
            avg_monthly_bill=req.avg_monthly_bill,
            system_type=(
                req.preferred_system_type.value if req.preferred_system_type else None
            ),
        )
        calc.apply_to_requirement(req, result)

        if customer.lead_status == LeadStatus.NEW:
            customer.lead_status = LeadStatus.CONTACTED

        db.session.commit()
        flash("Here is your estimated system size.", "success")
        return redirect(url_for("customers.calculation_result", req_id=req.id))

    return render_template(
        "customers/requirement_form.html", form=form, appliances=appliances
    )


@customers_bp.route("/requirement/<int:req_id>")
@customer_required
def calculation_result(req_id):
    req = EnergyRequirement.query.filter_by(
        id=req_id, customer_id=current_user.customer.id
    ).first_or_404()

    packages = SolarPackage.query.filter_by(is_active=True).all()
    ranked = calc.recommend_packages(
        packages,
        recommended_kw=req.recommended_capacity_kw or 0,
        system_type=(
            req.preferred_system_type.value if req.preferred_system_type else None
        ),
        budget_max=req.budget_max,
    )[:4]

    return render_template(
        "customers/calculation_result.html", req=req, ranked=ranked
    )


@customers_bp.route("/requirements")
@customer_required
def requirement_history():
    return render_template(
        "customers/requirement_history.html",
        requirements=current_user.customer.energy_requirements,
    )


# =====================================================================
# Live calculator API — powers the instant preview on the form
# =====================================================================

@customers_bp.route("/api/calculate", methods=["POST"])
@customer_required
def api_calculate():
    """Returns a sizing estimate without saving anything.

    INTEGRATION NOTE (Member 2): you can reuse this from the quotation
    screen to re-size a system after the survey adjusts the numbers.
    """
    data = request.get_json(silent=True) or {}

    try:
        monthly_units = float(data.get("monthly_units_kwh") or 0)
    except (TypeError, ValueError):
        return jsonify({"error": "Monthly units must be a number."}), 400

    if monthly_units <= 0:
        return jsonify({"error": "Enter your monthly units to see an estimate."}), 400

    result = calc.calculate_requirement(
        monthly_units_kwh=monthly_units,
        peak_sun_hours=data.get("peak_sun_hours") or calc.DEFAULT_PEAK_SUN_HOURS,
        loss_factor=float(data.get("loss_factor") or calc.DEFAULT_LOSS_FACTOR),
        panel_watts=int(data.get("panel_watts") or calc.DEFAULT_PANEL_WATTS),
        backup_hours=float(data.get("backup_hours") or 0),
        appliance_rows=data.get("appliances") or [],
        available_roof_area=data.get("available_roof_area"),
        avg_monthly_bill=data.get("avg_monthly_bill"),
        system_type=data.get("system_type"),
    )
    return jsonify(result.to_dict())
