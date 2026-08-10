"""Drives the whole business flow through the real HTTP routes.

Customer sizes a system -> books a survey -> engineer reports ->
sales quotes -> customer approves -> contract + payments + project
created -> stock allocated -> crew assigned -> checklist worked ->
project completed -> warranties issued -> service request raised.

Run after seeding:  python flow_test.py
"""
from app import create_app
from app.extensions import db
from app.models import (
    Customer, Product, ProductCategory, Inventory, SolarPackage,
    SurveyRequest, SurveyReport, Quotation, Contract, Payment,
    InstallationProject, Warranty, MaintenanceRequest, Notification,
    SurveyStatus, QuotationStatus, ProjectStatus, PaymentStatus, StockTxnType,
)
from app.services import operations as ops

app = create_app()
app.config["WTF_CSRF_ENABLED"] = False
results = []


def check(label, cond, detail=""):
    results.append(("OK  " if cond else "FAIL", label, detail))
    return cond


def login(c, email, pw="password123"):
    return c.post("/auth/login", data={"email": email, "password": pw},
                  follow_redirects=True)


# ---------------------------------------------------------------- setup
with app.app_context():
    cust = Customer.query.first()
    cust_email = cust.user.email
    cust_id = cust.id
    prop_id = cust.properties[0].id
    pkg = SolarPackage.query.filter(SolarPackage.capacity_kw >= 5).first()
    pkg_id = pkg.id

    # Give the package items real products so allocation has something to move
    cat = ProductCategory.query.first()
    if not Product.query.first():
        for name, price, qty in [("Canadian Solar 550W Panel", 22000, 200),
                                 ("Growatt 8kW Hybrid Inverter", 320000, 12),
                                 ("Pylontech 5kWh Battery", 240000, 20),
                                 ("Mounting Rail Set", 4500, 300)]:
            p = Product(category_id=cat.id, name=name, selling_price=price,
                        purchase_price=price * 0.72, unit="pcs", warranty_months=60)
            db.session.add(p)
            db.session.flush()
            db.session.add(Inventory(product_id=p.id, minimum_stock_level=10))
            db.session.flush()
            ops.move_stock(p, qty, StockTxnType.PURCHASE, notes="Opening stock")
        db.session.commit()

    # seed.py already links package items to sensible products. Don't
    # remap them here — an earlier version did, and mapping "Mounting
    # Structure x10" onto an inverter drained a 12-unit stock line and
    # made the suite fail on its second run.
    starting_stock = {p.id: p.on_hand for p in Product.query.all()}

# --------------------------------------------------------- 1. survey
c = app.test_client()
login(c, cust_email)

r = c.post("/surveys/request", data={
    "property_id": prop_id, "preferred_date": "2026-09-01",
    "preferred_time_slot": "09:00-12:00",
    "contact_person": "Test", "contact_phone": "03001112222",
    "special_instructions": "Gate code 4455",
}, follow_redirects=True)
check("Customer books a survey", r.status_code == 200)

with app.app_context():
    sr = SurveyRequest.query.filter_by(customer_id=cust_id).order_by(
        SurveyRequest.id.desc()).first()
    survey_id = sr.id
    check("Survey stored as 'requested'", sr.status == SurveyStatus.REQUESTED)

# --------------------------------------------------- 2. assign + report
admin = app.test_client()
login(admin, "admin@solarease.pk")

with app.app_context():
    from app.models import Staff, User, Role
    from app.models.enums import UserRole
    eng = Staff.query.join(User).join(Role).filter(
        Role.name == UserRole.ENGINEER).first()
    eng_id = eng.id

r = admin.post(f"/surveys/{survey_id}/assign", data={
    "engineer_id": eng_id, "scheduled_date": "2026-09-02",
    "scheduled_time": "10:00"}, follow_redirects=True)
with app.app_context():
    sr = db.session.get(SurveyRequest, survey_id)
    check("Engineer assigned", sr.status == SurveyStatus.ENGINEER_ASSIGNED
          and sr.assigned_engineer_id == eng_id)

