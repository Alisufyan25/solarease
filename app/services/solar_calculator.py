"""Rule-based solar sizing engine — Section 5 of the project document.

Pure functions, no database access, no Flask imports. That means you can
unit-test every formula without spinning up the app or seeding a database.

The route layer calls `calculate_requirement()` and writes the returned
dataclass onto the EnergyRequirement row.
"""
from dataclasses import dataclass, asdict, field
from decimal import Decimal
import math

# --- tunable defaults ---------------------------------------------------
DEFAULT_PEAK_SUN_HOURS = 5.0     # Pakistan average; 4.5–5.5 typical
DEFAULT_LOSS_FACTOR = 1.20       # 20% system loss (heat, wiring, inverter)
DEFAULT_PANEL_WATTS = 550
DEFAULT_DAYS_PER_MONTH = 30
SQFT_PER_PANEL = 25              # ~25 sq ft per 550W panel incl. spacing

# Battery sizing
BATTERY_VOLTAGE = 48
DEPTH_OF_DISCHARGE = 0.80        # don't drain lithium below 20%
BATTERY_EFFICIENCY = 0.90        # round-trip losses

# Sellable system sizes (kW) — we never quote 7.2 kW, we quote 8 kW
STANDARD_SYSTEM_SIZES = [1, 2, 3, 5, 6, 8, 10, 12, 15, 20, 25, 30, 50, 75, 100]


@dataclass
class SolarCalculationResult:
    daily_consumption_kwh: float = 0.0
    peak_sun_hours: float = DEFAULT_PEAK_SUN_HOURS
    required_capacity_kw: float = 0.0
    loss_factor: float = DEFAULT_LOSS_FACTOR
    adjusted_capacity_kw: float = 0.0
    recommended_capacity_kw: float = 0.0
    panel_watts: int = DEFAULT_PANEL_WATTS
    exact_panel_count: float = 0.0
    estimated_panel_count: int = 0
    connected_load_watts: int = 0
    estimated_battery_kwh: float = 0.0
    battery_ah_at_48v: float = 0.0
    required_roof_area_sqft: float = 0.0
    roof_area_sufficient: bool = True
    estimated_monthly_savings: float = 0.0
    notes: list = field(default_factory=list)

    def to_dict(self):
        return asdict(self)


# =======================================================================
# Individual formulas — each mirrors one block of Section 5
# =======================================================================

def daily_consumption(monthly_units_kwh, days=DEFAULT_DAYS_PER_MONTH):
    """Daily Consumption = Monthly Units / 30

    >>> daily_consumption(900)
    30.0
    """
    monthly = float(monthly_units_kwh or 0)
    if monthly <= 0:
        return 0.0
    return round(monthly / days, 2)


def required_capacity(daily_kwh, peak_sun_hours=DEFAULT_PEAK_SUN_HOURS):
    """Required Capacity = Daily Consumption / Peak Sun Hours

    >>> required_capacity(30, 5)
    6.0
    """
    # Deliberately NOT `peak_sun_hours or DEFAULT` — 0 is falsy, so that
    # form would silently swap a bad input for 5.0 and return a plausible
    # but wrong system size. A zero here is a data error worth surfacing.
    psh = DEFAULT_PEAK_SUN_HOURS if peak_sun_hours is None else float(peak_sun_hours)
    if psh <= 0:
        raise ValueError("Peak sun hours must be greater than zero.")
    return round(float(daily_kwh or 0) / psh, 2)


def adjusted_capacity(capacity_kw, loss_factor=DEFAULT_LOSS_FACTOR):
    """Adjusted Capacity = Required Capacity x 1.20

    >>> adjusted_capacity(6, 1.20)
    7.2
    """
    return round(float(capacity_kw or 0) * float(loss_factor), 2)


