from flask import render_template, redirect, url_for, flash, request

from app.packages import packages_bp
from app.packages.forms import PackageForm
from app.auth.decorators import admin_required
from app.extensions import db
from app.models import SolarPackage, SolarSystemType
from app.models.enums import SystemType, PropertyType


# =====================================================================
# Public / customer views
# =====================================================================

@packages_bp.route("/")
def listing():
    """Filterable package catalogue. Open to everyone — packages are
    marketing material, not private data."""
    query = SolarPackage.query.filter_by(is_active=True)

    system_type = request.args.get("system_type")
    if system_type:
        try:
            st = SolarSystemType.query.filter_by(code=SystemType(system_type)).first()
            if st:
                query = query.filter_by(system_type_id=st.id)
        except ValueError:
            pass

    property_type = request.args.get("property_type")
    if property_type:
        try:
            query = query.filter_by(suitable_for=PropertyType(property_type))
        except ValueError:
            pass

    min_kw = request.args.get("min_kw", type=float)
    max_kw = request.args.get("max_kw", type=float)
    if min_kw:
        query = query.filter(SolarPackage.capacity_kw >= min_kw)
    if max_kw:
        query = query.filter(SolarPackage.capacity_kw <= max_kw)

    max_price = request.args.get("max_price", type=float)
    if max_price:
        query = query.filter(SolarPackage.estimated_price <= max_price)

    sort = request.args.get("sort", "capacity")
    if sort == "price_low":
        query = query.order_by(SolarPackage.estimated_price.asc())
    elif sort == "price_high":
        query = query.order_by(SolarPackage.estimated_price.desc())
    else:
        query = query.order_by(SolarPackage.capacity_kw.asc())

    page = request.args.get("page", 1, type=int)
    pagination = query.paginate(page=page, per_page=9, error_out=False)

    return render_template(
        "packages/listing.html",
        pagination=pagination,
        packages=pagination.items,
        system_types=SolarSystemType.query.filter_by(is_active=True).all(),
        property_types=list(PropertyType),
        filters=request.args,
    )


@packages_bp.route("/<int:package_id>")
def detail(package_id):
    package = SolarPackage.query.get_or_404(package_id)
    similar = (
        SolarPackage.query.filter(
            SolarPackage.id != package.id,
            SolarPackage.is_active.is_(True),
        )
        .order_by(db.func.abs(SolarPackage.capacity_kw - package.capacity_kw))
        .limit(3)
        .all()
    )
    return render_template("packages/detail.html", package=package, similar=similar)


@packages_bp.route("/compare")
def compare():
    """Side-by-side comparison. Accepts ?ids=1&ids=2&ids=3 (max 3)."""
    ids = request.args.getlist("ids", type=int)[:3]
    packages = SolarPackage.query.filter(SolarPackage.id.in_(ids)).all() if ids else []
    all_packages = (
        SolarPackage.query.filter_by(is_active=True)
        .order_by(SolarPackage.capacity_kw)
        .all()
    )
    return render_template(
        "packages/compare.html", packages=packages, all_packages=all_packages
    )


# =====================================================================
# Admin CRUD
# =====================================================================

@packages_bp.route("/manage")
@admin_required
def manage():
    page = request.args.get("page", 1, type=int)
    pagination = SolarPackage.query.order_by(SolarPackage.capacity_kw).paginate(
        page=page, per_page=15, error_out=False
    )
    return render_template(
        "packages/manage.html", pagination=pagination, packages=pagination.items
    )


def _system_type_choices():
    return [
        (st.id, st.display_name)
        for st in SolarSystemType.query.filter_by(is_active=True).all()
    ]


@packages_bp.route("/manage/new", methods=["GET", "POST"])
@admin_required
def create():
    form = PackageForm()
    form.system_type_id.choices = _system_type_choices()

    if form.validate_on_submit():
        package = SolarPackage(
            name=form.name.data.strip(),
            system_type_id=form.system_type_id.data,
            capacity_kw=form.capacity_kw.data,
            suitable_for=(
                PropertyType(form.suitable_for.data) if form.suitable_for.data else None
            ),
            description=form.description.data or None,
            panel_count=form.panel_count.data,
            panel_watts=form.panel_watts.data,
            inverter_spec=form.inverter_spec.data or None,
            battery_spec=form.battery_spec.data or None,
            structure_included=form.structure_included.data,
            cables_included=form.cables_included.data,
            installation_included=form.installation_included.data,
            warranty_years=form.warranty_years.data,
            estimated_price=form.estimated_price.data,
            is_active=form.is_active.data,
        )
        db.session.add(package)
        db.session.commit()
        flash(f"Package '{package.name}' created.", "success")
        return redirect(url_for("packages.manage"))

    return render_template("packages/package_form.html", form=form, mode="create")


@packages_bp.route("/manage/<int:package_id>/edit", methods=["GET", "POST"])
@admin_required
def edit(package_id):
    package = SolarPackage.query.get_or_404(package_id)
    form = PackageForm(obj=package)
    form.system_type_id.choices = _system_type_choices()

    if request.method == "GET":
        form.suitable_for.data = (
            package.suitable_for.value if package.suitable_for else ""
        )

    if form.validate_on_submit():
        package.name = form.name.data.strip()
        package.system_type_id = form.system_type_id.data
        package.capacity_kw = form.capacity_kw.data
        package.suitable_for = (
            PropertyType(form.suitable_for.data) if form.suitable_for.data else None
        )
        package.description = form.description.data or None
        package.panel_count = form.panel_count.data
        package.panel_watts = form.panel_watts.data
        package.inverter_spec = form.inverter_spec.data or None
        package.battery_spec = form.battery_spec.data or None
        package.structure_included = form.structure_included.data
        package.cables_included = form.cables_included.data
        package.installation_included = form.installation_included.data
        package.warranty_years = form.warranty_years.data
        package.estimated_price = form.estimated_price.data
        package.is_active = form.is_active.data
        db.session.commit()
        flash("Package updated.", "success")
        return redirect(url_for("packages.manage"))

    return render_template(
        "packages/package_form.html", form=form, mode="edit", package=package
    )


@packages_bp.route("/manage/<int:package_id>/toggle", methods=["POST"])
@admin_required
def toggle_active(package_id):
    """Soft delete. Hard-deleting a package would orphan any quotation
    that referenced it, so we hide it instead."""
    package = SolarPackage.query.get_or_404(package_id)
    package.is_active = not package.is_active
    db.session.commit()
    state = "visible to customers" if package.is_active else "hidden"
    flash(f"'{package.name}' is now {state}.", "success")
    return redirect(url_for("packages.manage"))
