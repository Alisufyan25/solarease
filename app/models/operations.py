"""Member 2 domain: site survey → quotation → contract → installation."""
import enum
from decimal import Decimal

from sqlalchemy import Enum as SAEnum

from app.extensions import db
from app.models.types import BigInt
from app.models.enums import SystemType
from app.models.user import utcnow

# `property` is used as a relationship name below, which shadows the
# builtin inside those class bodies. See README 'gotchas'.
builtin_property = property


# ---------------------------------------------------------------- enums
class SurveyStatus(enum.Enum):
    REQUESTED = "requested"
    SCHEDULED = "scheduled"
    ENGINEER_ASSIGNED = "engineer_assigned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    REPORT_SUBMITTED = "report_submitted"
    CANCELLED = "cancelled"

    @property
    def label(self):
        return self.value.replace("_", " ").title()


class QuotationStatus(enum.Enum):
    DRAFT = "draft"
    SENT = "sent"
    UNDER_REVIEW = "under_review"
    CHANGES_REQUESTED = "changes_requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"

    @property
    def label(self):
        return self.value.replace("_", " ").title()


class ProjectStatus(enum.Enum):
    CREATED = "created"
    EQUIPMENT_RESERVED = "equipment_reserved"
    SCHEDULED = "scheduled"
    TEAM_ASSIGNED = "team_assigned"
    STARTED = "started"
    PANELS_INSTALLED = "panels_installed"
    INVERTER_INSTALLED = "inverter_installed"
    WIRING_COMPLETED = "wiring_completed"
    TESTING = "testing"
    HANDOVER = "handover"
    COMPLETED = "completed"
    ON_HOLD = "on_hold"
    CANCELLED = "cancelled"

    @property
    def label(self):
        return self.value.replace("_", " ").title()

    @property
    def percent(self):
        """Progress the customer sees. Ordered, so the bar only moves forward."""
        ladder = {
            "created": 5, "equipment_reserved": 15, "scheduled": 25,
            "team_assigned": 35, "started": 45, "panels_installed": 60,
            "inverter_installed": 72, "wiring_completed": 82,
            "testing": 90, "handover": 96, "completed": 100,
            "on_hold": 0, "cancelled": 0,
        }
        return ladder.get(self.value, 0)


# The 15-point checklist from Section 16
CHECKLIST_ITEMS = [
    "Roof structure checked", "Mounting structure installed",
    "Solar panels installed", "Panels properly aligned",
    "DC wiring completed", "Inverter installed", "Battery installed",
    "AC wiring completed", "Earthing completed", "Safety breakers installed",
    "Monitoring system configured", "System tested",
    "Customer training completed", "Site cleaned",
    "Customer signature received",
]


# ------------------------------------------------------------- surveys
class SurveyRequest(db.Model):
    __tablename__ = "survey_requests"

    id = db.Column(BigInt, primary_key=True)
    customer_id = db.Column(BigInt, db.ForeignKey("customers.id"), nullable=False, index=True)
    property_id = db.Column(BigInt, db.ForeignKey("properties.id"), nullable=False)
    energy_requirement_id = db.Column(BigInt, db.ForeignKey("energy_requirements.id"))
    preferred_date = db.Column(db.Date, nullable=False)
    preferred_time_slot = db.Column(db.String(50))
    contact_person = db.Column(db.String(120))
    contact_phone = db.Column(db.String(25))
    special_instructions = db.Column(db.Text)
    status = db.Column(SAEnum(SurveyStatus, name="survey_status"),
                       default=SurveyStatus.REQUESTED, nullable=False, index=True)
    assigned_engineer_id = db.Column(BigInt, db.ForeignKey("staff.id"))
    scheduled_date = db.Column(db.Date)
    scheduled_time = db.Column(db.String(20))
    assigned_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    @builtin_property
    def can_report(self):
        return self.status in (SurveyStatus.ENGINEER_ASSIGNED,
                               SurveyStatus.SCHEDULED, SurveyStatus.IN_PROGRESS)

    customer = db.relationship("Customer")
    property = db.relationship("Property")
    energy_requirement = db.relationship("EnergyRequirement")
    engineer = db.relationship("Staff")
    report = db.relationship("SurveyReport", back_populates="request",
                             uselist=False, cascade="all, delete-orphan")

    def __repr__(self):
        return f"<SurveyRequest {self.id} {self.status.value}>"