def round_to_standard_size(capacity_kw):
    """Round up to the nearest size we actually sell.

    7.2 kW -> 8 kW. Anything above the largest standard size rounds up
    to the next whole 10 kW.

    >>> round_to_standard_size(7.2)
    8
    """
    cap = float(capacity_kw or 0)
    for size in STANDARD_SYSTEM_SIZES:
        if cap <= size:
            return size
    return int(math.ceil(cap / 10.0) * 10)


def panel_count(system_watts, panel_watts=DEFAULT_PANEL_WATTS):
    """Number of Panels = System Watts / Panel Wattage, rounded UP.

    8000 / 550 = 14.54 -> 15 panels. Always ceil: 14 panels would
    under-deliver the sold capacity.

    >>> panel_count(8000, 550)
    (14.55, 15)
    """
    if panel_watts <= 0:
        raise ValueError("Panel wattage must be greater than zero.")
    exact = float(system_watts) / float(panel_watts)
    return round(exact, 2), int(math.ceil(exact))


def connected_load(appliance_rows):
    """Total simultaneous wattage from the customer's appliance list.

    `appliance_rows` is a list of dicts: {"watts": int, "quantity": int}
    """
    total = 0
    for row in appliance_rows or []:
        total += int(row.get("watts", 0)) * int(row.get("quantity", 0))
    return total


def battery_capacity(backup_load_watts, backup_hours,
                     dod=DEPTH_OF_DISCHARGE, efficiency=BATTERY_EFFICIENCY):
    """Battery Capacity = Backup Load x Backup Hours, adjusted for
    depth-of-discharge and round-trip efficiency.

    The document's base formula is load x hours; the DoD and efficiency
    factors are the "additional battery rules" it invites students to add.

    Returns (usable_kwh, amp_hours_at_48V).
    """
    watts = float(backup_load_watts or 0)
    hours = float(backup_hours or 0)
    if watts <= 0 or hours <= 0:
        return 0.0, 0.0

    raw_kwh = (watts * hours) / 1000.0
    usable_kwh = raw_kwh / (dod * efficiency)
    amp_hours = (usable_kwh * 1000.0) / BATTERY_VOLTAGE
    return round(usable_kwh, 2), round(amp_hours, 1)


def roof_area_needed(num_panels, sqft_per_panel=SQFT_PER_PANEL):
    return round(num_panels * sqft_per_panel, 2)


def estimated_savings(monthly_units_kwh, avg_monthly_bill, offset_ratio=0.85):
    """Rough monthly bill reduction. Solar rarely offsets 100% of a bill
    (fixed charges, night usage), so we assume 85%.
    """
    bill = float(avg_monthly_bill or 0)
    if bill <= 0:
        return 0.0
    return round(bill * offset_ratio, 2)


# =======================================================================
# Orchestrator — what the route actually calls
# =======================================================================

