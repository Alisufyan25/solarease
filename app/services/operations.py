"""Cross-module business rules.

Kept out of the route layer so the same logic can be reused by the API,
a background job, or a test without dragging a request context along.
"""
from datetime import date, timedelta

from app.extensions import db
from app.models import (
    Quotation, QuotationItem, Contract, InstallationProject,
    InstallationChecklist, ProgressUpdate, ProjectEquipment, ProjectStaff,
    Payment, PaymentInstallment, Product, Inventory, StockTransaction,
    Warranty, Notification, SolarPackage,
    QuotationStatus, ProjectStatus, PaymentStatus, StockTxnType,
    CHECKLIST_ITEMS,
)


# ---------------------------------------------------------------------
# Document numbering
# ---------------------------------------------------------------------

def next_number(model, column, prefix):
    """Sequential per year: QTN-2026-00128.

    Counting existing rows for the year is fine at this scale. A busy
    production system would use a dedicated sequence to avoid two
    requests racing for the same number.
    """
    year = date.today().year
    like = f"{prefix}-{year}-%"
    count = model.query.filter(column.like(like)).count()
    return f"{prefix}-{year}-{count + 1:05d}"


# ---------------------------------------------------------------------
# Quotations
# ---------------------------------------------------------------------

def build_quotation(customer, prop, capacity_kw, system_type, created_by,
                    package=None, survey_report=None, validity_days=15):
    q = Quotation(
        quotation_number=next_number(Quotation, Quotation.quotation_number, "QTN"),
        customer_id=customer.id,
        property_id=prop.id,
        package_id=package.id if package else None,
        survey_report_id=survey_report.id if survey_report else None,
        created_by=created_by,
        system_capacity_kw=capacity_kw,
        system_type=system_type,
        validity_days=validity_days,
        expiry_date=date.today() + timedelta(days=validity_days),
        payment_terms="30% advance, 50% before installation, 20% on handover.",
        warranty_terms="Panels 12 years, inverter 5 years, workmanship 1 year.",
    )
    db.session.add(q)
    db.session.flush()

    # Seed line items from the package so the rep edits rather than types
    if package:
        for idx, item in enumerate(package.items):
            unit_price = 0
            if item.product_id:
                p = db.session.get(Product, item.product_id)
                if p and p.selling_price:
                    unit_price = float(p.selling_price)
            if not unit_price:
                # Fall back to a share of package price, weighted by quantity
                total_qty = sum(float(i.quantity) for i in package.items) or 1
                unit_price = float(package.estimated_price) * 0.75 / total_qty

            qty = float(item.quantity)
            db.session.add(QuotationItem(
                quotation_id=q.id, product_id=item.product_id,
                item_name=item.item_name, quantity=qty, unit=item.unit,
                unit_price=round(unit_price, 2),
                line_total=round(unit_price * qty, 2),
                sort_order=idx,
            ))
        db.session.flush()
        q.installation_charges = round(float(package.estimated_price) * 0.08, 2)
        q.transportation_charges = 20000
        q.tax_amount = round(float(package.estimated_price) * 0.02, 2)

    q.recalculate()
    return q


def approve_quotation(quotation, ip=None):
    """Approval fans out: contract, payment schedule, project, checklist."""
    from datetime import datetime, timezone

    quotation.status = QuotationStatus.APPROVED
    quotation.responded_at = datetime.now(timezone.utc)

    contract = Contract(
        contract_number=next_number(Contract, Contract.contract_number, "CTR"),
        quotation_id=quotation.id,
        customer_id=quotation.customer_id,
        total_amount=quotation.final_amount,
        project_scope=f"Supply and installation of a {quotation.system_capacity_kw} kW "
                      f"{quotation.system_type.label} solar system.",
        installation_timeline="Installation begins within 14 days of advance payment "
                              "and completes within 7 working days.",
        payment_schedule=quotation.payment_terms,
        warranty_conditions=quotation.warranty_terms,
        cancellation_policy="Cancellation before equipment dispatch is refundable "
                            "less 5% handling. After dispatch, equipment is non-refundable.",
        is_accepted=True,
        accepted_at=datetime.now(timezone.utc),
        accepted_ip=ip,
    )
    db.session.add(contract)
    db.session.flush()

    payment = create_payment_schedule(quotation, contract)
    project = create_project(quotation, contract)
    db.session.flush()
    payment.project_id = project.id

    Notification.send(
        quotation.customer.user_id,
        "Quotation approved",
        f"Contract {contract.contract_number} is ready and project "
        f"{project.project_code} has been created.",
        kind="quotation_approved",
    )
    return contract, payment, project


