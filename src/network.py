"""Build a fixed-capacity PyPSA network for a specified topology."""

import numpy as np
import pandas as pd
import pypsa

from . import config as c


def profiles(hours: int, start_hour: int) -> pd.DataFrame:
    """Produce nested deterministic hourly profiles for a common start."""
    snapshots = pd.date_range("2025-01-01", periods=hours, freq="h")
    snapshots += pd.Timedelta(hours=start_hour)
    elapsed = np.arange(hours) + start_hour
    clock = elapsed % 24
    return pd.DataFrame(
        {
            "west_load": 13 + 2 * np.cos(2 * np.pi * (clock - 17) / 24),
            "city_load": 72 + 9 * np.cos(2 * np.pi * (clock - 18) / 24)
            + 5 * np.exp(-((clock - 8) / 3) ** 2),
            "wind": 0.48 + 0.14 * np.sin(2 * np.pi * elapsed / 36)
            + 0.06 * np.cos(2 * np.pi * elapsed / 15),
            "solar": 0.9 * np.maximum(0, np.sin(np.pi * (clock - 6) / 12))
            * np.where((elapsed // 24) % 2 == 0, 1.0, 0.7),
        },
        index=snapshots,
    )


def build_network(
    scenario: str, hours: int, assumptions: c.Assumptions, *, outage: bool = True
) -> pypsa.Network:
    data = profiles(hours, assumptions.start_hour)
    network = pypsa.Network()
    network.set_snapshots(data.index)
    for carrier in ("AC", "wind", "solar", "gas", "unserved", "battery"):
        network.add("Carrier", carrier)
    for bus, (_, x, y) in c.BUSES.items():
        network.add("Bus", bus, v_nom=115, x=x, y=y, carrier="AC")
    for name, (bus0, bus1, rating, reactance) in c.LINES.items():
        if (name == "Critical" and outage) or (
            name == "Bypass" and scenario != "Redundancy"
        ):
            continue
        network.add(
            "Line", name, bus0=bus0, bus1=bus1, x=reactance,
            r=reactance / 10, s_nom=rating,
        )
    for bus, demand in (("West hub", data.west_load), ("City", data.city_load)):
        network.add("Load", bus, bus=bus, p_set=demand)
        network.add(
            "Generator", f"Shed {bus}", bus=bus, carrier="unserved",
            p_nom=demand.max(), p_max_pu=demand / demand.max(), marginal_cost=c.VOLL,
        )
    solar = (data.solar * assumptions.solar_availability).clip(upper=1)
    network.add(
        "Generator", "Wind", bus="Wind", carrier="wind", p_nom=c.WIND_MW,
        p_max_pu=data.wind,
    )
    network.add(
        "Generator", "Existing solar", bus="Solar", carrier="solar",
        p_nom=c.EXISTING_SOLAR_MW, p_max_pu=solar,
    )
    network.add(
        "Generator", "Gas", bus="City", carrier="gas", p_nom=c.GAS_MW,
        marginal_cost=c.GAS_COST,
    )
    if scenario == "Local solar":
        network.add(
            "Generator", "Added solar", bus="Solar", carrier="solar",
            p_nom=assumptions.solar_mw, p_max_pu=solar,
        )
    if scenario == "Battery":
        network.add(
            "StorageUnit", "Battery", bus="City", carrier="battery",
            p_nom=c.BATTERY_MW, max_hours=assumptions.battery_hours,
            efficiency_store=c.EFFICIENCY, efficiency_dispatch=c.EFFICIENCY,
            state_of_charge_initial=(
                assumptions.initial_soc * assumptions.battery_hours * c.BATTERY_MW
            ),
            cyclic_state_of_charge=False, standing_loss=0,
            marginal_cost=c.BATTERY_DISPATCH_COST,
        )
    return network
