"""Run the planning study and write numerical results and sensitivity tables."""

import argparse
import json
import logging
import platform
from dataclasses import asdict, replace
from importlib.metadata import distributions
from pathlib import Path

import highspy
import pandas as pd
import pypsa

from src import config as base
from src.dispatch import energy_not_served, hourly, require, solve, validate
from src.network import build_network

from . import config as c
from .planning import METRICS, evaluate, select


def network_for(portfolio: c.Portfolio, event: c.Event, voll: float = base.VOLL) -> pypsa.Network:
    network = build_network(
        "Battery" if portfolio.battery else "Baseline", c.HOURS, base.Assumptions(),
        outage=False,
    )
    if portfolio.battery:
        for attribute in ("p_nom", "state_of_charge_initial"):
            network.storage_units.loc["Battery", attribute] *= c.BATTERY_SCALE
    if portfolio.solar_blocks:
        network.add("Generator", "Added solar", bus="City", carrier="solar",
                    p_nom=portfolio.solar_blocks * c.SOLAR_BLOCK_MW,
                    p_max_pu=network.generators_t.p_max_pu["Existing solar"])
    if portfolio.bypass:
        bus0, bus1, rating, x = base.LINES["Bypass"]
        network.add("Line", "Bypass", bus0=bus0, bus1=bus1, s_nom=rating, x=x, r=x / 10)
    if portfolio.uprate:
        network.lines.loc["City feeder", "s_nom"] += c.FEEDER_MW
    network.lines.loc["City feeder", "s_nom"] *= event.feeder_rating
    for line in event.failed:
        if line in network.lines.index:
            network.remove("Line", line)
    network.generators_t.p_max_pu["Wind"] *= event.wind
    load = network.loads_t.p_set["City"] * event.city_demand
    network.loads_t.p_set["City"] = load
    network.generators.loc["Shed City", "p_nom"] = load.max()
    network.generators_t.p_max_pu["Shed City"] = load / load.max()
    network.generators.loc[["Shed City", "Shed West hub"], "marginal_cost"] = voll
    return network


def dispatch(portfolio: c.Portfolio, event: c.Event, voll: float = base.VOLL):
    network = network_for(portfolio, event, voll)
    solve(network)
    validate(network, outage="Critical" in event.failed)
    data = hourly(network)
    for line in event.failed:
        require(line not in network.lines.index and (data[f"flow_{line}_mw"] == 0).all(),
                f"Failed line {line} carries flow")
    return data, float(network.objective)


def check_inclusion(group: pd.DataFrame, event: c.Event) -> None:
    objectives = group.set_index("portfolio").objective_eur
    bridge_or_failed = any(line in event.failed for line in ("Critical", "City feeder", "Bypass"))
    for portfolio in c.PORTFOLIOS:
        additions = []
        if not portfolio.bypass and bridge_or_failed:
            additions.append(replace(portfolio, bypass=True))
        if not portfolio.uprate:
            additions.append(replace(portfolio, uprate=True))
        if not portfolio.battery:
            additions.append(replace(portfolio, battery=True))
        if portfolio.solar_blocks < 2:
            additions.append(replace(portfolio, solar_blocks=portfolio.solar_blocks + 1))
        for added in additions:
            require(objectives[added.label] <= objectives[portfolio.label] + 0.01,
                    f"Objective increased under feasible-set inclusion: {event.name}, {added.label}")


def run(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    dispatches = []

    def batch(case: str, event: c.Event) -> None:
        start = len(rows)
        for portfolio in c.PORTFOLIOS:
            data, objective = dispatch(portfolio, event)
            tags = dict(case=case, event=event.name, portfolio=portfolio.label)
            rows.append(dict(**tags, ens_mwh=energy_not_served(data),
                             objective_eur=objective, cost_meur=portfolio.cost))
            dispatches.append(data.assign(**tags))
        check_inclusion(pd.DataFrame(rows[start:]), event)
        print(f"Validated {case} / {event.name}", flush=True)

    for event in c.EVENTS:
        batch("Reference", event)
    for wind in c.WIND_FRACTIONS:
        for event in c.EVENTS:
            if event.wind < 1:
                batch(f"Wind at {wind:.0%}", replace(event, wind=wind))
    runs = pd.DataFrame(rows)
    scores, sensitivity = evaluate(runs)
    require(len(scores) == len(c.PORTFOLIOS) and scores.cost_meur.notna().all(),
            "Invalid portfolio coverage or costs")
    require((sensitivity.cost_meur <= sensitivity.budget_meur + base.TOL).all(),
            "Selected portfolio exceeds its budget")

    # Compare against an ENS-only objective for every reference candidate
    # eligible at the study budget. No-investment is included.
    ens_check = []
    reference = runs.set_index(["case", "portfolio", "event"])
    for event in c.EVENTS:
        for portfolio in c.PORTFOLIOS:
            if portfolio.cost > c.BUDGET:
                continue
            network = network_for(portfolio, event, voll=1)
            network.generators.loc[network.generators.carrier != "unserved", "marginal_cost"] = 0
            network.storage_units["marginal_cost"] = 0
            solve(network)
            validate(network, outage="Critical" in event.failed)
            minimum = energy_not_served(hourly(network))
            observed = reference.at[("Reference", portfolio.label, event.name), "ens_mwh"]
            require(abs(observed - minimum) <= base.TOL,
                    f"Operating costs changed ENS for {portfolio.label}, {event.name}")
            ens_check.append(dict(portfolio=portfolio.label, event=event.name,
                                  ens_only_mwh=minimum, dispatch_ens_mwh=observed))
        print(f"Verified ENS-only comparison / {event.name}", flush=True)

    runs.to_csv(output / "scenario_ens.csv", index=False)
    pd.concat(dispatches).to_csv(output / "hourly.csv", index_label="snapshot")
    scores.to_csv(output / "portfolios.csv")
    sensitivity.to_csv(output / "sensitivity.csv", index=False)
    pd.DataFrame(ens_check).to_csv(output / "ens_check.csv", index=False)
    metadata = dict(
        price_basis=base.PRICE_BASIS,
        python=platform.python_version(), solver=highspy.Highs().version(), solver_threads=1,
        packages=dict(sorted((p.metadata["Name"], p.version) for p in distributions())),
        events=[asdict(event) for event in c.EVENTS], low_wind_sensitivity=c.WIND_FRACTIONS,
        portfolios=[dict(**asdict(p), portfolio=p.label, cost_meur=p.cost) for p in c.PORTFOLIOS],
        budget_meur=c.BUDGET, horizon_h=c.HOURS, buses=base.BUSES, lines=base.LINES,
        feeder_increment_mw=c.FEEDER_MW, dispatch_solves=len(runs), ens_only_solves=len(ens_check),
        selected={metric: select(scores, c.BUDGET, metric).name for metric in METRICS},
    )
    (output / "run.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"Results saved in {output}")


if __name__ == "__main__":
    for logger in ("linopy", "pypsa"):
        logging.getLogger(logger).setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=c.ROOT / "results")
    run(parser.parse_args().output)
