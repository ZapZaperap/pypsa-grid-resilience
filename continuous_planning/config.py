"""Level 2a assumptions in MW, MWh, and millions of illustrative 2022 EUR."""

from dataclasses import dataclass
from pathlib import Path

from uncertainty_planning.config import BUDGET, EVENTS

ROOT = Path(__file__).resolve().parent
CAPACITIES = ("solar_mw", "battery_mw", "battery_mwh")
PRIMARY_TOL = 1e-6  # MWh allowed above the first-pass optimum
CHECK_TOL = 1e-5
OBJECTIVES = ("expected", "worst")
COMMON_MODE = next(event for event in EVENTS if "Bypass" in event.failed)


@dataclass(frozen=True)
class Case:
    name: str = "Reference"
    budget: float = BUDGET
    initial_soc: float = 0.6
    common_mode_weight: float = COMMON_MODE.weight
    solar_cost: float = 1.0
    power_cost: float = 0.4
    energy_cost: float = 0.15

    def weights(self) -> dict[str, float]:
        adjusted = {
            event.name: event.weight * (1 - self.common_mode_weight) / (1 - COMMON_MODE.weight)
            for event in EVENTS if event != COMMON_MODE
        }
        adjusted[COMMON_MODE.name] = self.common_mode_weight
        return adjusted


CASES = (
    Case(),
    *(Case(name=f"Budget {budget}M", budget=budget) for budget in (0, 15, 30, 45, 70, 85)),
    Case(name="Empty battery", initial_soc=0),
    Case(name="30% initial charge", initial_soc=0.3),
    Case(name="Common-mode weight 20%", common_mode_weight=0.2),
    Case(name="Common-mode weight 50%", common_mode_weight=0.5),
    Case(name="Solar cost +25%", solar_cost=1.25),
    Case(name="Battery cost +25%", power_cost=0.5, energy_cost=0.1875),
)