class SurveyReport(db.Model):
    __tablename__ = "survey_reports"

    id = db.Column(BigInt, primary_key=True)
    survey_request_id = db.Column(BigInt, db.ForeignKey("survey_requests.id"),
                                  unique=True, nullable=False)
    engineer_id = db.Column(BigInt, db.ForeignKey("staff.id"), nullable=False)
    roof_length_ft = db.Column(db.Numeric(8, 2))
    roof_width_ft = db.Column(db.Numeric(8, 2))
    usable_area_sqft = db.Column(db.Numeric(10, 2))
    roof_material = db.Column(db.String(80))
    roof_direction = db.Column(db.String(40))
    shading_conditions = db.Column(db.Text)
    distance_roof_to_inverter_ft = db.Column(db.Numeric(8, 2))
    meter_type = db.Column(db.String(80))
    earthing_available = db.Column(db.Boolean, default=False)
    recommended_capacity_kw = db.Column(db.Numeric(8, 2), nullable=False)
    recommended_system_type = db.Column(SAEnum(SystemType, name="system_type"))
    required_structure_type = db.Column(db.String(120))
    safety_requirements = db.Column(db.Text)
    installation_challenges = db.Column(db.Text)
    engineer_notes = db.Column(db.Text)
    is_feasible = db.Column(db.Boolean, default=True, nullable=False)
    submitted_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    request = db.relationship("SurveyRequest", back_populates="report")
    engineer = db.relationship("Staff")
    images = db.relationship("SurveyImage", back_populates="report",
                             cascade="all, delete-orphan")

    def __repr__(self):
        return f"<SurveyReport {self.id} {self.recommended_capacity_kw}kW>"


class SurveyImage(db.Model):
    __tablename__ = "survey_images"

    id = db.Column(BigInt, primary_key=True)
    survey_report_id = db.Column(BigInt, db.ForeignKey("survey_reports.id"), nullable=False)
    image_path = db.Column(db.String(255), nullable=False)
    image_type = db.Column(db.String(50))
    caption = db.Column(db.Text)
    uploaded_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    report = db.relationship("SurveyReport", back_populates="images")


# ---------------------------------------------------------- quotations
class Quotation(db.Model):
    __tablename__ = "quotations"

    id = db.Column(BigInt, primary_key=True)
    quotation_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    customer_id = db.Column(BigInt, db.ForeignKey("customers.id"), nullable=False, index=True)
    property_id = db.Column(BigInt, db.ForeignKey("properties.id"), nullable=False)
    survey_report_id = db.Column(BigInt, db.ForeignKey("survey_reports.id"))
    package_id = db.Column(BigInt, db.ForeignKey("solar_packages.id"))
    created_by = db.Column(BigInt, db.ForeignKey("users.id"), nullable=False)

    system_capacity_kw = db.Column(db.Numeric(8, 2), nullable=False)
    system_type = db.Column(SAEnum(SystemType, name="system_type"), nullable=False)

    equipment_cost = db.Column(db.Numeric(14, 2), default=0, nullable=False)
    installation_charges = db.Column(db.Numeric(14, 2), default=0, nullable=False)
    transportation_charges = db.Column(db.Numeric(14, 2), default=0, nullable=False)
    tax_amount = db.Column(db.Numeric(14, 2), default=0, nullable=False)
    discount_amount = db.Column(db.Numeric(14, 2), default=0, nullable=False)
    subtotal = db.Column(db.Numeric(14, 2), default=0, nullable=False)
    final_amount = db.Column(db.Numeric(14, 2), default=0, nullable=False)

    payment_terms = db.Column(db.Text)
    warranty_terms = db.Column(db.Text)
    validity_days = db.Column(db.Integer, default=15)
    expiry_date = db.Column(db.Date)
    status = db.Column(SAEnum(QuotationStatus, name="quotation_status"),
                       default=QuotationStatus.DRAFT, nullable=False, index=True)
    pdf_path = db.Column(db.String(255))
    sent_at = db.Column(db.DateTime(timezone=True))
    responded_at = db.Column(db.DateTime(timezone=True))
    rejection_reason = db.Column(db.Text)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    customer = db.relationship("Customer")
    property = db.relationship("Property")
    survey_report = db.relationship("SurveyReport")
    package = db.relationship("SolarPackage")
    author = db.relationship("User")
    items = db.relationship("QuotationItem", back_populates="quotation",
                            cascade="all, delete-orphan",
                            order_by="QuotationItem.sort_order")
    comments = db.relationship("QuotationComment", back_populates="quotation",
                               cascade="all, delete-orphan",
                               order_by="QuotationComment.created_at")
    contract = db.relationship("Contract", back_populates="quotation",
                               uselist=False, cascade="all, delete-orphan")

    def recalculate(self):
        """Totals are derived from line items — never typed by hand.

        Everything is coerced to Decimal first. Form input arrives as
        float and the columns hand back Decimal, and mixing the two
        raises TypeError — so normalise rather than hope.
        """
        def dec(v):
            return Decimal(str(v)) if v is not None else Decimal("0")

        self.equipment_cost = sum((dec(i.line_total) for i in self.items),
                                  Decimal("0"))
        self.subtotal = (dec(self.equipment_cost) + dec(self.installation_charges)
                         + dec(self.transportation_charges))
        self.final_amount = (dec(self.subtotal) + dec(self.tax_amount)
                             - dec(self.discount_amount))
        return self.final_amount

    @builtin_property
    def is_editable(self):
        return self.status in (QuotationStatus.DRAFT, QuotationStatus.CHANGES_REQUESTED)

    def __repr__(self):
        return f"<Quotation {self.quotation_number}>"


