"""Run the staged pilot, reference, sensitivities and native LP benchmarks."""

import argparse
import json
import logging
import platform
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from importlib.metadata import version
from itertools import product
from multiprocessing import get_context
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

from continuous_planning.config import CHECK_TOL, OBJECTIVES, PRIMARY_TOL
from continuous_planning.config import ROOT as LEVEL2A
from src.dispatch import require
from src.config import PRICE_BASIS
from uncertainty_planning.config import EVENTS, ROOT as LEVEL1

from .config import CASES, PILOT, POLICIES, REFERENCE, ROOT
from .model import solve


def enumeration(case, policy, objective, events, milp):
    results = [
        solve(case, policy, objective, events, fixed_build=built, clean_dispatch=False)[0]
        for built in (0, 1) if built * case.tie_cost <= case.budget
    ]
    primary = min(row["primary_mwh"] for row in results)
    tied = [row for row in results if row["primary_mwh"] <= primary + PRIMARY_TOL]
    best = min(tied, key=lambda row: row["cost_meur"])
    require(abs(milp["primary_mwh"] - primary) <= CHECK_TOL, "MILP differs from enumeration")
    require(abs(milp["cost_meur"] - best["cost_meur"]) <= 5 * CHECK_TOL,
            "Secondary capital result differs from enumeration")
    return [dict(case=case.name, policy=policy, objective=objective, **row,
                 enumerated_best=row is best) for row in results]


def pilot(output):
    rows = []
    for policy in POLICIES:
        for objective in OBJECTIVES:
            result, _, _, stages, _ = solve(REFERENCE, policy, objective, PILOT)
            rows.extend(enumeration(REFERENCE, policy, objective, PILOT, result))
            print(f"Pilot {policy} / {objective}: build {result['built']}; "
                  f"MILP {stages[0]['solver_seconds']:.2f} s, gap {stages[0]['gap']:.2g}", flush=True)
    pd.DataFrame(rows).to_csv(output / "pilot_enumeration.csv", index=False)


def validate_level1(output):
    comparisons = []
    normal = []
    saved_file = LEVEL1 / "results/scenario_ens.csv"
    saved = None
    if saved_file.exists():
        saved = pd.read_csv(saved_file, keep_default_na=False).query("case == 'Reference'")
        saved = saved.set_index(["portfolio", "event"]).ens_mwh
    # Check the passive bypass with no local additions, and one mixed portfolio.
    for label, capacities in (("Tie", (0, 0, 0)), ("Tie + PV15", (15, 0, 0))):
        _, reference, fixed_hourly, _, _ = solve(
            REFERENCE, "Always closed", "expected", EVENTS, fixed_build=1,
            fixed_capacities=capacities, clean_dispatch=False,
        )
        _, exact, angle_hourly, _, _ = solve(
            REFERENCE, "Always closed", "expected", EVENTS, force_build=1,
            fixed_capacities=capacities, clean_dispatch=False,
        )
        for event, native, angles in zip(EVENTS, fixed_hourly, angle_hourly):
            name = event.name
            require(abs(exact[name] - reference[name]) <= CHECK_TOL, f"Fixed KVL mismatch: {name}")
            old = None if saved is None else float(saved.at[(label, name)])
            require(old is None or abs(old - exact[name]) <= CHECK_TOL, f"Level 1 mismatch: {name}")
            if label == "Tie" and name == "Normal":
                binding = native["generator_Shed City_mw"] > CHECK_TOL
                require(binding.any(), "Normal loop congestion disappeared")
                require(np.allclose(angles.loc[binding, "flow_Bypass_mw"],
                                    native.loc[binding, "flow_Bypass_mw"], atol=CHECK_TOL),
                        "Binding bypass flows differ between formulations")
                normal.append(native.assign(policy="Always closed"))
            comparisons.append(dict(portfolio=label, event=name, angle_ens_mwh=exact[name],
                                    native_ens_mwh=reference[name], saved_level1_ens_mwh=old))
    pd.DataFrame(comparisons).to_csv(output / "level1_checks.csv", index=False)
    _, _, open_dispatch, _, _ = solve(
        REFERENCE, "Normally open", "expected", (EVENTS[0],), fixed_build=1,
        fixed_capacities=(0, 0, 0), clean_dispatch=False,
    )
    normal.append(open_dispatch[0].assign(policy="Normally open"))
    pd.concat(normal).to_csv(output / "normal_policy_dispatch.csv", index_label="snapshot")


def quiet_solver():
    for logger in ("linopy", "pypsa"):
        logging.getLogger(logger).setLevel(logging.WARNING)


