"""Unit tests for the solar calculation engine.

These need no database and no Flask app — the calculator is pure
functions, so `pytest tests/test_calculator.py` runs in under a second.

Run all tests:  pytest -v
"""
import pytest

from app.services import solar_calculator as calc


class TestDocumentExample:
    """The worked example from Section 5 of the project document:
    900 kWh/month -> 30 kWh/day -> 6 kW -> 7.2 kW -> 8 kW -> 15 panels.
    """

    def test_daily_consumption(self):
        assert calc.daily_consumption(900) == 30.0

    def test_required_capacity(self):
        assert calc.required_capacity(30, 5) == 6.0

    def test_adjusted_capacity(self):
        assert calc.adjusted_capacity(6, 1.20) == 7.2

    def test_rounds_to_standard_size(self):
        assert calc.round_to_standard_size(7.2) == 8

    def test_panel_count(self):
        exact, count = calc.panel_count(8000, 550)
        assert exact == 14.55
        assert count == 15

    def test_full_chain(self):
        result = calc.calculate_requirement(monthly_units_kwh=900)
        assert result.daily_consumption_kwh == 30.0
        assert result.required_capacity_kw == 6.0
        assert result.adjusted_capacity_kw == 7.2
        assert result.recommended_capacity_kw == 8
        assert result.estimated_panel_count == 15


class TestEdgeCases:
    def test_zero_consumption_returns_empty_result(self):
        result = calc.calculate_requirement(monthly_units_kwh=0)
        assert result.recommended_capacity_kw == 0
        assert "No consumption entered" in result.notes[0]

    def test_none_consumption_does_not_crash(self):
        assert calc.daily_consumption(None) == 0.0

    def test_zero_peak_sun_hours_raises(self):
        with pytest.raises(ValueError):
            calc.required_capacity(30, 0)

    def test_zero_panel_watts_raises(self):
        with pytest.raises(ValueError):
            calc.panel_count(8000, 0)

    def test_panels_always_round_up(self):
        """14.01 panels must become 15, never 14 — rounding down would
        under-deliver the capacity we sold."""
        _, count = calc.panel_count(7706, 550)  # 14.01
        assert count == 15

    def test_very_large_system_rounds_to_next_ten(self):
        assert calc.round_to_standard_size(137.0) == 140


class TestBattery:
    def test_no_backup_hours_means_no_battery(self):
        kwh, ah = calc.battery_capacity(3000, 0)
        assert kwh == 0.0
        assert ah == 0.0

    def test_battery_accounts_for_dod_and_efficiency(self):
        """3000W for 4h = 12 kWh raw, but at 80% DoD and 90% efficiency
        we need roughly 16.7 kWh installed."""
        kwh, ah = calc.battery_capacity(3000, 4)
        assert kwh == pytest.approx(16.67, abs=0.05)
        assert ah == pytest.approx(347.2, abs=1.0)

    def test_on_grid_note_when_no_backup(self):
        result = calc.calculate_requirement(
            monthly_units_kwh=600, backup_hours=0, system_type="on_grid"
        )
        assert any("no battery" in n.lower() for n in result.notes)


class TestConnectedLoad:
    def test_sums_appliance_wattage(self):
        rows = [
            {"watts": 80, "quantity": 6},      # fans      = 480
            {"watts": 15, "quantity": 12},     # lights    = 180
            {"watts": 1200, "quantity": 2},    # ACs       = 2400
        ]
        assert calc.connected_load(rows) == 3060

    def test_empty_list_is_zero(self):
        assert calc.connected_load([]) == 0
        assert calc.connected_load(None) == 0


class TestRoofArea:
    def test_flags_insufficient_roof(self):
        result = calc.calculate_requirement(
            monthly_units_kwh=1800, available_roof_area=200
        )
        assert result.roof_area_sufficient is False
        assert any("tight" in n.lower() for n in result.notes)

    def test_ample_roof_passes(self):
        result = calc.calculate_requirement(
            monthly_units_kwh=600, available_roof_area=5000
        )
        assert result.roof_area_sufficient is True
