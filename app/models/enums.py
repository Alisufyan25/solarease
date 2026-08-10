"""Enum types shared across the whole application.

Team note: this file is shared. If you add a value, tell the group —
adding to a PostgreSQL enum requires a migration (ALTER TYPE ... ADD VALUE).
"""
import enum


class UserRole(enum.Enum):
    CUSTOMER = "customer"
    SALES_REP = "sales_rep"
    ENGINEER = "engineer"
    TECHNICIAN = "technician"
    INVENTORY_MANAGER = "inventory_manager"
    FINANCE_OFFICER = "finance_officer"
    ADMIN = "admin"

    @property
    def label(self):
        return self.value.replace("_", " ").title()


class PropertyType(enum.Enum):
    RESIDENTIAL = "residential"
    COMMERCIAL = "commercial"
    AGRICULTURAL = "agricultural"
    INDUSTRIAL = "industrial"

    @property
    def label(self):
        return self.value.title()


class SystemType(enum.Enum):
    ON_GRID = "on_grid"
    OFF_GRID = "off_grid"
    HYBRID = "hybrid"

    @property
    def label(self):
        return self.value.replace("_", "-").title()


class ConnectionType(enum.Enum):
    SINGLE_PHASE = "single_phase"
    THREE_PHASE = "three_phase"

    @property
    def label(self):
        return self.value.replace("_", " ").title()


class LeadStatus(enum.Enum):
    NEW = "new"
    CONTACTED = "contacted"
    SURVEY_REQUESTED = "survey_requested"
    QUOTED = "quoted"
    WON = "won"
    LOST = "lost"

    @property
    def label(self):
        return self.value.replace("_", " ").title()
