"""Build and solve one deterministic-equivalent LP with seven operating blocks."""

import numpy as np
import pandas as pd
import pypsa

from src.config import EFFICIENCY
from src.dispatch import energy_not_served, hourly, require, validate
from uncertainty_planning.config import EVENTS, Portfolio
from uncertainty_planning.run import network_for

from .config import CAPACITIES, CHECK_TOL, PRIMARY_TOL, Case


def fixed_network(event, capacities, initial_soc):
    """Translate a planning result into the Level 1 StorageUnit representation."""
    solar, power, energy = capacities
    network = network_for(Portfolio(solar_blocks=1, battery=True), event, voll=1)
    network.generators.loc["Added solar", "p_nom"] = solar
    network.storage_units.loc["Battery", ["p_nom", "max_hours", "state_of_charge_initial",
                                         "marginal_cost"]] = (
        power, energy / power if power > 0 else 0, initial_soc * energy, 0,
    )
    network.generators.loc[network.generators.carrier != "unserved", "marginal_cost"] = 0
    return network


def build(events=EVENTS, event_network=None):
    network = pypsa.Network()
    network.add("Carrier", ["AC", "wind", "solar", "gas", "unserved", "battery"])
    for event in events:
        original = (network_for(Portfolio(), event, voll=1) if event_network is None
                    else event_network(event))
        if not len(network.buses):
            network.set_snapshots(original.snapshots)
        prefix = f"{event.name}/"
        for name, bus in original.buses.iterrows():
            network.add("Bus", prefix + name, v_nom=bus.v_nom, carrier=bus.carrier)
        for name, line in original.lines.iterrows():
            network.add("Line", prefix + name, bus0=prefix + line.bus0, bus1=prefix + line.bus1,
                        s_nom=line.s_nom, x=line.x, r=line.r)
        for name, load in original.loads.iterrows():
            network.add("Load", prefix + name, bus=prefix + load.bus,
                        p_set=original.loads_t.p_set[name])
        available = original.get_switchable_as_dense("Generator", "p_max_pu")
        for name, generator in original.generators.iterrows():
            network.add("Generator", prefix + name, bus=prefix + generator.bus,
                        carrier=generator.carrier, p_nom=generator.p_nom,
                        p_max_pu=available[name], marginal_cost=generator.carrier == "unserved")
        city, battery = prefix + "City", prefix + "Battery"
        network.add("Bus", battery, carrier="battery")
        network.add("Generator", prefix + "Added solar", bus=city, carrier="solar",
                    p_nom_extendable=True, p_max_pu=available["Existing solar"])
        network.add("Store", battery, bus=battery, carrier="battery", e_nom_extendable=True)
        network.add("Link", prefix + "Charge", bus0=city, bus1=battery, carrier="battery",
                    p_nom_extendable=True, efficiency=EFFICIENCY)
        network.add("Link", prefix + "Discharge", bus0=battery, bus1=city, carrier="battery",
                    p_nom_extendable=True, efficiency=EFFICIENCY)
        # Inject precisely the pre-event inventory into the storage bus in hour zero.
        first = pd.Series(0.0, index=network.snapshots)
        first.iloc[0] = 1
        network.add("Generator", prefix + "Initial inventory", bus=battery, carrier="battery",
                    p_nom_extendable=True, p_min_pu=first, p_max_pu=first)
    return network


def planning_terms(network, case: Case, events=EVENTS):
    model = network.optimize.create_model()
    shared = model.add_variables(lower=0, coords=[pd.Index(CAPACITIES, name="asset")],
                                 name="Shared-capacity")
    solar, power, energy = (shared.sel(asset=asset, drop=True) for asset in CAPACITIES)
    investment = case.solar_cost * solar + case.power_cost * power + case.energy_cost * energy
    ens = {}
    links = []
    for event in events:
        prefix = f"{event.name}/"
        copies = (
            (model["Generator-p_nom"].sel(name=prefix + "Added solar"), solar),
            (model["Link-p_nom"].sel(name=prefix + "Charge"), power),
            (EFFICIENCY * model["Link-p_nom"].sel(name=prefix + "Discharge"), power),
            (model["Store-e_nom"].sel(name=prefix + "Battery"), energy),
            (model["Generator-p_nom"].sel(name=prefix + "Initial inventory"),
             case.initial_soc * energy),
        )
        for i, (local, common) in enumerate(copies):
            name = f"Couple-{prefix}{i}"
            model.add_constraints(local == common, name=name)
            links.append((name, (solar, power, power, energy, energy)[i]))
        shed = model["Generator-p"].sel(name=[prefix + "Shed City", prefix + "Shed West hub"])
        # All seven copies inherit the same one-hour snapshot weights.
        ens[event.name] = shed.sum()
    labels = set(shared.labels.values.tolist())
    for name, capacity in links:
        # An empty battery gives the inventory link a zero coefficient on energy.
        if case.initial_soc == 0 and name.endswith("/4"):
            continue
        used = labels & set(model.constraints[name].vars.values.ravel())
        require(used == {int(capacity.labels)}, f"Incorrect shared capacity in {name}")
    return model, shared, investment, ens


