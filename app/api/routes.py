"""REST API — Phase 6 of the project document.

Design notes:
  * Versioned under /api/v1 so a later breaking change doesn't strand
    existing clients.
  * Token auth, not session cookies. An API client isn't a browser and
    shouldn't need CSRF tokens or a login form.
  * Consistent envelope: success returns the payload directly, errors
    always return {"error": {"code": ..., "message": ...}}.
  * Read endpoints are public where the data is public (packages are
    marketing material); anything touching a customer needs a token.

Auth flow:
    POST /api/v1/auth/token   {"email": ..., "password": ...}
      -> {"token": "...", "expires_in": 86400, "user": {...}}
    Then send:  Authorization: Bearer <token>
"""
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import Blueprint, request, jsonify, current_app
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

from app.extensions import db, csrf
from app.models import User, Customer, SolarPackage, SolarSystemType, EnergyRequirement, Appliance
from app.models.enums import SystemType, PropertyType, UserRole
from app.services import solar_calculator as calc

api_bp = Blueprint("api", __name__)

TOKEN_TTL = 86400  # 24 hours


# ---------------------------------------------------------------------
# Errors — one shape for every failure
# ---------------------------------------------------------------------

def fail(code, message, status):
    return jsonify({"error": {"code": code, "message": message}}), status


@api_bp.errorhandler(404)
def api_not_found(e):
    return fail("not_found", "No resource at that address.", 404)


@api_bp.errorhandler(405)
def api_bad_method(e):
    return fail("method_not_allowed", "That method isn't allowed here.", 405)


@api_bp.errorhandler(500)
def api_server_error(e):
    db.session.rollback()
    return fail("server_error", "Something failed on our side.", 500)


# ---------------------------------------------------------------------
# Token handling
# ---------------------------------------------------------------------

def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="api-token")


def issue_token(user):
    return _serializer().dumps({"uid": user.id})


def resolve_token(token):
    try:
        data = _serializer().loads(token, max_age=TOKEN_TTL)
    except SignatureExpired:
        return None, "expired"
    except BadSignature:
        return None, "invalid"
    user = db.session.get(User, data.get("uid"))
    if user is None or not user.is_active:
        return None, "invalid"
    return user, None


