from sqlalchemy import Enum as SAEnum

from app.extensions import db
from app.models.types import BigInt
from app.models.enums import PropertyType, SystemType, ConnectionType
from app.models.user import utcnow

# Alias the builtin — see the note inside EnergyRequirement
builtin_property = property


class Property(db.Model):
    __tablename__ = "properties"

    id = db.Column(BigInt, primary_key=True)
    customer_id = db.Column(
        BigInt, db.ForeignKey("customers.id"), nullable=False, index=True
    )
    address_id = db.Column(BigInt, db.ForeignKey("addresses.id"), nullable=False)
    property_name = db.Column(db.String(150))
    property_type = db.Column(
        SAEnum(PropertyType, name="property_type"), nullable=False
    )
    number_of_floors = db.Column(db.SmallInteger)
    roof_area_sqft = db.Column(db.Numeric(10, 2))
    roof_material = db.Column(db.String(80))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    customer = db.relationship("Customer", back_populates="properties")
    address = db.relationship("Address", back_populates="properties")
    energy_requirements = db.relationship(
        "EnergyRequirement", back_populates="property", cascade="all, delete-orphan"
    )

    @property
    def display_name(self):
        return self.property_name or f"{self.property_type.label} property"

    def __repr__(self):
        return f"<Property {self.id} {self.display_name}>"


class EnergyRequirement(db.Model):
    """Section 4 form inputs + Section 5 calculation outputs.

    Results are STORED, not recomputed on read — so a quotation built
    last week still shows the numbers it was actually based on, even if
    someone tunes the loss factor later.
    """

    __tablename__ = "energy_requirements"

    id = db.Column(BigInt, primary_key=True)
    customer_id = db.Column(
        BigInt, db.ForeignKey("customers.id"), nullable=False, index=True
    )
    property_id = db.Column(
        BigInt, db.ForeignKey("properties.id"), nullable=False
    )

    # --- customer inputs --------------------------------------------------
    monthly_units_kwh = db.Column(db.Numeric(10, 2), nullable=False)
    avg_monthly_bill = db.Column(db.Numeric(12, 2))
    available_roof_area = db.Column(db.Numeric(10, 2))
    required_backup_hours = db.Column(db.Numeric(5, 2))
    budget_min = db.Column(db.Numeric(14, 2))
    budget_max = db.Column(db.Numeric(14, 2))
    preferred_system_type = db.Column(SAEnum(SystemType, name="system_type"))
    connection_type = db.Column(SAEnum(ConnectionType, name="connection_type"))
    preferred_install_date = db.Column(db.Date)

    # --- calculation outputs ---------------------------------------------
    daily_consumption_kwh = db.Column(db.Numeric(10, 2))
    peak_sun_hours = db.Column(db.Numeric(4, 2), default=5.0)
    required_capacity_kw = db.Column(db.Numeric(8, 2))
    loss_factor = db.Column(db.Numeric(4, 2), default=1.20)
    adjusted_capacity_kw = db.Column(db.Numeric(8, 2))
    recommended_capacity_kw = db.Column(db.Numeric(8, 2))
    estimated_panel_count = db.Column(db.Integer)
    estimated_battery_kwh = db.Column(db.Numeric(8, 2))
    connected_load_watts = db.Column(db.Integer)
    required_roof_area_sqft = db.Column(db.Numeric(10, 2))
    roof_area_sufficient = db.Column(db.Boolean)
    calculation_notes = db.Column(db.Text)

    calculated_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    # NOTE: the relationship below is named `property`, which shadows
    # Python's built-in @property decorator for the rest of this class
    # body. So we alias it first — any @builtin_property methods must
    # use the alias, and they must be declared BEFORE the relationship.
    @builtin_property
    def is_calculated(self):
        return self.recommended_capacity_kw is not None

    customer = db.relationship("Customer", back_populates="energy_requirements")
    property = db.relationship("Property", back_populates="energy_requirements")
    appliances = db.relationship(
        "CustomerAppliance",
        back_populates="energy_requirement",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return f"<EnergyRequirement {self.id} {self.monthly_units_kwh} kWh/mo>"


class Appliance(db.Model):
    """Master list of appliance types with default wattage."""

    __tablename__ = "appliances"

    id = db.Column(BigInt, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    default_watts = db.Column(db.Integer, nullable=False)
    category = db.Column(db.String(50))
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    def __repr__(self):
        return f"<Appliance {self.name} {self.default_watts}W>"


class CustomerAppliance(db.Model):
    __tablename__ = "customer_appliances"
    __table_args__ = (
        db.UniqueConstraint(
            "energy_requirement_id", "appliance_id", name="uq_req_appliance"
        ),
    )

    id = db.Column(BigInt, primary_key=True)
    energy_requirement_id = db.Column(
        BigInt,
        db.ForeignKey("energy_requirements.id"),
        nullable=False,
        index=True,
    )
    appliance_id = db.Column(
        BigInt, db.ForeignKey("appliances.id"), nullable=False
    )
    quantity = db.Column(db.Integer, nullable=False)
    daily_usage_hours = db.Column(db.Numeric(4, 1), default=6.0)
    watts_override = db.Column(db.Integer)

    energy_requirement = db.relationship(
        "EnergyRequirement", back_populates="appliances"
    )
    appliance = db.relationship("Appliance")

    @property
    def effective_watts(self):
        return self.watts_override or self.appliance.default_watts

    @property
    def total_watts(self):
        return self.effective_watts * self.quantity

    def __repr__(self):
        return f"<CustomerAppliance {self.appliance_id} x{self.quantity}>"
