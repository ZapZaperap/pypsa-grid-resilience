"""Generate Level 2a figures from saved solutions, benchmarks and sensitivities."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.plotting import save

from .config import CAPACITIES, ROOT

COLORS = {"expected": "#0072B2", "worst": "#AA4A18"}
LABELS = {"expected": "Expected optimum", "worst": "Worst-case optimum"}
ASSETS = ("Solar (MW)", "Battery power (MW)", "Battery energy (MWh)")


def capacities(data, folder):
    fig, axes = plt.subplots(1, 3, figsize=(7.8, 3), layout="constrained")
    for ax, asset, label in zip(axes, CAPACITIES, ASSETS):
        ax.bar(["Expected", "Worst-case"], data[asset],
               color=[COLORS[key] for key in data.objective])
        ax.set_ylabel(label)
    save(fig, folder, "capacities")


def budget_curves(data, comparison, folder):
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.3), layout="constrained")
    for ax, (objective, group) in zip(axes, data.groupby("objective")):
        group = group.sort_values("budget")
        benchmark = comparison.loc[comparison.objective == objective].sort_values("budget")
        ax.plot(group.budget, group[f"{objective}_ens_mwh"], color=COLORS[objective],
                marker="o", label="Continuous")
        ax.step(benchmark.budget, benchmark.level1_ens_mwh, where="post", marker="s",
                color="#555555", linestyle="--", label="Level 1 sampled budgets")
        ax.set(ylabel=f"{'Expected' if objective == 'expected' else 'Worst-case'} ENS (MWh)",
               ylim=(0, None))
        ax.legend(frameon=False, fontsize=8)
    fig.supxlabel("Capital budget (million 2022 EUR)")
    save(fig, folder, "budget_ens")


def tradeoff(budgets, benchmark, folder):
    fig, ax = plt.subplots(figsize=(6, 4), layout="constrained")
    ax.scatter(benchmark.expected_ens_mwh, benchmark.worst_ens_mwh, color="#666666",
               marker="s", label="Comparable Level 1 portfolios")
    for objective, group in budgets.groupby("objective"):
        group = group.sort_values("budget")
        ax.plot(group.expected_ens_mwh, group.worst_ens_mwh, "o-", color=COLORS[objective],
                label=LABELS[objective])
        point = group.loc[group.name == "Reference"].iloc[0]
        ax.scatter(point.expected_ens_mwh, point.worst_ens_mwh, marker="*", s=145,
                   color=COLORS[objective], edgecolor="black", linewidth=0.5, zorder=4)
    ax.set(xlabel="Expected ENS (MWh)", ylabel="Worst-case ENS (MWh)")
    ax.legend(frameon=False, fontsize=8)
    save(fig, folder, "tradeoff")


def compare(reference, benchmarks, comparison, folder):
    fig, axes = plt.subplots(1, 4, figsize=(10, 3.35), layout="constrained")
    x = np.arange(2)
    winners = [
        comparison.loc[(comparison.objective == objective)
                       & (comparison.budget == row.budget)].iloc[0].level1_portfolio
        for objective, row in reference.set_index("objective").iterrows()
    ]
    level1 = benchmarks.set_index("portfolio").loc[winners]
    for ax, asset, label in zip(axes, (*CAPACITIES, "cost_meur"),
                                (*ASSETS, "Cost (million 2022 EUR)")):
        ax.bar(x - 0.17, level1[asset], width=0.33, color="#717171", label="Level 1")
        ax.bar(x + 0.17, reference[asset], width=0.33, color="#0072B2", label="Continuous")
        ax.set(xticks=x, xticklabels=["Expected", "Worst-case"], ylabel=label)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper center", ncols=2, frameon=False, fontsize=8)
    save(fig, folder, "level1_comparison")


def sensitivity(data, folder):
    selected = data.loc[~data.name.str.startswith("Budget ")]
    fig, axes = plt.subplots(1, 3, figsize=(11, 4), sharey=True, layout="constrained")
    for ax, asset, label in zip(axes, CAPACITIES, ASSETS):
        for objective, group in selected.groupby("objective"):
            ax.scatter(group[asset], group.name, label=LABELS[objective],
                       color=COLORS[objective], marker="o" if objective == "expected" else "x")
        ax.set(xlabel=label, xlim=(-0.025 * selected[asset].max(), None))
        ax.grid(axis="y", alpha=0.22)
    axes[0].invert_yaxis()
    handles, labels = axes[-1].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper center", ncols=2, frameon=False, fontsize=8)
    save(fig, folder, "sensitivity")


def plot(results: Path, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 9, "pdf.fonttype": 42, "axes.spines.top": False,
                         "axes.spines.right": False})
    data = pd.read_csv(results / "solutions.csv")
    benchmarks = pd.read_csv(results / "level1_benchmarks.csv", keep_default_na=False)
    comparison = pd.read_csv(results / "comparison.csv", keep_default_na=False)
    reference = data.loc[data.name.eq("Reference")]
    budgets = data.loc[data.name.str.startswith("Budget ") | data.name.eq("Reference")]
    capacities(reference, folder)
    budget_curves(budgets, comparison, folder)
    tradeoff(budgets, benchmarks, folder)
    compare(reference, benchmarks, comparison, folder)
    sensitivity(data, folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    parser.add_argument("--output", type=Path, default=ROOT / "figures")
    args = parser.parse_args()
    plot(args.results, args.output)
