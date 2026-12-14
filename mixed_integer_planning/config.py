"""Level 2b policy definitions and sensitivity cases."""

from dataclasses import dataclass
from pathlib import Path

from continuous_planning.config import Case
from src.config import LINES
from uncertainty_planning.config import BYPASS_COST, EVENTS

ROOT = Path(__file__).resolve().parent
POLICIES = ("Always closed", "Normally open")
PILOT = tuple(EVENTS[i] for i in (0, 1, 5))


@dataclass(frozen=True)
class DesignCase(Case):
    tie_cost: float = BYPASS_COST
    tie_x: float = LINES["Bypass"][3]
    tie_mw: float = LINES["Bypass"][2]


REFERENCE = DesignCase()
CASES = (
    REFERENCE,
    *(DesignCase(name=f"Budget {budget}M", budget=budget) for budget in (30, 45, 70, 85)),
    DesignCase(name="Common-mode weight 20%", common_mode_weight=0.20),
    DesignCase(name="Common-mode weight 50%", common_mode_weight=0.50),
    DesignCase(name="Tie cost +25%", tie_cost=BYPASS_COST * 1.25),
    DesignCase(name="Solar cost +25%", solar_cost=1.25),
    DesignCase(name="Battery cost +25%", power_cost=0.5, energy_cost=0.1875),
    DesignCase(name="Tie reactance +50%", tie_x=LINES["Bypass"][3] * 1.5),
    DesignCase(name="Empty battery", initial_soc=0),
    DesignCase(name="30% initial charge", initial_soc=0.3),
)


def eligible(event, policy: str) -> bool:
    return "Bypass" not in event.failed and (
        policy == "Always closed" or bool({"Critical", "City feeder"} & set(event.failed))
    )