def calculate_requirement(
    monthly_units_kwh,
    peak_sun_hours=DEFAULT_PEAK_SUN_HOURS,
    loss_factor=DEFAULT_LOSS_FACTOR,
    panel_watts=DEFAULT_PANEL_WATTS,
    backup_hours=0,
    appliance_rows=None,
    available_roof_area=None,
    avg_monthly_bill=None,
    system_type=None,
):
    """Run the full Section 5 chain and return a result object.

    Every intermediate value is kept so the UI can show the working —
    students and customers both want to see *why* the answer is 8 kW.
    """
    peak_sun_hours = (
        DEFAULT_PEAK_SUN_HOURS if peak_sun_hours is None else peak_sun_hours
    )
    result = SolarCalculationResult(
        peak_sun_hours=float(peak_sun_hours),
        loss_factor=float(loss_factor),
        panel_watts=int(panel_watts),
    )

    # Step 1 — daily consumption
    result.daily_consumption_kwh = daily_consumption(monthly_units_kwh)
    if result.daily_consumption_kwh == 0:
        result.notes.append("No consumption entered, so no system size calculated.")
        return result

    # Step 2 — raw capacity
    result.required_capacity_kw = required_capacity(
        result.daily_consumption_kwh, peak_sun_hours
    )

    # Step 3 — apply loss factor
    result.adjusted_capacity_kw = adjusted_capacity(
        result.required_capacity_kw, loss_factor
    )

    # Step 4 — round to a size we sell
    result.recommended_capacity_kw = round_to_standard_size(
        result.adjusted_capacity_kw
    )
    result.notes.append(
        f"Calculated need is {result.adjusted_capacity_kw} kW, "
        f"rounded up to a standard {result.recommended_capacity_kw} kW system."
    )

    # Step 5 — panels
    system_watts = result.recommended_capacity_kw * 1000
    result.exact_panel_count, result.estimated_panel_count = panel_count(
        system_watts, panel_watts
    )

    # Step 6 — roof area check
    result.required_roof_area_sqft = roof_area_needed(result.estimated_panel_count)
    if available_roof_area:
        result.roof_area_sufficient = (
            float(available_roof_area) >= result.required_roof_area_sqft
        )
        if not result.roof_area_sufficient:
            result.notes.append(
                f"Roof area may be tight: about {result.required_roof_area_sqft} sq ft "
                f"needed, {float(available_roof_area):.0f} sq ft available. "
                "The site survey will confirm."
            )

    # Step 7 — connected load and battery
    result.connected_load_watts = connected_load(appliance_rows)
    if backup_hours and float(backup_hours) > 0:
        # Assume ~60% of connected load runs during a backup window
        backup_load = result.connected_load_watts * 0.6
        if backup_load <= 0:
            backup_load = result.recommended_capacity_kw * 1000 * 0.4
        result.estimated_battery_kwh, result.battery_ah_at_48v = battery_capacity(
            backup_load, backup_hours
        )
    elif system_type == "on_grid":
        result.notes.append("On-grid system selected, so no battery is included.")

    # Step 8 — savings
    result.estimated_monthly_savings = estimated_savings(
        monthly_units_kwh, avg_monthly_bill
    )

    return result


def apply_to_requirement(requirement, result):
    """Copy calculation output onto an EnergyRequirement model instance."""
    from datetime import datetime, timezone

    requirement.daily_consumption_kwh = Decimal(str(result.daily_consumption_kwh))
    requirement.peak_sun_hours = Decimal(str(result.peak_sun_hours))
    requirement.required_capacity_kw = Decimal(str(result.required_capacity_kw))
    requirement.loss_factor = Decimal(str(result.loss_factor))
    requirement.adjusted_capacity_kw = Decimal(str(result.adjusted_capacity_kw))
    requirement.recommended_capacity_kw = Decimal(str(result.recommended_capacity_kw))
    requirement.estimated_panel_count = result.estimated_panel_count
    requirement.estimated_battery_kwh = Decimal(str(result.estimated_battery_kwh))
    requirement.connected_load_watts = result.connected_load_watts
    requirement.required_roof_area_sqft = Decimal(
        str(result.required_roof_area_sqft)
    )
    requirement.roof_area_sufficient = result.roof_area_sufficient
    requirement.calculation_notes = "\n".join(result.notes)
    requirement.calculated_at = datetime.now(timezone.utc)
    return requirement


def recommend_packages(packages, recommended_kw, system_type=None, budget_max=None):
    """Rank packages against the calculated requirement.

    Scoring is deliberately simple and explainable — no ML, per the brief.
    Closest capacity wins; matching system type and fitting the budget
    each pull a package up the list.
    """
    scored = []
    for pkg in packages:
        cap = float(pkg.capacity_kw or 0)
        score = 100.0

        # Capacity distance is the dominant term
        diff = abs(cap - float(recommended_kw))
        score -= diff * 12
        if cap < float(recommended_kw):
            score -= 15  # undersized is worse than oversized

        if system_type and pkg.system_type and pkg.system_type.code.value == system_type:
            score += 25

        if budget_max and float(pkg.estimated_price) > float(budget_max):
            score -= 30

        scored.append((max(score, 0), pkg))

    scored.sort(key=lambda x: x[0], reverse=True)
    return scored