class QuotationItem(db.Model):
    __tablename__ = "quotation_items"

    id = db.Column(BigInt, primary_key=True)
    quotation_id = db.Column(BigInt, db.ForeignKey("quotations.id"), nullable=False, index=True)
    product_id = db.Column(BigInt, db.ForeignKey("products.id"))
    item_name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    quantity = db.Column(db.Numeric(10, 2), nullable=False)
    unit = db.Column(db.String(20), default="pcs")
    unit_price = db.Column(db.Numeric(14, 2), nullable=False)
    line_total = db.Column(db.Numeric(14, 2), nullable=False)
    sort_order = db.Column(db.SmallInteger, default=0)

    quotation = db.relationship("Quotation", back_populates="items")
    product = db.relationship("Product")


class QuotationComment(db.Model):
    __tablename__ = "quotation_comments"

    id = db.Column(BigInt, primary_key=True)
    quotation_id = db.Column(BigInt, db.ForeignKey("quotations.id"), nullable=False)
    user_id = db.Column(BigInt, db.ForeignKey("users.id"), nullable=False)
    comment = db.Column(db.Text, nullable=False)
    is_internal = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    quotation = db.relationship("Quotation", back_populates="comments")
    user = db.relationship("User")


class Contract(db.Model):
    __tablename__ = "contracts"

    id = db.Column(BigInt, primary_key=True)
    contract_number = db.Column(db.String(40), unique=True, nullable=False)
    quotation_id = db.Column(BigInt, db.ForeignKey("quotations.id"), unique=True, nullable=False)
    customer_id = db.Column(BigInt, db.ForeignKey("customers.id"), nullable=False)
    project_scope = db.Column(db.Text)
    installation_timeline = db.Column(db.Text)
    payment_schedule = db.Column(db.Text)
    warranty_conditions = db.Column(db.Text)
    cancellation_policy = db.Column(db.Text)
    total_amount = db.Column(db.Numeric(14, 2), nullable=False)
    is_accepted = db.Column(db.Boolean, default=False, nullable=False)
    accepted_at = db.Column(db.DateTime(timezone=True))
    accepted_ip = db.Column(db.String(45))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    quotation = db.relationship("Quotation", back_populates="contract")
    customer = db.relationship("Customer")


