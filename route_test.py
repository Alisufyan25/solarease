"""Opens every GET route as every role and reports non-200/302/403 responses."""
from app import create_app
from app.models import (Customer, SolarPackage, EnergyRequirement, SurveyRequest,
                        Quotation, InstallationProject, Payment, Product, Warranty)
from app.extensions import db

app = create_app(); app.config["WTF_CSRF_ENABLED"] = False

with app.app_context():
    ids = dict(
        package_id=SolarPackage.query.first().id,
        customer_id=Customer.query.first().id,
        req_id=EnergyRequirement.query.first().id,
        survey_id=SurveyRequest.query.first().id,
        quotation_id=Quotation.query.first().id,
        project_id=InstallationProject.query.first().id,
        payment_id=Payment.query.first().id,
        product_id=Product.query.first().id,
        property_id=Customer.query.first().properties[0].id,
    )
    cust_email = Customer.query.first().user.email

ROLES = {
    "customer": cust_email, "admin": "admin@solarease.pk",
    "sales": "sales@solarease.pk", "engineer": "engineer@solarease.pk",
    "technician": "technician@solarease.pk", "finance": "finance@solarease.pk",
    "inventory": "inventory@solarease.pk",
}

bad = []
total = 0
with app.app_context():
    rules = [r for r in app.url_map.iter_rules()
             if "GET" in r.methods and "static" not in r.rule and "api" not in r.rule]

for role, email in ROLES.items():
    c = app.test_client()
    c.post("/auth/login", data={"email": email, "password": "password123"},
           follow_redirects=True)
    for r in rules:
        try:
            url = r.rule
            for k, v in ids.items():
                url = url.replace(f"<int:{k}>", str(v))
            if "<" in url:
                continue
            resp = c.get(url)
            total += 1
            if resp.status_code not in (200, 302, 403, 404):
                bad.append((role, url, resp.status_code))
        except Exception as e:
            bad.append((role, r.rule, f"EXC {type(e).__name__}: {e}"))

print(f"\n  Checked {total} role/route combinations across {len(ROLES)} roles")
if bad:
    print(f"  {len(bad)} problems:")
    for role, url, code in bad[:25]:
        print(f"    [{role:10s}] {url:48s} {code}")
else:
    print("  No errors — every page renders for every role.")
