"""Member 3 domain: inventory, payments, warranty, maintenance."""
import enum
from decimal import Decimal

from sqlalchemy import Enum as SAEnum

from app.extensions import db
from app.models.types import BigInt
from app.models.user import utcnow


# ---------------------------------------------------------------- enums
class PaymentStatus(enum.Enum):
    PENDING = "pending"
    ADVANCE_PAID = "advance_paid"
    PARTIALLY_PAID = "partially_paid"
    FULLY_PAID = "fully_paid"
    VERIFICATION_REQUIRED = "verification_required"
    REFUNDED = "refunded"
    FAILED = "failed"

    @property
    def label(self):
        return self.value.replace("_", " ").title()


class PaymentMethod(enum.Enum):
    CASH = "cash"
    BANK_TRANSFER = "bank_transfer"
    CARD = "card"
    ONLINE_GATEWAY = "online_gateway"

    @property
    def label(self):
        return self.value.replace("_", " ").title()


class StockTxnType(enum.Enum):
    PURCHASE = "purchase"
    ALLOCATION = "allocation"
    RETURN = "return"
    DAMAGE = "damage"
    ADJUSTMENT = "adjustment"

    @property
    def label(self):
        return self.value.title()


class MaintenanceStatus(enum.Enum):
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    TECHNICIAN_ASSIGNED = "technician_assigned"
    VISIT_SCHEDULED = "visit_scheduled"
    REPAIR_IN_PROGRESS = "repair_in_progress"
    RESOLVED = "resolved"
    CANCELLED = "cancelled"

    @property
    def label(self):
        return self.value.replace("_", " ").title()