def token_required(*roles):
    """Require a valid bearer token, optionally restricted to roles."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            header = request.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                return fail("unauthorized",
                            "Send an Authorization: Bearer <token> header.", 401)

            user, problem = resolve_token(header[7:].strip())
            if problem == "expired":
                return fail("token_expired", "Token has expired. Request a new one.", 401)
            if problem:
                return fail("unauthorized", "Token is not valid.", 401)

            if roles and not user.has_role(*roles):
                return fail("forbidden", "Your role can't access this resource.", 403)

            request.api_user = user
            return view(*args, **kwargs)
        return wrapper
    return decorator


# ---------------------------------------------------------------------
# Serializers
# ---------------------------------------------------------------------

def user_json(u):
    return {
        "id": u.id,
        "full_name": u.full_name,
        "email": u.email,
        "phone": u.phone,
        "role": u.role.name.value,
    }


def package_json(p, detail=False):
    out = {
        "id": p.id,
        "name": p.name,
        "capacity_kw": float(p.capacity_kw),
        "system_type": p.system_type.code.value,
        "system_type_label": p.system_type.display_name,
        "suitable_for": p.suitable_for.value if p.suitable_for else None,
        "panel_count": p.panel_count,
        "panel_watts": p.panel_watts,
        "estimated_price": float(p.estimated_price),
        "price_per_kw": round(p.price_per_kw, 2),
        "warranty_years": p.warranty_years,
        "is_active": p.is_active,
    }
    if detail:
        out.update({
            "description": p.description,
            "inverter": p.inverter_spec,
            "battery": p.battery_spec,
            "includes": {
                "structure": p.structure_included,
                "cables": p.cables_included,
                "installation": p.installation_included,
            },
            "items": [
                {"name": i.item_name, "quantity": float(i.quantity), "unit": i.unit}
                for i in p.items
            ],
        })
    return out


def requirement_json(r):
    return {
        "id": r.id,
        "created_at": r.created_at.isoformat(),
        "property": {
            "id": r.property.id,
            "name": r.property.display_name,
            "type": r.property.property_type.value,
            "city": r.property.address.city,
        },
        "inputs": {
            "monthly_units_kwh": float(r.monthly_units_kwh),
            "avg_monthly_bill": float(r.avg_monthly_bill) if r.avg_monthly_bill else None,
            "available_roof_area": float(r.available_roof_area) if r.available_roof_area else None,
            "backup_hours": float(r.required_backup_hours or 0),
            "preferred_system_type": r.preferred_system_type.value if r.preferred_system_type else None,
        },
        "result": {
            "daily_consumption_kwh": float(r.daily_consumption_kwh or 0),
            "peak_sun_hours": float(r.peak_sun_hours or 0),
            "required_capacity_kw": float(r.required_capacity_kw or 0),
            "loss_factor": float(r.loss_factor or 0),
            "adjusted_capacity_kw": float(r.adjusted_capacity_kw or 0),
            "recommended_capacity_kw": float(r.recommended_capacity_kw or 0),
            "estimated_panel_count": r.estimated_panel_count,
            "estimated_battery_kwh": float(r.estimated_battery_kwh or 0),
            "required_roof_area_sqft": float(r.required_roof_area_sqft or 0),
            "roof_area_sufficient": r.roof_area_sufficient,
        },
        "appliances": [
            {"name": ca.appliance.name, "quantity": ca.quantity, "watts": ca.effective_watts}
            for ca in r.appliances
        ],
    }


# ---------------------------------------------------------------------
# Meta
# ---------------------------------------------------------------------

@api_bp.route("/")
def index():
    return jsonify({
        "service": "SolarEase API",
        "version": "v1",
        "endpoints": {
            "POST /api/v1/auth/token": "Exchange email and password for a bearer token",
            "GET  /api/v1/me": "Current token holder",
            "GET  /api/v1/system-types": "On-grid, off-grid, hybrid",
            "GET  /api/v1/appliances": "Appliance catalogue with default wattage",
            "GET  /api/v1/packages": "List packages (filters: system_type, min_kw, max_kw, max_price)",
            "GET  /api/v1/packages/<id>": "One package with its bill of materials",
            "POST /api/v1/calculate": "Size a system from monthly units (no auth, nothing saved)",
            "GET  /api/v1/requirements": "Your saved sizings",
            "GET  /api/v1/requirements/<id>": "One saved sizing",
            "GET  /api/v1/leads": "Sales pipeline (sales_rep or admin only)",
        },
    })


@api_bp.route("/auth/token", methods=["POST"])
def auth_token():
    body = request.get_json(silent=True) or {}
    email = (body.get("email") or "").lower().strip()
    password = body.get("password") or ""

    if not email or not password:
        return fail("bad_request", "Both email and password are required.", 400)

    user = User.query.filter_by(email=email).first()
    if user is None or not user.check_password(password):
        # Same response either way — don't reveal which emails exist
        return fail("invalid_credentials", "Email or password is incorrect.", 401)
    if not user.is_active:
        return fail("account_inactive", "This account is inactive.", 403)

    user.last_login_at = datetime.now(timezone.utc)
    db.session.commit()

    return jsonify({
        "token": issue_token(user),
        "token_type": "Bearer",
        "expires_in": TOKEN_TTL,
        "user": user_json(user),
    })


@api_bp.route("/me")
@token_required()
def me():
    return jsonify(user_json(request.api_user))


# ---------------------------------------------------------------------
# Reference data (public)
# ---------------------------------------------------------------------

@api_bp.route("/system-types")
def system_types():
    rows = SolarSystemType.query.filter_by(is_active=True).all()
    return jsonify({"system_types": [
        {
            "code": s.code.value,
            "name": s.display_name,
            "description": s.description,
            "requires_battery": s.requires_battery,
            "grid_connected": s.grid_connected,
        } for s in rows
    ]})


@api_bp.route("/appliances")
def appliances():
    rows = Appliance.query.filter_by(is_active=True).order_by(Appliance.name).all()
    return jsonify({"appliances": [
        {"id": a.id, "name": a.name, "default_watts": a.default_watts, "category": a.category}
        for a in rows
    ]})


# ---------------------------------------------------------------------
# Packages (public)
# ---------------------------------------------------------------------

@api_bp.route("/packages")
def packages():
    q = SolarPackage.query.filter_by(is_active=True)

    st = request.args.get("system_type")
    if st:
        try:
            row = SolarSystemType.query.filter_by(code=SystemType(st)).first()
            if row:
                q = q.filter_by(system_type_id=row.id)
        except ValueError:
            return fail("bad_request",
                        "system_type must be on_grid, off_grid or hybrid.", 400)

    pt = request.args.get("property_type")
    if pt:
        try:
            q = q.filter_by(suitable_for=PropertyType(pt))
        except ValueError:
            return fail("bad_request",
                        "property_type must be residential, commercial, "
                        "agricultural or industrial.", 400)

    for arg, col, op in (("min_kw", SolarPackage.capacity_kw, "ge"),
                         ("max_kw", SolarPackage.capacity_kw, "le"),
                         ("max_price", SolarPackage.estimated_price, "le")):
        v = request.args.get(arg, type=float)
        if v is not None:
            q = q.filter(col >= v if op == "ge" else col <= v)

    page = request.args.get("page", 1, type=int)
    per_page = min(request.args.get("per_page", 20, type=int), 100)
    pg = q.order_by(SolarPackage.capacity_kw).paginate(
        page=page, per_page=per_page, error_out=False
    )

    return jsonify({
        "packages": [package_json(p) for p in pg.items],
        "pagination": {
            "page": pg.page, "per_page": pg.per_page,
            "total": pg.total, "pages": pg.pages,
        },
    })


@api_bp.route("/packages/<int:package_id>")
def package_detail(package_id):
    p = db.session.get(SolarPackage, package_id)
    if p is None:
        return fail("not_found", "No package with that id.", 404)
    return jsonify(package_json(p, detail=True))


# ---------------------------------------------------------------------
# Calculation (public — it's a quote tool, nothing is stored)
# ---------------------------------------------------------------------

@api_bp.route("/calculate", methods=["POST"])
def calculate():
    body = request.get_json(silent=True)
    if body is None:
        return fail("bad_request", "Send a JSON body with Content-Type: application/json.", 400)

    raw = body.get("monthly_units_kwh")
    if raw is None:
        return fail("bad_request", "monthly_units_kwh is required.", 400)
    try:
        units = float(raw)
    except (TypeError, ValueError):
        return fail("bad_request", "monthly_units_kwh must be a number.", 400)
    if units <= 0:
        return fail("bad_request", "monthly_units_kwh must be greater than zero.", 400)

    psh = body.get("peak_sun_hours")
    if psh is not None:
        try:
            if float(psh) <= 0:
                return fail("bad_request", "peak_sun_hours must be greater than zero.", 400)
        except (TypeError, ValueError):
            return fail("bad_request", "peak_sun_hours must be a number.", 400)

    try:
        result = calc.calculate_requirement(
            monthly_units_kwh=units,
            peak_sun_hours=psh if psh is not None else calc.DEFAULT_PEAK_SUN_HOURS,
            loss_factor=body.get("loss_factor") or calc.DEFAULT_LOSS_FACTOR,
            panel_watts=int(body.get("panel_watts") or calc.DEFAULT_PANEL_WATTS),
            backup_hours=body.get("backup_hours") or 0,
            appliance_rows=body.get("appliances") or [],
            available_roof_area=body.get("available_roof_area"),
            avg_monthly_bill=body.get("avg_monthly_bill"),
            system_type=body.get("system_type"),
        )
    except (ValueError, TypeError) as exc:
        return fail("bad_request", str(exc), 400)

    payload = result.to_dict()

    # Bolt on matching packages so a client gets sizing and options in one call
    if body.get("include_packages"):
        rows = SolarPackage.query.filter_by(is_active=True).all()
        ranked = calc.recommend_packages(
            rows,
            recommended_kw=result.recommended_capacity_kw,
            system_type=body.get("system_type"),
            budget_max=body.get("budget_max"),
        )[:5]
        payload["matched_packages"] = [
            dict(package_json(p), match_score=round(score, 1)) for score, p in ranked
        ]

    return jsonify(payload)


# ---------------------------------------------------------------------
# Requirements (customer's own data)
# ---------------------------------------------------------------------

@api_bp.route("/requirements")
@token_required()
def requirements():
    user = request.api_user
    if not user.customer:
        return fail("forbidden", "Only customer accounts have saved sizings.", 403)
    return jsonify({
        "requirements": [requirement_json(r) for r in user.customer.energy_requirements]
    })


@api_bp.route("/requirements/<int:req_id>")
@token_required()
def requirement_detail(req_id):
    user = request.api_user
    if not user.customer:
        return fail("forbidden", "Only customer accounts have saved sizings.", 403)

    r = EnergyRequirement.query.filter_by(
        id=req_id, customer_id=user.customer.id
    ).first()
    if r is None:
        # 404 rather than 403 — don't confirm that someone else's id exists
        return fail("not_found", "No sizing with that id on your account.", 404)
    return jsonify(requirement_json(r))


# ---------------------------------------------------------------------
# Sales
# ---------------------------------------------------------------------

@api_bp.route("/leads")
@token_required(UserRole.SALES_REP, UserRole.ADMIN)
def leads():
    user = request.api_user
    q = Customer.query
    if not user.is_admin:
        q = q.filter_by(assigned_sales_rep_id=user.id)

    page = request.args.get("page", 1, type=int)
    pg = q.order_by(Customer.created_at.desc()).paginate(
        page=page, per_page=min(request.args.get("per_page", 20, type=int), 100),
        error_out=False,
    )

    out = []
    for c in pg.items:
        latest = c.latest_requirement
        out.append({
            "id": c.id,
            "full_name": c.full_name,
            "email": c.email,
            "phone": c.phone,
            "company_name": c.company_name,
            "lead_status": c.lead_status.value,
            "lead_source": c.lead_source,
            "city": c.default_address.city if c.default_address else None,
            "recommended_capacity_kw": (
                float(latest.recommended_capacity_kw)
                if latest and latest.recommended_capacity_kw else None
            ),
        })

    return jsonify({
        "leads": out,
        "pagination": {"page": pg.page, "total": pg.total, "pages": pg.pages},
    })
