from datetime import datetime, timezone

from flask_login import UserMixin
from sqlalchemy import Enum as SAEnum

from app.extensions import db, bcrypt, login_manager
from app.models.types import BigInt
from app.models.enums import UserRole, LeadStatus


def utcnow():
    return datetime.now(timezone.utc)


class Role(db.Model):
    __tablename__ = "roles"

    id = db.Column(BigInt, primary_key=True)
    name = db.Column(SAEnum(UserRole, name="user_role"), unique=True, nullable=False)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    users = db.relationship("User", back_populates="role", lazy="dynamic")

    def __repr__(self):
        return f"<Role {self.name.value}>"


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(BigInt, primary_key=True)
    role_id = db.Column(BigInt, db.ForeignKey("roles.id"), nullable=False)
    full_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(25))
    password_hash = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    email_verified = db.Column(db.Boolean, default=False, nullable=False)
    last_login_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    role = db.relationship("Role", back_populates="users")
    customer = db.relationship(
        "Customer",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
        foreign_keys="Customer.user_id",
    )
    staff = db.relationship(
        "Staff", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )

    # --- password helpers -------------------------------------------------
    def set_password(self, raw_password):
        self.password_hash = bcrypt.generate_password_hash(raw_password).decode("utf-8")

    def check_password(self, raw_password):
        return bcrypt.check_password_hash(self.password_hash, raw_password)

    # --- role helpers -----------------------------------------------------
    @property
    def role_name(self):
        return self.role.name if self.role else None

    def has_role(self, *role_names):
        """Accepts UserRole members or plain strings."""
        if not self.role:
            return False
        current = self.role.name.value
        wanted = {r.value if isinstance(r, UserRole) else str(r) for r in role_names}
        return current in wanted

    @property
    def is_admin(self):
        return self.has_role(UserRole.ADMIN)

    @property
    def is_customer(self):
        return self.has_role(UserRole.CUSTOMER)

    def __repr__(self):
        return f"<User {self.email}>"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


class Customer(db.Model):
    __tablename__ = "customers"

    id = db.Column(BigInt, primary_key=True)
    user_id = db.Column(
        BigInt, db.ForeignKey("users.id"), unique=True, nullable=False
    )
    cnic = db.Column(db.String(20))
    company_name = db.Column(db.String(150))
    lead_source = db.Column(db.String(50))
    lead_status = db.Column(
        SAEnum(LeadStatus, name="lead_status"),
        default=LeadStatus.NEW,
        nullable=False,
    )
    assigned_sales_rep_id = db.Column(BigInt, db.ForeignKey("users.id"))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    user = db.relationship("User", back_populates="customer", foreign_keys=[user_id])
    sales_rep = db.relationship("User", foreign_keys=[assigned_sales_rep_id])
    addresses = db.relationship(
        "Address", back_populates="customer", cascade="all, delete-orphan"
    )
    properties = db.relationship(
        "Property", back_populates="customer", cascade="all, delete-orphan"
    )
    energy_requirements = db.relationship(
        "EnergyRequirement",
        back_populates="customer",
        cascade="all, delete-orphan",
        order_by="desc(EnergyRequirement.created_at)",
    )

    @property
    def full_name(self):
        return self.user.full_name if self.user else ""

    @property
    def email(self):
        return self.user.email if self.user else ""

    @property
    def phone(self):
        return self.user.phone if self.user else ""

    @property
    def default_address(self):
        for a in self.addresses:
            if a.is_default:
                return a
        return self.addresses[0] if self.addresses else None

    @property
    def latest_requirement(self):
        return self.energy_requirements[0] if self.energy_requirements else None

    def __repr__(self):
        return f"<Customer {self.id} {self.full_name}>"


class Staff(db.Model):
    __tablename__ = "staff"

    id = db.Column(BigInt, primary_key=True)
    user_id = db.Column(
        BigInt, db.ForeignKey("users.id"), unique=True, nullable=False
    )
    employee_code = db.Column(db.String(30), unique=True)
    designation = db.Column(db.String(100))
    department = db.Column(db.String(100))
    specialization = db.Column(db.String(150))
    joining_date = db.Column(db.Date)
    is_available = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    user = db.relationship("User", back_populates="staff")

    @property
    def full_name(self):
        return self.user.full_name if self.user else ""

    def __repr__(self):
        return f"<Staff {self.employee_code}>"


class Address(db.Model):
    __tablename__ = "addresses"

    id = db.Column(BigInt, primary_key=True)
    customer_id = db.Column(
        BigInt, db.ForeignKey("customers.id"), nullable=False, index=True
    )
    label = db.Column(db.String(50))
    street = db.Column(db.String(255), nullable=False)
    area = db.Column(db.String(100))
    city = db.Column(db.String(100), nullable=False, index=True)
    province = db.Column(db.String(100))
    postal_code = db.Column(db.String(20))
    latitude = db.Column(db.Numeric(10, 7))
    longitude = db.Column(db.Numeric(10, 7))
    is_default = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    customer = db.relationship("Customer", back_populates="addresses")
    properties = db.relationship("Property", back_populates="address")

    @property
    def one_line(self):
        parts = [self.street, self.area, self.city, self.province]
        return ", ".join(p for p in parts if p)

    def __repr__(self):
        return f"<Address {self.one_line}>"