# ------------------------------------------------------------ inventory
class ProductCategory(db.Model):
    __tablename__ = "product_categories"

    id = db.Column(BigInt, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    products = db.relationship("Product", back_populates="category")

    def __repr__(self):
        return f"<ProductCategory {self.name}>"


class Supplier(db.Model):
    __tablename__ = "suppliers"

    id = db.Column(BigInt, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    contact_person = db.Column(db.String(120))
    email = db.Column(db.String(150))
    phone = db.Column(db.String(25))
    address = db.Column(db.Text)
    city = db.Column(db.String(100))
    outstanding_balance = db.Column(db.Numeric(14, 2), default=0, nullable=False)
    rating = db.Column(db.Numeric(3, 2))
    warranty_terms = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    products = db.relationship("Product", back_populates="supplier")

    def __repr__(self):
        return f"<Supplier {self.name}>"


class Product(db.Model):
    __tablename__ = "products"

    id = db.Column(BigInt, primary_key=True)
    category_id = db.Column(BigInt, db.ForeignKey("product_categories.id"), nullable=False)
    supplier_id = db.Column(BigInt, db.ForeignKey("suppliers.id"))
    name = db.Column(db.String(150), nullable=False)
    brand = db.Column(db.String(100))
    model = db.Column(db.String(100))
    sku = db.Column(db.String(60), unique=True)
    specification = db.Column(db.Text)
    wattage = db.Column(db.Integer)
    capacity_ah = db.Column(db.Numeric(8, 2))
    unit = db.Column(db.String(20), default="pcs")
    purchase_price = db.Column(db.Numeric(14, 2))
    selling_price = db.Column(db.Numeric(14, 2))
    warranty_months = db.Column(db.SmallInteger)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    category = db.relationship("ProductCategory", back_populates="products")
    supplier = db.relationship("Supplier", back_populates="products")
    stock = db.relationship("Inventory", back_populates="product",
                            uselist=False, cascade="all, delete-orphan")
    transactions = db.relationship("StockTransaction", back_populates="product")

    @property
    def on_hand(self):
        return float(self.stock.quantity_available) if self.stock else 0.0

    @property
    def is_low(self):
        if not self.stock:
            return False
        return float(self.stock.quantity_available) <= float(self.stock.minimum_stock_level)

    @property
    def margin(self):
        if self.purchase_price and self.selling_price:
            return float(self.selling_price) - float(self.purchase_price)
        return 0.0

    def __repr__(self):
        return f"<Product {self.name}>"


class Inventory(db.Model):
    __tablename__ = "inventory"

    id = db.Column(BigInt, primary_key=True)
    product_id = db.Column(BigInt, db.ForeignKey("products.id"), unique=True, nullable=False)
    warehouse_location = db.Column(db.String(120), default="Main Warehouse", nullable=False)
    quantity_available = db.Column(db.Numeric(12, 2), default=0, nullable=False)
    quantity_reserved = db.Column(db.Numeric(12, 2), default=0, nullable=False)
    quantity_damaged = db.Column(db.Numeric(12, 2), default=0, nullable=False)
    minimum_stock_level = db.Column(db.Numeric(12, 2), default=0, nullable=False)
    last_restocked_at = db.Column(db.DateTime(timezone=True))
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    product = db.relationship("Product", back_populates="stock")


class StockTransaction(db.Model):
    """Append-only ledger. Stock levels are the running total of these,
    so every movement stays auditable."""

    __tablename__ = "stock_transactions"

    id = db.Column(BigInt, primary_key=True)
    product_id = db.Column(BigInt, db.ForeignKey("products.id"), nullable=False, index=True)
    txn_type = db.Column(SAEnum(StockTxnType, name="stock_txn_type"), nullable=False)
    quantity = db.Column(db.Numeric(12, 2), nullable=False)
    unit_price = db.Column(db.Numeric(14, 2))
    supplier_id = db.Column(BigInt, db.ForeignKey("suppliers.id"))
    project_id = db.Column(BigInt, db.ForeignKey("installation_projects.id"))
    reference_no = db.Column(db.String(60))
    notes = db.Column(db.Text)
    performed_by = db.Column(BigInt, db.ForeignKey("users.id"))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    product = db.relationship("Product", back_populates="transactions")
    supplier = db.relationship("Supplier")
    performer = db.relationship("User")


# ------------------------------------------------------------- payments
class Payment(db.Model):
    __tablename__ = "payments"

    id = db.Column(BigInt, primary_key=True)
    payment_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    customer_id = db.Column(BigInt, db.ForeignKey("customers.id"), nullable=False, index=True)
    contract_id = db.Column(BigInt, db.ForeignKey("contracts.id"))
    project_id = db.Column(BigInt, db.ForeignKey("installation_projects.id"))
    total_amount = db.Column(db.Numeric(14, 2), nullable=False)
    amount_paid = db.Column(db.Numeric(14, 2), default=0, nullable=False)
    balance_due = db.Column(db.Numeric(14, 2), default=0, nullable=False)
    status = db.Column(SAEnum(PaymentStatus, name="payment_status"),
                       default=PaymentStatus.PENDING, nullable=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    customer = db.relationship("Customer")
    contract = db.relationship("Contract")
    project = db.relationship("InstallationProject")
    installments = db.relationship("PaymentInstallment", back_populates="payment",
                                   cascade="all, delete-orphan",
                                   order_by="PaymentInstallment.installment_no")

    def recalculate(self):
        """Derive totals from verified installments only.

        Unverified receipts don't count as paid — a customer uploading a
        bank slip isn't the same as finance confirming the money landed.
        """
        def dec(v):
            return Decimal(str(v)) if v is not None else Decimal("0")

        self.amount_paid = sum(
            (dec(i.paid_amount) for i in self.installments if i.is_verified),
            Decimal("0"),
        )
        self.balance_due = dec(self.total_amount) - dec(self.amount_paid)

        awaiting = any(
            i.paid_amount and not i.is_verified for i in self.installments
        )
        if self.amount_paid <= 0:
            self.status = (PaymentStatus.VERIFICATION_REQUIRED if awaiting
                           else PaymentStatus.PENDING)
        elif self.balance_due <= 0:
            self.status = PaymentStatus.FULLY_PAID
        elif self.installments and self.installments[0].is_verified and self.amount_paid > 0:
            self.status = (PaymentStatus.ADVANCE_PAID
                           if dec(self.amount_paid) == dec(self.installments[0].paid_amount)
                           else PaymentStatus.PARTIALLY_PAID)
        else:
            self.status = PaymentStatus.PARTIALLY_PAID
        return self.status

    @property
    def percent_paid(self):
        if not self.total_amount or float(self.total_amount) == 0:
            return 0
        return round(float(self.amount_paid) / float(self.total_amount) * 100)

    def __repr__(self):
        return f"<Payment {self.payment_number}>"


class PaymentInstallment(db.Model):
    __tablename__ = "payment_installments"
    __table_args__ = (db.UniqueConstraint("payment_id", "installment_no",
                                          name="uq_payment_installment"),)

    id = db.Column(BigInt, primary_key=True)
    payment_id = db.Column(BigInt, db.ForeignKey("payments.id"), nullable=False)
    installment_no = db.Column(db.SmallInteger, nullable=False)
    label = db.Column(db.String(80))
    due_amount = db.Column(db.Numeric(14, 2), nullable=False)
    paid_amount = db.Column(db.Numeric(14, 2), default=0, nullable=False)
    due_date = db.Column(db.Date)
    paid_at = db.Column(db.DateTime(timezone=True))
    method = db.Column(SAEnum(PaymentMethod, name="payment_method"))
    transaction_ref = db.Column(db.String(120))
    receipt_path = db.Column(db.String(255))
    is_verified = db.Column(db.Boolean, default=False, nullable=False)
    verified_by = db.Column(BigInt, db.ForeignKey("users.id"))
    verified_at = db.Column(db.DateTime(timezone=True))
    remarks = db.Column(db.Text)

    payment = db.relationship("Payment", back_populates="installments")
    verifier = db.relationship("User")


# ------------------------------------------------------------- warranty
class Warranty(db.Model):
    __tablename__ = "warranties"

    id = db.Column(BigInt, primary_key=True)
    project_id = db.Column(BigInt, db.ForeignKey("installation_projects.id"), nullable=False)
    customer_id = db.Column(BigInt, db.ForeignKey("customers.id"), nullable=False, index=True)
    product_id = db.Column(BigInt, db.ForeignKey("products.id"))
    component_name = db.Column(db.String(150), nullable=False)
    serial_number = db.Column(db.String(120))
    warranty_type = db.Column(db.String(80))
    duration_months = db.Column(db.SmallInteger, nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    expiry_date = db.Column(db.Date, nullable=False, index=True)
    conditions = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    project = db.relationship("InstallationProject")
    customer = db.relationship("Customer")
    product = db.relationship("Product")
    claims = db.relationship("WarrantyClaim", back_populates="warranty",
                             cascade="all, delete-orphan")

    @property
    def days_remaining(self):
        from datetime import date
        return (self.expiry_date - date.today()).days

    @property
    def is_expired(self):
        return self.days_remaining < 0

    def __repr__(self):
        return f"<Warranty {self.component_name}>"


class WarrantyClaim(db.Model):
    __tablename__ = "warranty_claims"

    id = db.Column(BigInt, primary_key=True)
    claim_number = db.Column(db.String(40), unique=True, nullable=False)
    warranty_id = db.Column(BigInt, db.ForeignKey("warranties.id"), nullable=False)
    customer_id = db.Column(BigInt, db.ForeignKey("customers.id"), nullable=False)
    issue_description = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(30), default="submitted", nullable=False)
    assigned_to = db.Column(BigInt, db.ForeignKey("staff.id"))
    resolution_notes = db.Column(db.Text)
    resolved_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    warranty = db.relationship("Warranty", back_populates="claims")
    customer = db.relationship("Customer")


# ---------------------------------------------------------- maintenance
class MaintenanceRequest(db.Model):
    __tablename__ = "maintenance_requests"

    id = db.Column(BigInt, primary_key=True)
    request_number = db.Column(db.String(40), unique=True, nullable=False)
    customer_id = db.Column(BigInt, db.ForeignKey("customers.id"), nullable=False, index=True)
    project_id = db.Column(BigInt, db.ForeignKey("installation_projects.id"))
    issue_type = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    priority = db.Column(db.String(20), default="normal")
    status = db.Column(SAEnum(MaintenanceStatus, name="maintenance_status"),
                       default=MaintenanceStatus.SUBMITTED, nullable=False, index=True)
    assigned_technician_id = db.Column(BigInt, db.ForeignKey("staff.id"))
    scheduled_date = db.Column(db.Date)
    is_warranty_covered = db.Column(db.Boolean, default=False, nullable=False)
    service_charge = db.Column(db.Numeric(12, 2), default=0)
    findings = db.Column(db.Text)
    work_performed = db.Column(db.Text)
    resolved_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    customer = db.relationship("Customer")
    project = db.relationship("InstallationProject")
    technician = db.relationship("Staff")

    def __repr__(self):
        return f"<MaintenanceRequest {self.request_number}>"


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(BigInt, primary_key=True)
    user_id = db.Column(BigInt, db.ForeignKey("users.id"), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(60))
    link_url = db.Column(db.String(255))
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    user = db.relationship("User")

    @staticmethod
    def send(user_id, title, message, link_url=None, kind=None):
        db.session.add(Notification(
            user_id=user_id, title=title, message=message,
            link_url=link_url, notification_type=kind,
        ))
