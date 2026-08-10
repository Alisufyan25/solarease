"""Model registry.

Team note: this file is SHARED. Members 2 and 3 append their imports here
so Flask-Migrate can see every table. Do not reorder existing lines —
just add yours at the bottom of the relevant section.
"""
from app.models.enums import (
    UserRole,
    PropertyType,
    SystemType,
    ConnectionType,
    LeadStatus,
)
from app.models.user import Role, User, Customer, Staff, Address, utcnow
from app.models.property import (
    Property,
    EnergyRequirement,
    Appliance,
    CustomerAppliance,
)
from app.models.package import SolarSystemType, SolarPackage, PackageItem

# --- Operations: survey -> quotation -> contract -> installation --------
from app.models.operations import (
    SurveyStatus, QuotationStatus, ProjectStatus, CHECKLIST_ITEMS,
    SurveyRequest, SurveyReport, SurveyImage,
    Quotation, QuotationItem, QuotationComment, Contract,
    InstallationProject, ProjectStaff, ProjectEquipment,
    InstallationChecklist, ProgressUpdate,
)

# --- Resources: inventory, payments, warranty, maintenance --------------
from app.models.resources import (
    PaymentStatus, PaymentMethod, StockTxnType, MaintenanceStatus,
    ProductCategory, Supplier, Product, Inventory, StockTransaction,
    Payment, PaymentInstallment,
    Warranty, WarrantyClaim, MaintenanceRequest, Notification,
)

__all__ = [
    "UserRole",
    "PropertyType",
    "SystemType",
    "ConnectionType",
    "LeadStatus",
    "Role",
    "User",
    "Customer",
    "Staff",
    "Address",
    "Property",
    "EnergyRequirement",
    "Appliance",
    "CustomerAppliance",
    "SolarSystemType",
    "SolarPackage",
    "PackageItem",
    "utcnow",
    # operations
    "SurveyStatus", "QuotationStatus", "ProjectStatus", "CHECKLIST_ITEMS",
    "SurveyRequest", "SurveyReport", "SurveyImage",
    "Quotation", "QuotationItem", "QuotationComment", "Contract",
    "InstallationProject", "ProjectStaff", "ProjectEquipment",
    "InstallationChecklist", "ProgressUpdate",
    # resources
    "PaymentStatus", "PaymentMethod", "StockTxnType", "MaintenanceStatus",
    "ProductCategory", "Supplier", "Product", "Inventory", "StockTransaction",
    "Payment", "PaymentInstallment",
    "Warranty", "WarrantyClaim", "MaintenanceRequest", "Notification",
]