def optimise(network, case: Case, objective: str, fixed=None):
    model, shared, investment, ens = planning_terms(network, case)
    model.add_constraints(investment <= case.budget, name="Investment-budget")
    if fixed is not None:
        model.add_constraints(shared == np.asarray(fixed), name="Fixed-investment")
    expected = sum(case.weights()[name] * expression for name, expression in ens.items())
    worst = model.add_variables(lower=0, name="Worst-ENS")
    for name, expression in ens.items():
        model.add_constraints(worst >= expression, name=f"Bound worst/{name}")
    primary = expected if objective == "expected" else worst

    def solve_stage(expression):
        model.add_objective(expression, overwrite=True)
        status = network.optimize.solve_model(
            solver_name="highs", io_api="direct", threads=1, log_to_console=False,
            primal_feasibility_tolerance=1e-8, dual_feasibility_tolerance=1e-8,
        )
        require(status == ("ok", "optimal"), f"{case.name}/{objective}: {status}")
        return float(model.objective.value)

    if fixed is None:
        optimum = solve_stage(primary)
        model.add_constraints(primary <= optimum + PRIMARY_TOL, name="Preserve-primary")
        solve_stage(investment)
        chosen = shared.solution.to_numpy().clip(min=0)
        model.add_constraints(shared == chosen, name="Selected-investment")
    else:
        optimum = None
        chosen = np.asarray(fixed)
    solve_stage(sum(ens.values()))
    for event in EVENTS:
        prefix = f"{event.name}/"
        actual = (
            network.generators.at[prefix + "Added solar", "p_nom_opt"],
            network.links.at[prefix + "Charge", "p_nom_opt"],
            EFFICIENCY * network.links.at[prefix + "Discharge", "p_nom_opt"],
            network.stores.at[prefix + "Battery", "e_nom_opt"],
            network.generators.at[prefix + "Initial inventory", "p_nom_opt"],
        )
        target = (chosen[0], chosen[1], chosen[1], chosen[2], case.initial_soc * chosen[2])
        require(np.allclose(actual, target, atol=CHECK_TOL, rtol=0),
                f"Capacity coupling violated: {event.name}")
    capacity_cost = float(chosen @ [case.solar_cost, case.power_cost, case.energy_cost])
    require(capacity_cost <= case.budget + CHECK_TOL, "Budget exceeded")
    return chosen, capacity_cost, optimum


def extract(network, event, capacities, initial_soc, fixed=None):
    """Check each solved block in the equivalent Level 1 representation."""
    if fixed is None:
        fixed = fixed_network(event, capacities, initial_soc)
    prefix = f"{event.name}/"
    for component, names, attributes in (
        ("generators", fixed.generators.index, ("p",)),
        ("lines", fixed.lines.index, ("p0", "p1")),
    ):
        source = getattr(network, f"{component}_t")
        target = getattr(fixed, f"{component}_t")
        for attribute in attributes:
            target[attribute] = source[attribute][prefix + names].set_axis(names, axis=1)
    charge = network.links_t.p0[prefix + "Charge"]
    discharge = -network.links_t.p1[prefix + "Discharge"]
    soc = network.stores_t.e[prefix + "Battery"]
    for attribute, series in (
        ("p_store", charge), ("p_dispatch", discharge), ("state_of_charge", soc),
    ):
        fixed.storage_units_t[attribute] = series.to_frame("Battery")
    require(all(prefix + name not in network.lines.index for name in event.failed),
            f"Failed line present: {event.name}")
    validate(fixed, outage="Critical" in event.failed)
    data = hourly(fixed)
    return energy_not_served(data), data