# -------------------------------------------------------- installation
class InstallationProject(db.Model):
    __tablename__ = "installation_projects"

    id = db.Column(BigInt, primary_key=True)
    project_code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    customer_id = db.Column(BigInt, db.ForeignKey("customers.id"), nullable=False, index=True)
    property_id = db.Column(BigInt, db.ForeignKey("properties.id"), nullable=False)
    contract_id = db.Column(BigInt, db.ForeignKey("contracts.id"))
    quotation_id = db.Column(BigInt, db.ForeignKey("quotations.id"))
    lead_engineer_id = db.Column(BigInt, db.ForeignKey("staff.id"))
    system_capacity_kw = db.Column(db.Numeric(8, 2), nullable=False)
    system_type = db.Column(SAEnum(SystemType, name="system_type"), nullable=False)
    status = db.Column(SAEnum(ProjectStatus, name="project_status"),
                       default=ProjectStatus.CREATED, nullable=False, index=True)
    progress_percent = db.Column(db.SmallInteger, default=5, nullable=False)
    start_date = db.Column(db.Date)
    expected_completion_date = db.Column(db.Date)
    actual_completion_date = db.Column(db.Date)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    customer = db.relationship("Customer")
    property = db.relationship("Property")
    contract = db.relationship("Contract")
    quotation = db.relationship("Quotation")
    lead_engineer = db.relationship("Staff")
    crew = db.relationship("ProjectStaff", back_populates="project",
                           cascade="all, delete-orphan")
    equipment = db.relationship("ProjectEquipment", back_populates="project",
                                cascade="all, delete-orphan")
    checklist = db.relationship("InstallationChecklist", back_populates="project",
                                cascade="all, delete-orphan",
                                order_by="InstallationChecklist.sort_order")
    updates = db.relationship("ProgressUpdate", back_populates="project",
                              cascade="all, delete-orphan",
                              order_by="desc(ProgressUpdate.created_at)")

    @builtin_property
    def checklist_done(self):
        return sum(1 for c in self.checklist if c.is_checked)

    @builtin_property
    def checklist_total(self):
        return len(self.checklist)

    def __repr__(self):
        return f"<InstallationProject {self.project_code}>"


class ProjectStaff(db.Model):
    __tablename__ = "project_staff"
    __table_args__ = (db.UniqueConstraint("project_id", "staff_id", name="uq_project_staff"),)

    id = db.Column(BigInt, primary_key=True)
    project_id = db.Column(BigInt, db.ForeignKey("installation_projects.id"), nullable=False)
    staff_id = db.Column(BigInt, db.ForeignKey("staff.id"), nullable=False)
    role_on_project = db.Column(db.String(80))
    assigned_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    project = db.relationship("InstallationProject", back_populates="crew")
    staff = db.relationship("Staff")


class ProjectEquipment(db.Model):
    __tablename__ = "project_equipment"

    id = db.Column(BigInt, primary_key=True)
    project_id = db.Column(BigInt, db.ForeignKey("installation_projects.id"), nullable=False)
    product_id = db.Column(BigInt, db.ForeignKey("products.id"), nullable=False)
    quantity_required = db.Column(db.Numeric(10, 2), nullable=False)
    quantity_allocated = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    is_reserved = db.Column(db.Boolean, default=False, nullable=False)
    allocated_at = db.Column(db.DateTime(timezone=True))

    project = db.relationship("InstallationProject", back_populates="equipment")
    product = db.relationship("Product")


class InstallationChecklist(db.Model):
    __tablename__ = "installation_checklists"

    id = db.Column(BigInt, primary_key=True)
    project_id = db.Column(BigInt, db.ForeignKey("installation_projects.id"), nullable=False)
    item_name = db.Column(db.String(150), nullable=False)
    is_checked = db.Column(db.Boolean, default=False, nullable=False)
    checked_by = db.Column(BigInt, db.ForeignKey("staff.id"))
    checked_at = db.Column(db.DateTime(timezone=True))
    remarks = db.Column(db.Text)
    sort_order = db.Column(db.SmallInteger, default=0)

    project = db.relationship("InstallationProject", back_populates="checklist")


class ProgressUpdate(db.Model):
    __tablename__ = "progress_updates"

    id = db.Column(BigInt, primary_key=True)
    project_id = db.Column(BigInt, db.ForeignKey("installation_projects.id"), nullable=False)
    stage = db.Column(SAEnum(ProjectStatus, name="project_status"), nullable=False)
    title = db.Column(db.String(150))
    description = db.Column(db.Text)
    progress_percent = db.Column(db.SmallInteger)
    image_path = db.Column(db.String(255))
    updated_by = db.Column(BigInt, db.ForeignKey("users.id"))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    project = db.relationship("InstallationProject", back_populates="updates")
    author = db.relationship("User")