# ---------------------------------------------------------------------
# Payments
# ---------------------------------------------------------------------

SCHEDULE = [(1, "30% advance", 0.30, 0),
            (2, "50% before installation", 0.50, 14),
            (3, "20% on handover", 0.20, 30)]


def create_payment_schedule(quotation, contract):
    total = float(quotation.final_amount)
    payment = Payment(
        payment_number=next_number(Payment, Payment.payment_number, "PAY"),
        customer_id=quotation.customer_id,
        contract_id=contract.id,
        total_amount=total,
        balance_due=total,
        status=PaymentStatus.PENDING,
    )
    db.session.add(payment)
    db.session.flush()

    for no, label, share, offset in SCHEDULE:
        db.session.add(PaymentInstallment(
            payment_id=payment.id, installment_no=no, label=label,
            due_amount=round(total * share, 2),
            due_date=date.today() + timedelta(days=offset),
        ))
    db.session.flush()
    return payment


def verify_installment(installment, verified_by):
    from datetime import datetime, timezone

    installment.is_verified = True
    installment.verified_by = verified_by
    installment.verified_at = datetime.now(timezone.utc)
    payment = installment.payment
    payment.recalculate()

    Notification.send(
        payment.customer.user_id,
        "Payment confirmed",
        f"We've confirmed {installment.label} on {payment.payment_number}.",
        kind="payment_verified",
    )
    return payment


# ---------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------

def create_project(quotation, contract):
    project = InstallationProject(
        project_code=next_number(InstallationProject,
                                 InstallationProject.project_code, "PRJ"),
        customer_id=quotation.customer_id,
        property_id=quotation.property_id,
        contract_id=contract.id,
        quotation_id=quotation.id,
        system_capacity_kw=quotation.system_capacity_kw,
        system_type=quotation.system_type,
        status=ProjectStatus.CREATED,
        progress_percent=ProjectStatus.CREATED.percent,
        expected_completion_date=date.today() + timedelta(days=21),
    )
    db.session.add(project)
    db.session.flush()

    for idx, item in enumerate(CHECKLIST_ITEMS):
        db.session.add(InstallationChecklist(
            project_id=project.id, item_name=item, sort_order=idx
        ))

    # Carry the quotation's line items across as the equipment plan
    for item in quotation.items:
        if item.product_id:
            db.session.add(ProjectEquipment(
                project_id=project.id, product_id=item.product_id,
                quantity_required=item.quantity,
            ))

    db.session.add(ProgressUpdate(
        project_id=project.id, stage=ProjectStatus.CREATED,
        title="Project created",
        description="Contract accepted. Equipment allocation is next.",
        progress_percent=ProjectStatus.CREATED.percent,
    ))
    return project


def advance_project(project, new_status, user_id, note=None):
    project.status = new_status
    project.progress_percent = new_status.percent

    if new_status == ProjectStatus.STARTED and not project.start_date:
        project.start_date = date.today()
    if new_status == ProjectStatus.COMPLETED:
        project.actual_completion_date = date.today()
        issue_warranties(project)

    db.session.add(ProgressUpdate(
        project_id=project.id, stage=new_status,
        title=new_status.label,
        description=note or f"Project moved to {new_status.label.lower()}.",
        progress_percent=new_status.percent,
        updated_by=user_id,
    ))
    Notification.send(
        project.customer.user_id,
        f"{project.project_code}: {new_status.label}",
        note or f"Your installation is now at {new_status.label.lower()}.",
        kind="project_progress",
    )
    return project