def run(output: Path, *, pilot_only=False, skip_pilot=False, workers=1):
    start = perf_counter()
    output.mkdir(parents=True, exist_ok=True)
    if not skip_pilot:
        pilot(output)
    if pilot_only:
        return
    rows, event_rows, hourly, stages, benchmarks, constants = [], [], [], [], [], []
    tasks = list(product(CASES, POLICIES, OBJECTIVES))

    def collect(case, policy, objective, outcome):
        result, events, dispatch, solves, big_m = outcome
        tags = dict(case=case.name, policy=policy, objective=objective)
        rows.append(dict(**tags, budget=case.budget, **result))
        event_rows.extend(dict(**tags, event=name, ens_mwh=value,
                               weight=case.weights()[name]) for name, value in events.items())
        hourly.extend(data.assign(**tags) for data in dispatch)
        stages.extend(dict(**tags, **stage) for stage in solves)
        constants.extend(dict(**tags, line=line, big_m_mw=value) for line, value in big_m.items())
        metric = f"{objective}_ens_mwh"
        print(f"{case.name} / {policy} / {objective}: build {result['built']}, "
              f"{result[metric]:.3f} MWh ({result['elapsed_seconds']:.1f} s)", flush=True)

    if workers == 1:
        for task in tasks:
            collect(*task, solve(*task, EVENTS))
    else:
        with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn"),
                                 initializer=quiet_solver) as pool:
            futures = [pool.submit(solve, *task, EVENTS) for task in tasks]
            for task, future in zip(tasks, futures):
                collect(*task, future.result())

    for row in rows:
        if row["case"] == "Reference":
            benchmarks.extend(enumeration(REFERENCE, row["policy"], row["objective"], EVENTS, row))

    validate_level1(output)
    table = pd.DataFrame(rows)
    budgets = table.loc[table.case.eq("Reference") | table.case.str.startswith("Budget ")]
    for (policy, objective), group in budgets.groupby(["policy", "objective"]):
        metric = f"{objective}_ens_mwh"
        require((np.diff(group.sort_values("budget")[metric]) <= CHECK_TOL).all(),
                f"Budget monotonicity failed: {policy}/{objective}")

    evaluation = pd.DataFrame(benchmarks)
    saved_2a = LEVEL2A / "results/solutions.csv"
    comparison = []
    if saved_2a.exists():
        saved = pd.read_csv(saved_2a).query("name == 'Reference'").set_index("objective")
    else:
        saved = None
    for objective in OBJECTIVES:
        row = evaluation.loc[(evaluation.policy == POLICIES[0]) & (evaluation.built == 0)
                             & (evaluation.objective == objective)].iloc[0]
        metric = f"{objective}_ens_mwh"
        old = None if saved is None else float(saved.at[objective, metric])
        require(old is None or abs(old - row[metric]) <= CHECK_TOL, "No-build Level 2a mismatch")
        for policy in POLICIES:
            result = table.loc[table.case.eq("Reference") & table.policy.eq(policy)
                               & table.objective.eq(objective)].iloc[0]
            comparison.append(dict(policy=policy, objective=objective,
                                   level2a_ens_mwh=row[metric], saved_level2a_ens_mwh=old,
                                   level2b_ens_mwh=result[metric],
                                   improvement_mwh=row[metric] - result[metric]))
    for name, data in (
        ("solutions", table), ("event_ens", pd.DataFrame(event_rows)),
        ("stages", pd.DataFrame(stages)), ("enumeration", evaluation),
        ("big_m", pd.DataFrame(constants)), ("comparison", pd.DataFrame(comparison)),
    ):
        data.to_csv(output / f"{name}.csv", index=False)
    pd.concat(hourly).to_csv(output / "hourly.csv", index_label="snapshot")
    metadata = dict(
        price_basis=PRICE_BASIS,
        python=platform.python_version(), packages={name: version(name) for name in
                                                   ("pypsa", "linopy", "highspy", "numpy", "pandas")},
        settings=[asdict(case) for case in CASES], events=[asdict(event) for event in EVENTS],
        threads=1, sweep_workers=workers, primal_dual_and_mip_feasibility=1e-8, relative_mip_gap=0,
        absolute_mip_gap=1e-8, ens_retention_mwh=PRIMARY_TOL,
        validation_tolerance=CHECK_TOL, configurations=len(rows), stages=len(stages),
        elapsed_seconds=perf_counter() - start, pilot_included=not skip_pilot,
    )
    (output / "run.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"Results saved in {output} ({metadata['elapsed_seconds']:.1f} s)", flush=True)


if __name__ == "__main__":
    quiet_solver()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    parser.add_argument("--workers", type=int, default=1)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--pilot-only", action="store_true")
    mode.add_argument("--skip-pilot", action="store_true")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be at least one")
    run(args.output, pilot_only=args.pilot_only, skip_pilot=args.skip_pilot, workers=args.workers)
