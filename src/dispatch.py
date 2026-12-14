"""Solve, verify and extract hourly dispatch in physical units."""

import numpy as np
import pandas as pd
import pypsa

from . import config as c


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def solve(network: pypsa.Network) -> None:
    status, termination = network.optimize(
        solver_name="highs", log_to_console=False, threads=1,
        primal_feasibility_tolerance=1e-8, dual_feasibility_tolerance=1e-8,
    )
    require((status, termination) == ("ok", "optimal"), f"{status}: {termination}")


def validate(network: pypsa.Network, *, outage: bool) -> None:
    n = network
    tol = c.TOL
    dispatch = n.generators_t.p
    available = n.get_switchable_as_dense("Generator", "p_max_pu") * n.generators.p_nom
    require((dispatch >= -tol).all().all(), "Negative generation or shedding")
    require((dispatch <= available + tol).all().all(), "Generation or shedding limit")
    flow = n.lines_t.p0
    require((flow.abs() <= n.lines.s_nom + tol).all().all(), "Line rating exceeded")
    require(np.max(np.abs(flow + n.lines_t.p1)) <= tol, "Nonzero line losses")
    if outage:
        require("Critical" not in n.lines.index, "Critical line remains in topology")

    balances = pd.DataFrame(0.0, index=n.snapshots, columns=n.buses.index)
    for name, bus in n.generators.bus.items():
        balances[bus] += dispatch[name]
    for name, bus in n.loads.bus.items():
        demand = n.loads_t.p_set[name]
        balances[bus] -= demand
        require((dispatch[f"Shed {bus}"] <= demand + tol).all(), "Shedding exceeds load")
    incidence = pd.DataFrame(0.0, index=n.lines.index, columns=n.buses.index)
    for name, line in n.lines.iterrows():
        balances[line.bus0] -= flow[name]
        balances[line.bus1] -= n.lines_t.p1[name]
        incidence.loc[name, line.bus0] = 1
        incidence.loc[name, line.bus1] = -1
    angle_drop = (flow * n.lines.x / 115**2).to_numpy().T
    angles = np.linalg.lstsq(incidence.to_numpy(), angle_drop, rcond=None)[0]
    require(np.max(np.abs(incidence.to_numpy() @ angles - angle_drop)) <= tol, "KVL")
    for name, unit in n.storage_units.iterrows():
        charge = n.storage_units_t.p_store[name]
        discharge = n.storage_units_t.p_dispatch[name]
        soc = n.storage_units_t.state_of_charge[name]
        balances[unit.bus] += discharge - charge
        for power in (charge, discharge):
            require(power.between(-tol, unit.p_nom + tol).all(), "Battery power limit")
        require(soc.between(-tol, unit.p_nom * unit.max_hours + tol).all(), "SOC limit")
        previous = soc.shift(fill_value=unit.state_of_charge_initial)
        expected = previous + charge * unit.efficiency_store - discharge / unit.efficiency_dispatch
        require((soc - expected).abs().max() <= tol, "Battery energy balance")
    require(np.max(np.abs(balances)) <= tol, "Nodal power balance")


def hourly(network: pypsa.Network) -> pd.DataFrame:
    n = network
    data = pd.DataFrame(index=n.snapshots)
    data["hour"] = np.arange(len(data))
    data["dt_h"] = n.snapshot_weightings.objective
    for name in n.loads.index:
        data[f"demand_{name}_mw"] = n.loads_t.p_set[name]
    for name in ("Wind", "Existing solar", "Added solar", "Gas", "Shed West hub", "Shed City"):
        data[f"generator_{name}_mw"] = n.generators_t.p.get(name, 0.0)
    for name in c.LINES:
        data[f"flow_{name}_mw"] = n.lines_t.p0.get(name, 0.0)
    for label, attribute in (
        ("charge_mw", "p_store"), ("discharge_mw", "p_dispatch"), ("soc_mwh", "state_of_charge")
    ):
        data[label] = n.storage_units_t[attribute].get("Battery", 0.0)
    data["initial_soc_mwh"] = (
        n.storage_units.at["Battery", "state_of_charge_initial"]
        if "Battery" in n.storage_units.index else 0.0
    )
    return data


def energy_not_served(data: pd.DataFrame) -> float:
    shedding = data["generator_Shed West hub_mw"] + data["generator_Shed City_mw"]
    return float((shedding * data.dt_h).sum())
