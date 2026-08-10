"""Hits every Member 1 route as each role and reports the status code.

Run after seeding:  python smoke_test.py
"""
from app import create_app
from app.extensions import db
from app.models import User, Customer, SolarPackage, EnergyRequirement

app = create_app()
app.config["WTF_CSRF_ENABLED"] = False

PASS = "PASS"
FAIL = "FAIL"
results = []


def check(client, method, path, expected, label):
    resp = client.open(path, method=method, follow_redirects=False)
    ok = resp.status_code in expected
    results.append((PASS if ok else FAIL, f"{method:4s} {path:44s} -> {resp.status_code}", label))
    return resp


def login(client, email, password="password123"):
    return client.post(
        "/auth/login",
        data={"email": email, "password": password},
        follow_redirects=True,
    )


with app.app_context():
    pkg = SolarPackage.query.first()
    cust = Customer.query.first()
    req = EnergyRequirement.query.first()
    cust_email = cust.user.email
    pkg_id, cust_id, req_id = pkg.id, cust.id, req.id
    prop_id = cust.properties[0].id

with app.test_client() as c:
    print("\n--- Anonymous ---")
    check(c, "GET", "/", [200], "landing page")
    check(c, "GET", "/auth/login", [200], "login form")
    check(c, "GET", "/auth/register", [200], "register form")
    check(c, "GET", "/packages/", [200], "package listing")
    check(c, "GET", f"/packages/{pkg_id}", [200], "package detail")
    check(c, "GET", "/packages/compare", [200], "compare page")
    check(c, "GET", "/packages/?system_type=hybrid&sort=price_low", [200], "filtered listing")
    check(c, "GET", "/customer/dashboard", [302], "customer area blocked")
    check(c, "GET", "/sales/leads", [302], "sales area blocked")
    check(c, "GET", "/packages/manage", [302], "admin area blocked")

with app.test_client() as c:
    print("\n--- Customer ---")
    r = login(c, cust_email)
    results.append((PASS if r.status_code == 200 else FAIL, "customer login", ""))
    check(c, "GET", "/dashboard", [302], "role redirect")
    check(c, "GET", "/customer/dashboard", [200], "customer dashboard")
    check(c, "GET", "/customer/properties", [200], "property list")
    check(c, "GET", "/customer/properties/add", [200], "add property form")
    check(c, "GET", f"/customer/properties/{prop_id}/edit", [200], "edit property form")
    check(c, "GET", "/customer/requirement", [200], "requirement form")
    check(c, "GET", f"/customer/requirement/{req_id}", [200, 404], "calculation result")
    check(c, "GET", "/customer/requirements", [200], "requirement history")
    check(c, "GET", "/auth/profile", [200], "profile")
    check(c, "GET", "/auth/change-password", [200], "change password")
    check(c, "GET", "/sales/leads", [403], "sales blocked for customer")
    check(c, "GET", "/packages/manage", [403], "admin blocked for customer")

    # Live calculator API
    resp = c.post("/customer/api/calculate", json={
        "monthly_units_kwh": 900, "backup_hours": 4,
        "appliances": [{"watts": 1200, "quantity": 2}],
        "available_roof_area": 500,
    })
    data = resp.get_json()
    ok = resp.status_code == 200 and data.get("recommended_capacity_kw") == 8
    results.append((PASS if ok else FAIL,
                    f"POST /customer/api/calculate -> {data.get('recommended_capacity_kw')} kW",
                    "matches doc example (8 kW)"))

with app.test_client() as c:
    print("\n--- Sales rep ---")
    login(c, "sales@solarease.pk")
    check(c, "GET", "/dashboard", [302], "role redirect")
    check(c, "GET", "/sales/leads", [200], "lead list")
    check(c, "GET", "/sales/leads?status=new&q=customer", [200], "filtered leads")
    check(c, "GET", f"/sales/leads/{cust_id}", [200], "lead detail")
    check(c, "GET", "/sales/performance", [200], "performance")
    check(c, "POST", f"/sales/leads/{cust_id}/status", [302, 200], "update status")
    check(c, "GET", f"/sales/leads/{cust_id}/quote", [302], "quotation handoff")
    check(c, "GET", "/packages/manage", [403], "admin blocked for sales")

with app.test_client() as c:
    print("\n--- Admin ---")
    login(c, "admin@solarease.pk")
    check(c, "GET", "/dashboard", [302], "role redirect")
    check(c, "GET", "/packages/manage", [200], "manage packages")
    check(c, "GET", "/packages/manage/new", [200], "new package form")
    check(c, "GET", f"/packages/manage/{pkg_id}/edit", [200], "edit package form")
    check(c, "POST", f"/packages/manage/{pkg_id}/toggle", [302], "toggle visibility")
    check(c, "GET", "/sales/leads", [200], "admin sees all leads")

# --- report -------------------------------------------------------------
print("\n" + "=" * 76)
failed = [r for r in results if r[0] == FAIL]
for status, line, label in results:
    mark = "OK  " if status == PASS else "FAIL"
    print(f"  [{mark}] {line}  {label}")

print("=" * 76)
print(f"  {len(results) - len(failed)} passed, {len(failed)} failed")
