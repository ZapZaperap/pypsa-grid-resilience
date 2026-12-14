"""Coupled MILP and independent native fixed-topology LP benchmarks."""

from time import perf_counter

import numpy as np

from continuous_planning.config import CAPACITIES, CHECK_TOL, PRIMARY_TOL
from continuous_planning.model import build, extract, fixed_network, planning_terms
from src.config import EFFICIENCY, LINES
from src.dispatch import require
from uncertainty_planning.config import Portfolio
from uncertainty_planning.run import network_for

from .config import eligible
from .physics import conditional_flows, validate_flows


def add_bypass(network, case):
    west, east, _, _ = LINES["Bypass"]
    network.add("Line", "Bypass", bus0=west, bus1=east, s_nom=case.tie_mw,
                x=case.tie_x, r=case.tie_x / 10)


def solve(case, policy, objective, events, *, fixed_build=None, fixed_capacities=None,
          force_build=None, clean_dispatch=True):
    """Use native fixed-topology KVL if fixed_build is supplied, otherwise use the MILP."""
    start = perf_counter()
    require(not (fixed_build is not None and force_build is not None), "Conflicting build modes")

    def original(event):
        network = network_for(Portfolio(), event, voll=1)
        if eligible(event, policy) and fixed_build != 0:
            add_bypass(network, case)
        return network

    network = build(events, original)
    model, shared, investment, ens = planning_terms(network, case, events)
    if fixed_build is None:
        binary = model.add_variables(binary=True, name="Build-bypass")
        if force_build is not None:
            model.add_constraints(binary == force_build, name="Forced-build")
        big_m = conditional_flows(network, model, binary)
    else:
        binary = fixed_build
        big_m = {}
    capital = investment + case.tie_cost * binary
    model.add_constraints(capital <= case.budget, name="Investment-budget")
    weights = {event.name: case.weights()[event.name] for event in events}
    total_weight = sum(weights.values())
    weights = {event: weight / total_weight for event, weight in weights.items()}
    expected = sum(weights[name] * expression for name, expression in ens.items())
    worst = model.add_variables(lower=0, name="Worst-ENS")
    for name, expression in ens.items():
        model.add_constraints(worst >= expression, name=f"Bound worst/{name}")
    primary = expected if objective == "expected" else worst
    stages = []

    def stage(name, expression):
        t0 = perf_counter()
        model.add_objective(expression, overwrite=True)
        status = network.optimize.solve_model(
            solver_name="highs", io_api="direct", threads=1, output_flag=False,
            primal_feasibility_tolerance=1e-8, dual_feasibility_tolerance=1e-8,
            mip_feasibility_tolerance=1e-8, mip_rel_gap=0, mip_abs_gap=1e-8,
        )
        require(status == ("ok", "optimal"), f"{case.name}/{policy}/{objective}/{name}: {status}")
        info = model.solver_model.getInfo()
        gap = float(info.mip_gap)
        if fixed_build is None:
            require(np.isfinite(gap) and gap <= 1e-7, f"Unexpected MILP gap: {gap}")
        stages.append(dict(stage=name, status=str(status[1]), value=float(model.objective.value),
                           gap=gap if np.isfinite(gap) else None,
                           nodes=int(info.mip_node_count) if fixed_build is None else None,
                           solver_seconds=float(model.solver_model.getRunTime()),
                           wall_seconds=perf_counter() - t0))
        return stages[-1]["value"]

    optimum = None
    if fixed_capacities is None:
        optimum = stage("ENS", primary)
        model.add_constraints(primary <= optimum + PRIMARY_TOL, name="Preserve-primary")
        stage("Capital", capital if fixed_build is None else investment)
        capacities = shared.solution.to_numpy().clip(min=0)
    else:
        capacities = np.asarray(fixed_capacities, dtype=float)
        if fixed_build is None:
            require(force_build in (0, 1), "Fixed capacities require a forced build status")
    model.add_constraints(shared == capacities, name="Selected-capacity")
    if fixed_build is not None:
        built = fixed_build
    elif fixed_capacities is not None:
        built = force_build
    else:
        value = float(binary.solution)
        built = round(value)
        require(built in (0, 1) and abs(built - value) <= CHECK_TOL, "Nonintegral build")
        model.add_constraints(binary == built, name="Selected-build")

    stage("Fixed ENS", sum(ens.values()))

    def load_shedding(event):
        p = network.generators_t.p
        return float(p[[f"{event.name}/Shed City", f"{event.name}/Shed West hub"]].sum().sum())

    minimum = {event.name: load_shedding(event) for event in events}
    if clean_dispatch:
        # Preserve event-level ENS; a total bound alone could shift ENS between blocks.
        for name, expression in ens.items():
            model.add_constraints(expression <= minimum[name] + PRIMARY_TOL,
                                  name=f"Preserve dispatch/{name}")
        links = model["Link-p"]
        charge = links.sel(name=[f"{event.name}/Charge" for event in events]).sum()
        discharge = links.sel(name=[f"{event.name}/Discharge" for event in events]).sum()
        stage("Throughput", charge + EFFICIENCY * discharge)
    if fixed_build is None:
        validate_flows(network, built)
    values, hourly = {}, []
    for event in events:
        active = bool(built and eligible(event, policy))
        fixed = fixed_network(event, capacities, case.initial_soc)
        if active:
            add_bypass(fixed, case)
        ens_value, data = extract(network, event, capacities, case.initial_soc, fixed=fixed)
        require(abs(ens_value - minimum[event.name]) <= CHECK_TOL, "Redispatch changed event ENS")
        if clean_dispatch:
            require(not ((data.charge_mw > CHECK_TOL) & (data.discharge_mw > CHECK_TOL)).any(),
                    "Unnecessary simultaneous battery operation")
        values[event.name] = ens_value
        hourly.append(data.assign(event=event.name, built=built, active=active,
                                  available="Bypass" not in event.failed))
    require(np.max(np.abs(model["Shared-capacity"].solution.to_numpy() - capacities)) <= CHECK_TOL,
            "Shared investment changed after redispatch")
    for event in events:
        prefix = f"{event.name}/"
        local = (
            network.generators.at[prefix + "Added solar", "p_nom_opt"],
            network.links.at[prefix + "Charge", "p_nom_opt"],
            EFFICIENCY * network.links.at[prefix + "Discharge", "p_nom_opt"],
            network.stores.at[prefix + "Battery", "e_nom_opt"],
            network.generators.at[prefix + "Initial inventory", "p_nom_opt"],
        )
        target = (*capacities[:2], capacities[1], capacities[2], case.initial_soc * capacities[2])
        require(np.allclose(local, target, atol=CHECK_TOL, rtol=0), f"Capacity mismatch: {event.name}")
    expected_value = sum(weights[name] * value for name, value in values.items())
    worst_value = max(values.values())
    cost = capacities @ [case.solar_cost, case.power_cost, case.energy_cost] + case.tie_cost * built
    require(cost <= case.budget + CHECK_TOL, "Budget exceeded")
    if optimum is not None:
        chosen = expected_value if objective == "expected" else worst_value
        require(abs(chosen - optimum) <= CHECK_TOL, "Primary objective changed after redispatch")
    summary = dict(
        built=built, **dict(zip(CAPACITIES, capacities)), cost_meur=float(cost),
        expected_ens_mwh=expected_value, worst_ens_mwh=worst_value,
        primary_mwh=optimum, worst_event=max(values, key=values.get),
        elapsed_seconds=perf_counter() - start,
    )
    return summary, values, hourly, stages, big_m
