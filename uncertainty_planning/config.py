"""Editable candidate investments and illustrative 24-hour events."""

from dataclasses import dataclass
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOURS = 24
BUDGET = 55.0
WIND_FRACTIONS = (0.30, 0.65)
BYPASS_COST = 30.0
FEEDER_MW = 40
FEEDER_COST = 10.0
SOLAR_BLOCK_MW = 15
SOLAR_BLOCK_COST = 15.0
BATTERY_SCALE = 0.5
BATTERY_COST = 15.0


@dataclass(frozen=True)
class Portfolio:
    bypass: bool = False
    uprate: bool = False
    solar_blocks: int = 0
    battery: bool = False

    @property
    def label(self) -> str:
        parts = []
        if self.bypass:
            parts.append("Tie")
        if self.uprate:
            parts.append("Feeder")
        if self.solar_blocks:
            parts.append(f"PV{self.solar_blocks * SOLAR_BLOCK_MW}")
        if self.battery:
            parts.append("Battery")
        return " + ".join(parts) or "None"

    @property
    def cost(self) -> float:
        return (self.bypass * BYPASS_COST + self.uprate * FEEDER_COST
                + self.solar_blocks * SOLAR_BLOCK_COST + self.battery * BATTERY_COST)


PORTFOLIOS = tuple(Portfolio(*parts) for parts in product((False, True), (False, True),
                                                          (0, 1, 2), (False, True)))


@dataclass(frozen=True)
class Event:
    name: str
    weight: float
    failed: tuple[str, ...] = ()
    wind: float = 1.0
    city_demand: float = 1.0
    feeder_rating: float = 1.0


EVENTS = (
    Event("Normal", 0.20),
    Event("Intertie trip", 0.25, ("Critical",)),
    Event("City feeder trip", 0.15, ("City feeder",)),
    Event("Low wind", 0.15, wind=0.45),
    Event("Intertie trip + low wind", 0.10, ("Critical",), wind=0.45),
    Event("Both interties fail", 0.05, ("Critical", "Bypass")),
    Event("Heat stress", 0.10, city_demand=1.20, feeder_rating=0.35),
)
