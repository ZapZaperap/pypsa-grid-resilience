"""Editable study assumptions. Costs are in illustrative 2022 EUR."""

from dataclasses import dataclass
from math import sqrt

PRICE_BASIS = "illustrative 2022 EUR"
HOURS = (6, 12, 24, 48)
SCENARIOS = ("Baseline", "Redundancy", "Local solar", "Battery")
BUSES = {
    "Wind": ("West", 0, 1),
    "West hub": ("West", 1, 0),
    "East hub": ("East", 3, 0),
    "City": ("East", 4, 1),
    "Solar": ("East", 3, 2),
}
# Endpoints, MW rating, series reactance in ohms (all buses at 115 kV).
LINES = {
    "West feeder": ("Wind", "West hub", 150, 5),
    "Critical": ("West hub", "East hub", 110, 12),
    "City feeder": ("East hub", "City", 120, 4),
    "Solar feeder": ("Solar", "East hub", 60, 6),
    "Bypass": ("Wind", "City", 35, 18),
}
WIND_MW = 280
EXISTING_SOLAR_MW = 12
GAS_MW = 18
BATTERY_MW = 30
EFFICIENCY = sqrt(0.85)
GAS_COST = 85
BATTERY_DISPATCH_COST = 1
VOLL = 10_000
TOL = 1e-5


@dataclass(frozen=True)
class Assumptions:
    start_hour: int = 6
    initial_soc: float = 0.60
    battery_hours: float = 4
    solar_mw: float = 30
    solar_availability: float = 1


def investment(scenario: str, assumptions: Assumptions) -> float:
    """Incremental capital cost in million EUR."""
    return {
        "Baseline": 0.0,
        "Redundancy": 30.0,
        "Local solar": assumptions.solar_mw * 1.0,
        "Battery": BATTERY_MW * (0.4 + assumptions.battery_hours * 0.15),
    }[scenario]
