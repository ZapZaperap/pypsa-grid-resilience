"""Score and select portfolios using saved scenario dispatch results."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .config import BUDGET, BYPASS_COST, EVENTS, ROOT

METRICS = ("expected_ens_mwh", "worst_ens_mwh")
TOL = 1e-5


def score(runs: pd.DataFrame, weights: pd.Series, costs: pd.Series) -> pd.DataFrame:
    matrix = runs.pivot(index="portfolio", columns="event", values="ens_mwh")
    weights = weights.reindex(matrix.columns)
    if (weights.isna().any() or not np.isfinite(weights).all()
            or (weights < 0).any() or weights.sum() <= 0):
        raise ValueError("Every event requires a finite nonnegative weight and total weight > 0")
    if matrix.isna().any().any():
        raise ValueError("Missing portfolio/event dispatch result")
    result = pd.DataFrame({
        "cost_meur": costs.reindex(matrix.index),
        "expected_ens_mwh": matrix @ (weights / weights.sum()),
        "worst_ens_mwh": matrix.max(axis=1),
        "worst_event": matrix.idxmax(axis=1),
    })
    for metric in METRICS:
        result[f"avoided_{metric}"] = result.at["None", metric] - result[metric]
    return result


def select(scores: pd.DataFrame, budget: float, metric: str) -> pd.Series:
    feasible = scores.loc[scores.cost_meur <= budget + TOL]
    minimum = feasible[metric].min()
    tied = feasible.loc[feasible[metric] <= minimum + TOL]
    return tied.sort_values("cost_meur", kind="stable").iloc[0]


def dominated(scores: pd.DataFrame, dimensions: tuple[str, ...]) -> pd.Series:
    return scores.apply(
        lambda row: ((scores[list(dimensions)] <= row[list(dimensions)] + TOL).all(axis=1)
                     & (scores[list(dimensions)] < row[list(dimensions)] - TOL).any(axis=1)).any(),
        axis=1,
    )


def evaluate(runs: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    reference = runs.loc[runs.case == "Reference"]
    costs = reference.drop_duplicates("portfolio").set_index("portfolio").cost_meur
    weights = pd.Series({event.name: event.weight for event in EVENTS})
    scores = score(reference, weights, costs)
    scores["within_budget"] = scores.cost_meur <= BUDGET + TOL
    for metric in METRICS:
        scores[f"dominated_{metric}"] = dominated(scores, ("cost_meur", metric))
    scores["dominated_joint"] = dominated(scores, ("cost_meur", *METRICS))
    sensitivity = []

    def record(case: str, table: pd.DataFrame, budget: float = BUDGET) -> None:
        for metric in METRICS:
            best = select(table, budget, metric)
            sensitivity.append(dict(case=case, objective=metric, portfolio=best.name,
                                    budget_meur=budget, **best.to_dict()))

    record("Reference", score(reference, weights, costs))
    for budget in (30, 40, 55, 70, 85):
        record(f"Budget {budget}M", score(reference, weights, costs), budget)
    for weight in (0.0, 0.15, 0.30, 0.50):
        adjusted = weights.drop("Both interties fail")
        adjusted *= (1 - weight) / adjusted.sum()
        adjusted["Both interties fail"] = weight
        record(f"Common-mode weight {weight:.0%}", score(reference, adjusted, costs))
    for multiplier in (0.75, 1.25):
        adjusted = costs.copy()
        adjusted.loc[adjusted.index.str.startswith("Tie")] += BYPASS_COST * (multiplier - 1)
        record(f"Tie cost {multiplier:.0%}", score(reference, weights, adjusted))
    for case, subset in (
        ("Exclude common mode", reference.loc[reference.event != "Both interties fail"]),
        ("Single line trips only", reference.loc[
            reference.event.isin(["Intertie trip", "City feeder trip"])
        ]),
    ):
        record(case, score(subset, weights, costs))
    for case, group in runs.loc[runs.case != "Reference"].groupby("case"):
        changed = reference.loc[~reference.event.isin(group.event)]
        record(case, score(pd.concat([changed, group]), weights, costs))
    return scores, pd.DataFrame(sensitivity)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    folder = parser.parse_args().results
    runs = pd.read_csv(folder / "scenario_ens.csv", keep_default_na=False)
    scores, sensitivity = evaluate(runs)
    scores.to_csv(folder / "portfolios.csv")
    sensitivity.to_csv(folder / "sensitivity.csv", index=False)