engineer = app.test_client()
login(engineer, "engineer@solarease.pk")
r = engineer.post(f"/surveys/{survey_id}/report", data={
    "usable_area_sqft": 620, "roof_material": "RCC / Concrete",
    "roof_direction": "South", "recommended_capacity_kw": 8,
    "recommended_system_type": "hybrid", "is_feasible": "y",
    "engineer_notes": "Clear roof, no shading before 4pm.",
}, follow_redirects=True)
with app.app_context():
    sr = db.session.get(SurveyRequest, survey_id)
    check("Engineer files report", sr.report is not None
          and sr.status == SurveyStatus.REPORT_SUBMITTED)

# ------------------------------------------------------ 3. quotation
sales = app.test_client()
login(sales, "sales@solarease.pk")

r = sales.post(f"/quotations/new/{cust_id}", data={
    "property_id": prop_id, "package_id": pkg_id,
    "system_capacity_kw": 8, "system_type": "hybrid", "validity_days": 15,
}, follow_redirects=True)
check("Sales creates quotation", r.status_code == 200)

with app.app_context():
    q = Quotation.query.filter_by(customer_id=cust_id).order_by(
        Quotation.id.desc()).first()
    quote_id = q.id
    check("Quotation seeded with line items from package", len(q.items) > 0,
          f"{len(q.items)} items")
    check("Totals derived from line items, not typed",
          float(q.final_amount) > 0 and
          abs(float(q.equipment_cost) - sum(float(i.line_total) for i in q.items)) < 0.01,
          f"total {q.final_amount}")
    check("Quotation links to the survey report", q.survey_report_id is not None)

r = sales.get(f"/quotations/{quote_id}/pdf")
check("Quotation PDF renders", r.status_code == 200
      and r.data[:4] == b"%PDF", f"{len(r.data)} bytes")

r = sales.post(f"/quotations/{quote_id}/send", follow_redirects=True)
with app.app_context():
    q = db.session.get(Quotation, quote_id)
    check("Quotation sent to customer", q.status == QuotationStatus.SENT)

# --------------------------------------------------- 4. approval fan-out
r = c.post(f"/quotations/{quote_id}/approve", follow_redirects=True)
check("Customer approves", r.status_code == 200)

with app.app_context():
    q = db.session.get(Quotation, quote_id)
    check("Quotation marked approved", q.status == QuotationStatus.APPROVED)
    check("Contract created", q.contract is not None,
          q.contract.contract_number if q.contract else "")

    payment = Payment.query.filter_by(contract_id=q.contract.id).first()
    payment_id = payment.id
    check("Payment schedule created with 3 instalments",
          payment and len(payment.installments) == 3)
    check("Instalments follow 30/50/20",
          abs(float(payment.installments[0].due_amount)
              - float(q.final_amount) * 0.30) < 1)

    project = InstallationProject.query.filter_by(quotation_id=q.id).first()
    project_id = project.id
    check("Installation project created", project is not None,
          project.project_code if project else "")
    check("15-point checklist seeded", project.checklist_total == 15)
    check("Equipment plan copied from quotation", len(project.equipment) > 0,
          f"{len(project.equipment)} lines")

# ------------------------------------------------------ 5. payment
finance = app.test_client()
login(finance, "finance@solarease.pk")

with app.app_context():
    inst = db.session.get(Payment, payment_id).installments[0]
    inst_id = inst.id
    due = float(inst.due_amount)

r = c.post(f"/payments/installments/{inst_id}/record", data={
    "paid_amount": due, "method": "bank_transfer",
    "transaction_ref": "TRX-99001"}, follow_redirects=True)
with app.app_context():
    p = db.session.get(Payment, payment_id)
    check("Unverified payment does NOT count as paid",
          float(p.amount_paid) == 0
          and p.status == PaymentStatus.VERIFICATION_REQUIRED)

r = finance.post(f"/payments/installments/{inst_id}/verify", follow_redirects=True)
with app.app_context():
    p = db.session.get(Payment, payment_id)
    check("Verified payment counts", float(p.amount_paid) == due
          and p.status == PaymentStatus.ADVANCE_PAID, f"{p.percent_paid}% paid")

