"""Run reference and sensitivity experiments and save tidy results."""

import argparse
import json
import platform
from dataclasses import asdict, replace
from importlib.metadata import distributions
from pathlib import Path

import highspy
import pandas as pd

from src import config as c
from src.dispatch import energy_not_served, hourly, require, solve, validate
from src.network import build_network

ROOT = Path(__file__).resolve().parent


def simulate(scenario: str, hours: int, assumptions: c.Assumptions, *, outage: bool = True):
    network = build_network(scenario, hours, assumptions, outage=outage)
    solve(network)
    validate(network, outage=outage)
    data = hourly(network)
    return network, data


def run(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    reference = c.Assumptions()
    _, healthy = simulate("Baseline", max(c.HOURS), reference, outage=False)
    require(energy_not_served(healthy) <= c.TOL, "Intact baseline sheds load")
    healthy.to_csv(output / "intact_baseline.csv")

    rows = []
    dispatches = []

    def record(case: str, scenario: str, hours: int, assumptions: c.Assumptions) -> dict:
        network, data = simulate(scenario, hours, assumptions)
        row = dict(
            case=case, scenario=scenario, duration_h=hours, **asdict(assumptions),
            ens_mwh=energy_not_served(data), objective_eur=float(network.objective),
            investment_meur=c.investment(scenario, assumptions),
        )
        rows.append(row)
        dispatches.append(data.assign(case=case, scenario=scenario, duration_h=hours))
        return row

    for hours in c.HOURS:
        # Check the reference comparison before running sensitivity cases.
        baseline = record("Reference", "Baseline", hours, reference)
        for scenario in c.SCENARIOS[1:]:
            intervention = record("Reference", scenario, hours, reference)
            # Each upgrade can reproduce baseline dispatch: the added tie is
            # a bridge during the outage, and each other added asset can idle.
            require(
                intervention["objective_eur"] <= baseline["objective_eur"] + 0.01,
                f"Objective increased for {scenario}, {hours} h",
            )

    for hours in c.HOURS:
        for soc in (0.25, 1.0):
            record(f"SOC {soc:.0%}", "Battery", hours, replace(reference, initial_soc=soc))
        for duration in (2, 8):
            record(f"Battery {duration} h", "Battery", hours,
                   replace(reference, battery_hours=duration))
        for availability in (0.5, 1.15):
            case = f"Solar availability {availability:g}×"
            assumptions = replace(reference, solar_availability=availability)
            baseline = record(case, "Baseline", hours, assumptions)
            for scenario in c.SCENARIOS[1:]:
                intervention = record(case, scenario, hours, assumptions)
                require(intervention["objective_eur"] <= baseline["objective_eur"] + 0.01,
                        f"Objective increased for {case}, {scenario}, {hours} h")

    solved = pd.DataFrame(rows)
    benchmarks = solved.loc[solved.scenario == "Baseline"].set_index(["case", "duration_h"])
    solved["baseline_ens_mwh"] = [
        benchmarks.at[(case, hours) if (case, hours) in benchmarks.index
                      else ("Reference", hours), "ens_mwh"]
        for case, hours in solved[["case", "duration_h"]].itertuples(index=False, name=None)
    ]
    solved["avoided_ens_mwh"] = solved.baseline_ens_mwh - solved.ens_mwh
    priced_cases = [solved]
    reference_rows = solved.loc[solved.case == "Reference"]
    for scenario in c.SCENARIOS[1:]:
        for multiplier in (0.5, 1.5):
            repriced = reference_rows.copy()
            repriced["case"] = f"{scenario} cost {multiplier:g}×"
            repriced.loc[repriced.scenario == scenario, "investment_meur"] *= multiplier
            priced_cases.append(repriced)
    summary = pd.concat(priced_cases, ignore_index=True)
    summary["avoided_mwh_per_meur"] = (
        summary.avoided_ens_mwh / summary.investment_meur.where(summary.investment_meur > 0)
    )
    summary.to_csv(output / "summary.csv", index=False)
    pd.concat(dispatches).to_csv(output / "hourly.csv", index_label="snapshot")
    metadata = {
        "price_basis": c.PRICE_BASIS,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "solver": {"name": "HiGHS", "version": highspy.Highs().version(), "threads": 1,
                   "primal_feasibility_tolerance": 1e-8, "dual_feasibility_tolerance": 1e-8},
        "packages": dict(sorted((d.metadata["Name"], d.version) for d in distributions())),
        "solved_cases": len(solved) + 1,
        "buses": c.BUSES,
        "lines": c.LINES,
        "assets": {
            "Wind": f"Wind {c.WIND_MW} MW",
            "West hub": "West load",
            "East hub": "",
            "City": f"City load · gas {c.GAS_MW} MW\nC: battery {c.BATTERY_MW} MW / "
                    f"{c.BATTERY_MW * reference.battery_hours:g} MWh",
            "Solar": f"PV {c.EXISTING_SOLAR_MW} MW\nB: +{reference.solar_mw:g} MW PV",
        },
    }
    (output / "run.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"Validated {metadata['solved_cases']} dispatch solves. Results in {output}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    run(parser.parse_args().output)


if __name__ == "__main__":
    main()
