"""Run Level 2a and validate it against the comparable Level 1 portfolios."""

import argparse
import json
import logging
import platform
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

from src.dispatch import energy_not_served, hourly, require, solve, validate
from src.config import PRICE_BASIS
from uncertainty_planning.config import EVENTS, PORTFOLIOS
from uncertainty_planning.config import ROOT as LEVEL1

from .config import CAPACITIES, CASES, CHECK_TOL, OBJECTIVES, PRIMARY_TOL, ROOT
from .model import build, extract, fixed_network, optimise


def metrics(values, case):
    return {
        "expected_ens_mwh": sum(ens * case.weights()[event] for event, ens in values.items()),
        "worst_ens_mwh": max(values.values()),
        "worst_event": max(values, key=values.get),
    }


def independent_ens(event, capacities, initial_soc):
    network = fixed_network(event, capacities, initial_soc)
    solve(network)
    validate(network, outage="Critical" in event.failed)
    return energy_not_served(hourly(network))


def run(output: Path) -> None:
    start = perf_counter()
    network = build()
    rows, event_rows, dispatches = [], [], []
    for case in CASES:
        for objective in OBJECTIVES:
            capacities, cost, optimum = optimise(network, case, objective)
            values = {}
            for event in EVENTS:
                ens, data = extract(network, event, capacities, case.initial_soc)
                tags = dict(case=case.name, objective=objective, event=event.name)
                event_rows.append(dict(**tags, ens_mwh=ens, weight=case.weights()[event.name]))
                dispatches.append(data.assign(**tags))
                values[event.name] = ens
                if case.name == "Reference":
                    independent = independent_ens(event, capacities, case.initial_soc)
                    require(abs(independent - ens) <= CHECK_TOL,
                            f"Independent redispatch mismatch: {objective}/{event.name}")
            scores = metrics(values, case)
            require(abs(scores[f"{objective}_ens_mwh"] - optimum) <= CHECK_TOL,
                    f"Primary ENS changed: {case.name}/{objective}")
            require(abs(values["Intertie trip"] - values["Both interties fail"]) <= CHECK_TOL,
                    "Equivalent outage scenarios differ")
            rows.append(dict(**asdict(case), objective=objective, **dict(zip(CAPACITIES, capacities)),
                             cost_meur=cost, primary_optimum_mwh=optimum, **scores,
                             duration_h=capacities[2] / capacities[1] if capacities[1] > CHECK_TOL
                             else np.nan))
            print(f"{case.name} / {objective}: {scores[f'{objective}_ens_mwh']:.3f} MWh",
                  flush=True)

    reference = CASES[0]
    saved_path = LEVEL1 / "results/scenario_ens.csv"
    saved = None
    if saved_path.is_file():
        saved = pd.read_csv(saved_path, keep_default_na=False).query("case == 'Reference'")
        saved = saved.set_index(["portfolio", "event"]).ens_mwh
    benchmarks, checks = [], []
    for portfolio in PORTFOLIOS:
        if portfolio.bypass or portfolio.uprate:
            continue
        capacities = (15 * portfolio.solar_blocks, 15 * portfolio.battery, 60 * portfolio.battery)
        optimise(network, reference, "expected", fixed=capacities)
        values = {}
        for event in EVENTS:
            ens, _ = extract(network, event, capacities, reference.initial_soc)
            fixed = independent_ens(event, capacities, reference.initial_soc)
            require(abs(fixed - ens) <= CHECK_TOL, "Coupled and independent benchmark disagree")
            saved_ens = None if saved is None else saved.at[(portfolio.label, event.name)]
            require(saved_ens is None or abs(saved_ens - ens) <= CHECK_TOL, "Saved Level 1 mismatch")
            checks.append(dict(portfolio=portfolio.label, event=event.name, coupled_ens_mwh=ens,
                               independent_ens_mwh=fixed, saved_level1_ens_mwh=saved_ens))
            values[event.name] = ens
        benchmarks.append(dict(portfolio=portfolio.label, cost_meur=portfolio.cost,
                               **dict(zip(CAPACITIES, capacities)), **metrics(values, reference)))
        print(f"Validated Level 1 benchmark: {portfolio.label}", flush=True)

    results = pd.DataFrame(rows)
    comparable = pd.DataFrame(benchmarks)
    budgets = results.loc[results.name.str.startswith("Budget ") | results.name.eq("Reference")]
    comparisons = []
    for objective, group in budgets.groupby("objective"):
        metric = f"{objective}_ens_mwh"
        require((np.diff(group.sort_values("budget")[metric]) <= CHECK_TOL).all(),
                f"Budget monotonicity failed: {objective}")
        for row in group.itertuples():
            eligible = comparable.loc[comparable.cost_meur <= row.budget].sort_values(
                [metric, "cost_meur", "portfolio"],
            )
            benchmark = eligible.iloc[0]
            improvement = benchmark[metric] - getattr(row, metric)
            require(improvement >= -CHECK_TOL, "Continuous solution worse than fixed portfolio")
            comparisons.append(dict(budget=row.budget, objective=objective,
                                    level1_portfolio=benchmark.portfolio,
                                    level1_ens_mwh=benchmark[metric],
                                    continuous_ens_mwh=getattr(row, metric),
                                    improvement_mwh=improvement))
    output.mkdir(parents=True, exist_ok=True)
    for name, table in (
        ("solutions", results), ("event_ens", pd.DataFrame(event_rows)),
        ("level1_benchmarks", comparable), ("benchmark_checks", pd.DataFrame(checks)),
        ("comparison", pd.DataFrame(comparisons)),
    ):
        table.to_csv(output / f"{name}.csv", index=False)
    pd.concat(dispatches).to_csv(output / "hourly.csv", index_label="snapshot")
    meta = dict(
        price_basis=PRICE_BASIS,
        python=platform.python_version(), packages={p: version(p) for p in
                                                   ("pypsa", "linopy", "highspy", "numpy", "pandas")},
        events=[asdict(event) for event in EVENTS], coupled_optimisations=len(results),
        fixed_portfolio_blocks=len(benchmarks), independent_dispatch_checks=len(checks) + 14,
        primary_tolerance_mwh=PRIMARY_TOL, validation_tolerance=CHECK_TOL, threads=1,
        highspy_feasibility_tolerance=1e-8, runtime_seconds=round(perf_counter() - start, 2),
    )
    (output / "run.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"Results saved in {output} ({meta['runtime_seconds']:.1f} s)")


if __name__ == "__main__":
    for logger in ("linopy", "pypsa"):
        logging.getLogger(logger).setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    run(parser.parse_args().output)