# ------------------------------------------------------ 6. allocation
inv = app.test_client()
login(inv, "inventory@solarease.pk")

r = inv.post(f"/installations/{project_id}/allocate", follow_redirects=True)
with app.app_context():
    proj = db.session.get(InstallationProject, project_id)
    check("Equipment reserved", proj.status == ProjectStatus.EQUIPMENT_RESERVED)
    dropped = any(p.on_hand < starting_stock[p.id] for p in Product.query.all())
    check("Stock actually decreased", dropped)
    check("Allocation wrote ledger rows",
          any(t.project_id == project_id for t in
              db.session.query(__import__("app.models", fromlist=["StockTransaction"])
                               .StockTransaction).all()))

# Over-allocation must be refused rather than going negative
with app.app_context():
    prod = Product.query.first()
    on_hand = prod.on_hand
    try:
        ops.move_stock(prod, on_hand + 500, StockTxnType.ALLOCATION)
        db.session.rollback()
        check("Over-allocation refused", False, "no error raised")
    except ValueError:
        db.session.rollback()
        check("Over-allocation refused", True)

# ---------------------------------------------------- 7. installation
r = admin.post(f"/installations/{project_id}/crew", data={
    "staff_id": eng_id, "role": "Lead technician"}, follow_redirects=True)
with app.app_context():
    proj = db.session.get(InstallationProject, project_id)
    check("Crew assigned", len(proj.crew) > 0)

tech = app.test_client()
login(tech, "technician@solarease.pk")
with app.app_context():
    item_id = db.session.get(InstallationProject, project_id).checklist[0].id
r = tech.post(f"/installations/{project_id}/checklist/{item_id}", follow_redirects=True)
with app.app_context():
    proj = db.session.get(InstallationProject, project_id)
    check("Technician ticks checklist item", proj.checklist_done == 1)

for stage in ["started", "panels_installed", "inverter_installed",
              "wiring_completed", "testing", "handover", "completed"]:
    admin.post(f"/installations/{project_id}/status",
               data={"status": stage, "note": f"Stage {stage}"},
               follow_redirects=True)

with app.app_context():
    proj = db.session.get(InstallationProject, project_id)
    check("Project completes at 100%", proj.status == ProjectStatus.COMPLETED
          and proj.progress_percent == 100)
    check("Progress log records each stage", len(proj.updates) >= 8,
          f"{len(proj.updates)} entries")

# ------------------------------------------------------- 8. warranty
with app.app_context():
    ws = Warranty.query.filter_by(project_id=project_id).all()
    check("Warranties issued on completion", len(ws) > 0, f"{len(ws)} issued")
    check("Warranty clock starts at handover",
          all(w.days_remaining > 0 for w in ws))
    warranty_id = ws[0].id

r = c.post(f"/warranties/{warranty_id}/claim",
           data={"issue_description": "Inverter showing error E04"},
           follow_redirects=True)
check("Customer files a warranty claim", r.status_code == 200)

r = c.post("/warranties/maintenance/new", data={
    "issue_type": "Low power production", "priority": "high",
    "description": "Output dropped after last week's storm"},
    follow_redirects=True)
with app.app_context():
    m = MaintenanceRequest.query.filter_by(customer_id=cust_id).first()
    check("Service request raised", m is not None,
          m.request_number if m else "")

# --------------------------------------------------- 9. notifications
with app.app_context():
    n = Notification.query.filter_by(user_id=db.session.get(
        Customer, cust_id).user_id).count()
    check("Customer notified along the way", n >= 4, f"{n} notifications")

# ------------------------------------------------------- 10. reporting
r = admin.get("/admin/")
check("Admin dashboard renders", r.status_code == 200)
r = admin.get("/admin/reports")
check("Reports render", r.status_code == 200)

# ---------------------------------------------------------- report
print()
for status, label, detail in results:
    print(f"  [{status}] {label}" + (f"  ({detail})" if detail else ""))
failed = sum(1 for s, _, _ in results if s == "FAIL")
print("=" * 74)
print(f"  {len(results) - failed} passed, {failed} failed")
