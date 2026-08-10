from sqlalchemy import Enum as SAEnum

from app.extensions import db
from app.models.types import BigInt
from app.models.enums import SystemType, PropertyType
from app.models.user import utcnow


class SolarSystemType(db.Model):
    __tablename__ = "solar_system_types"

    id = db.Column(BigInt, primary_key=True)
    code = db.Column(SAEnum(SystemType, name="system_type"), unique=True, nullable=False)
    display_name = db.Column(db.String(80), nullable=False)
    description = db.Column(db.Text)
    requires_battery = db.Column(db.Boolean, default=False, nullable=False)
    grid_connected = db.Column(db.Boolean, default=True, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    packages = db.relationship("SolarPackage", back_populates="system_type")

    def __repr__(self):
        return f"<SolarSystemType {self.code.value}>"


class SolarPackage(db.Model):
    __tablename__ = "solar_packages"

    id = db.Column(BigInt, primary_key=True)
    system_type_id = db.Column(
        BigInt, db.ForeignKey("solar_system_types.id"), nullable=False
    )
    name = db.Column(db.String(150), nullable=False)
    capacity_kw = db.Column(db.Numeric(8, 2), nullable=False, index=True)
    suitable_for = db.Column(SAEnum(PropertyType, name="property_type"))
    description = db.Column(db.Text)
    panel_count = db.Column(db.Integer)
    panel_watts = db.Column(db.Integer)
    inverter_spec = db.Column(db.String(150))
    battery_spec = db.Column(db.String(150))
    structure_included = db.Column(db.Boolean, default=True, nullable=False)
    cables_included = db.Column(db.Boolean, default=True, nullable=False)
    installation_included = db.Column(db.Boolean, default=True, nullable=False)
    warranty_years = db.Column(db.SmallInteger)
    estimated_price = db.Column(db.Numeric(14, 2), nullable=False)
    image_path = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    system_type = db.relationship("SolarSystemType", back_populates="packages")
    items = db.relationship(
        "PackageItem", back_populates="package", cascade="all, delete-orphan"
    )

    @property
    def price_per_kw(self):
        if self.capacity_kw and float(self.capacity_kw) > 0:
            return float(self.estimated_price) / float(self.capacity_kw)
        return 0

    def __repr__(self):
        return f"<SolarPackage {self.name}>"


class PackageItem(db.Model):
    __tablename__ = "package_items"

    id = db.Column(BigInt, primary_key=True)
    package_id = db.Column(
        BigInt, db.ForeignKey("solar_packages.id"), nullable=False, index=True
    )
    product_id = db.Column(BigInt, db.ForeignKey("products.id"), nullable=True)
    item_name = db.Column(db.String(150), nullable=False)
    quantity = db.Column(db.Numeric(10, 2), nullable=False)
    unit = db.Column(db.String(20), default="pcs")
    notes = db.Column(db.Text)

    package = db.relationship("SolarPackage", back_populates="items")

    def __repr__(self):
        return f"<PackageItem {self.item_name}>"