# ---------------------------------------------------------------------
# Stock
# ---------------------------------------------------------------------

def move_stock(product, quantity, txn_type, user_id=None, supplier_id=None,
               project_id=None, unit_price=None, notes=None, reference=None):
    """Every movement writes a ledger row AND updates the running total.

    Refusing to go negative here is deliberate — a silent negative stock
    level is much harder to spot later than a rejected allocation now.
    """
    if product.stock is None:
        product.stock = Inventory(product_id=product.id)
        db.session.add(product.stock)
        db.session.flush()

    stock = product.stock
    qty = float(quantity)

    if txn_type in (StockTxnType.PURCHASE, StockTxnType.RETURN):
        stock.quantity_available = float(stock.quantity_available) + qty
        if txn_type == StockTxnType.PURCHASE:
            from datetime import datetime, timezone
            stock.last_restocked_at = datetime.now(timezone.utc)
    elif txn_type in (StockTxnType.ALLOCATION, StockTxnType.DAMAGE):
        if float(stock.quantity_available) < qty:
            raise ValueError(
                f"Only {stock.quantity_available} {product.unit} of "
                f"{product.name} on hand — cannot move {qty}."
            )
        stock.quantity_available = float(stock.quantity_available) - qty
        if txn_type == StockTxnType.DAMAGE:
            stock.quantity_damaged = float(stock.quantity_damaged) + qty
    else:  # ADJUSTMENT — quantity is the new absolute level
        stock.quantity_available = qty

    db.session.add(StockTransaction(
        product_id=product.id, txn_type=txn_type,
        quantity=qty, unit_price=unit_price, supplier_id=supplier_id,
        project_id=project_id, reference_no=reference, notes=notes,
        performed_by=user_id,
    ))
    return stock


def allocate_project_equipment(project, user_id):
    """Reserve everything the project needs. All or nothing — a half
    allocated project is worse than one that hasn't started."""
    shortfalls = []
    for pe in project.equipment:
        needed = float(pe.quantity_required) - float(pe.quantity_allocated)
        if needed <= 0:
            continue
        available = pe.product.on_hand
        if available < needed:
            shortfalls.append(f"{pe.product.name}: need {needed}, have {available}")

    if shortfalls:
        raise ValueError("Not enough stock — " + "; ".join(shortfalls))

    for pe in project.equipment:
        needed = float(pe.quantity_required) - float(pe.quantity_allocated)
        if needed <= 0:
            continue
        move_stock(pe.product, needed, StockTxnType.ALLOCATION,
                   user_id=user_id, project_id=project.id,
                   reference=project.project_code,
                   notes=f"Allocated to {project.project_code}")
        pe.quantity_allocated = pe.quantity_required
        pe.is_reserved = True

    return project


# ---------------------------------------------------------------------
# Warranty
# ---------------------------------------------------------------------

DEFAULT_WARRANTIES = [
    ("Solar Panels", "product", 144),
    ("Inverter", "product", 60),
    ("Battery", "product", 36),
    ("Installation Work", "workmanship", 12),
]


def issue_warranties(project):
    """Created on completion, not on sale — the clock starts at handover."""
    if project.customer is None:
        return []
    existing = {w.component_name for w in
                Warranty.query.filter_by(project_id=project.id).all()}
    out = []
    for name, kind, months in DEFAULT_WARRANTIES:
        if name in existing:
            continue
        if name == "Battery" and project.system_type.value == "on_grid":
            continue  # on-grid systems ship without one
        w = Warranty(
            project_id=project.id, customer_id=project.customer_id,
            component_name=name, warranty_type=kind, duration_months=months,
            start_date=date.today(),
            expiry_date=date.today() + timedelta(days=months * 30),
            conditions="Covers manufacturing defects under normal use. "
                       "Physical damage and unauthorised modification are excluded.",
        )
        db.session.add(w)
        out.append(w)

    if out:
        Notification.send(
            project.customer.user_id, "Warranties active",
            f"{len(out)} warranties are now registered against {project.project_code}.",
            kind="warranty_issued",
        )
    return out
