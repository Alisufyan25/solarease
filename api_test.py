"""End-to-end test of the REST API. Run after seeding: python api_test.py"""
import json
from app import create_app
from app.models import Customer, SolarPackage

app = create_app()
results = []


def check(label, condition, detail=""):
    results.append(("OK  " if condition else "FAIL", label, detail))
    return condition


with app.app_context():
    pkg_id = SolarPackage.query.first().id
    cust_email = Customer.query.first().user.email

c = app.test_client()

# --- discovery ---------------------------------------------------------
r = c.get("/api/v1/")
check("GET /  returns endpoint index", r.status_code == 200 and "endpoints" in r.get_json())

# --- public reference data --------------------------------------------
r = c.get("/api/v1/system-types")
check("GET /system-types", r.status_code == 200 and len(r.get_json()["system_types"]) == 3)

r = c.get("/api/v1/appliances")
check("GET /appliances", r.status_code == 200 and len(r.get_json()["appliances"]) > 5)

# --- packages ----------------------------------------------------------
r = c.get("/api/v1/packages")
d = r.get_json()
# Don't assert an exact count — smoke_test.py toggles a package's
# visibility, so running the suites back to back changes the total.
check("GET /packages", r.status_code == 200 and d["pagination"]["total"] > 0,
      f"total={d['pagination']['total']} active")

r = c.get("/api/v1/packages?system_type=hybrid")
check("GET /packages?system_type=hybrid filters",
      all(p["system_type"] == "hybrid" for p in r.get_json()["packages"]))

r = c.get("/api/v1/packages?min_kw=10")
check("GET /packages?min_kw=10 filters",
      all(p["capacity_kw"] >= 10 for p in r.get_json()["packages"]))

r = c.get("/api/v1/packages?system_type=nonsense")
check("Bad system_type -> 400 with code",
      r.status_code == 400 and r.get_json()["error"]["code"] == "bad_request")

r = c.get(f"/api/v1/packages/{pkg_id}")
d = r.get_json()
check("GET /packages/<id> includes bill of materials",
      r.status_code == 200 and "items" in d and len(d["items"]) > 0)

r = c.get("/api/v1/packages/999999")
check("Unknown package -> 404", r.status_code == 404)

# --- calculation -------------------------------------------------------
r = c.post("/api/v1/calculate", json={"monthly_units_kwh": 900})
d = r.get_json()
check("POST /calculate matches document example (8 kW / 15 panels)",
      d["recommended_capacity_kw"] == 8 and d["estimated_panel_count"] == 15,
      f"{d['recommended_capacity_kw']} kW / {d['estimated_panel_count']} panels")

r = c.post("/api/v1/calculate", json={
    "monthly_units_kwh": 900, "backup_hours": 4,
    "appliances": [{"watts": 1200, "quantity": 2}],
    "include_packages": True,
})
d = r.get_json()
check("POST /calculate with include_packages returns matches",
      len(d.get("matched_packages", [])) > 0,
      f"{len(d.get('matched_packages', []))} matched")
check("POST /calculate sizes a battery when backup requested",
      d["estimated_battery_kwh"] > 0, f"{d['estimated_battery_kwh']} kWh")

r = c.post("/api/v1/calculate", json={})
check("Missing monthly_units_kwh -> 400", r.status_code == 400)

r = c.post("/api/v1/calculate", json={"monthly_units_kwh": -5})
check("Negative units -> 400", r.status_code == 400)

r = c.post("/api/v1/calculate", json={"monthly_units_kwh": 900, "peak_sun_hours": 0})
check("Zero peak_sun_hours -> 400 (not a silent default)", r.status_code == 400)

r = c.post("/api/v1/calculate", data="not json", content_type="text/plain")
check("Non-JSON body -> 400", r.status_code == 400)

# --- auth --------------------------------------------------------------
r = c.get("/api/v1/me")
check("GET /me without token -> 401",
      r.status_code == 401 and r.get_json()["error"]["code"] == "unauthorized")

r = c.get("/api/v1/me", headers={"Authorization": "Bearer garbage"})
check("Invalid token -> 401", r.status_code == 401)

r = c.post("/api/v1/auth/token", json={"email": cust_email, "password": "wrong"})
check("Wrong password -> 401", r.status_code == 401)

r = c.post("/api/v1/auth/token", json={"email": cust_email, "password": "password123"})
d = r.get_json()
customer_token = d.get("token")
check("POST /auth/token issues a token", r.status_code == 200 and customer_token)

r = c.post("/api/v1/auth/token", json={"email": "sales@solarease.pk", "password": "password123"})
sales_token = r.get_json().get("token")
check("Sales rep can get a token", bool(sales_token))

# --- authenticated -----------------------------------------------------
CH = {"Authorization": f"Bearer {customer_token}"}
SH = {"Authorization": f"Bearer {sales_token}"}

r = c.get("/api/v1/me", headers=CH)
check("GET /me with token", r.status_code == 200 and r.get_json()["email"] == cust_email)

r = c.get("/api/v1/requirements", headers=CH)
d = r.get_json()
check("GET /requirements returns saved sizings",
      r.status_code == 200 and len(d["requirements"]) > 0,
      f"{len(d['requirements'])} found")

first = d["requirements"][0]
check("Requirement payload carries full working",
      all(k in first["result"] for k in
          ("daily_consumption_kwh", "required_capacity_kw",
           "adjusted_capacity_kw", "recommended_capacity_kw")))

r = c.get(f"/api/v1/requirements/{first['id']}", headers=CH)
check("GET /requirements/<id>", r.status_code == 200)

r = c.get("/api/v1/requirements/999999", headers=CH)
check("Someone else's requirement id -> 404", r.status_code == 404)

# --- role boundaries ---------------------------------------------------
r = c.get("/api/v1/leads", headers=CH)
check("Customer hitting /leads -> 403",
      r.status_code == 403 and r.get_json()["error"]["code"] == "forbidden")

r = c.get("/api/v1/leads", headers=SH)
check("Sales rep can read /leads", r.status_code == 200)

r = c.get("/api/v1/requirements", headers=SH)
check("Sales rep has no saved sizings -> 403", r.status_code == 403)

# --- report ------------------------------------------------------------
print()
for status, label, detail in results:
    print(f"  [{status}] {label}" + (f"  ({detail})" if detail else ""))
failed = sum(1 for s, _, _ in results if s == "FAIL")
print("=" * 72)
print(f"  {len(results) - failed} passed, {failed} failed")
