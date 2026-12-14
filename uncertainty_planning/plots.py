"""Generate planning figures from the saved simulation and evaluation tables."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.plotting import diagram_buses, save

from .config import ROOT
from .planning import METRICS

COLORS = ("#0072B2", "#A74C16")
OBJECTIVES = ("Expected ENS", "Worst-case ENS")


def topology(metadata: dict, folder: Path) -> None:
    buses = diagram_buses(metadata["buses"])
    fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
    ax.axvspan(-0.7, 1.9, color="#eaf3fa")
    ax.axvspan(2.1, 4.9, color="#eef6ef")
    for name, (bus0, bus1, rating, _) in metadata["lines"].items():
        _, x0, y0 = buses[bus0]
        _, x1, y1 = buses[bus1]
        color = {"Bypass": COLORS[0], "City feeder": COLORS[1]}.get(name, "#555555")
        ax.plot([x0, x1], [y0, y1], "--" if name == "Bypass" else "-", color=color, lw=2)
        labels = {
            "Bypass": (0, 0.13, f"Optional bypass · {rating} MW"),
            "Critical": (0, 0.12, f"Critical intertie · {rating} MW"),
            "City feeder": (0.37, -0.29, f"{rating} MW city feeder\n+{metadata['feeder_increment_mw']} MW uprate"),
            "Solar feeder": (0.24, 0, f"{rating} MW"),
        }
        dx, dy, label = labels.get(name, (0, -0.27, f"{rating} MW"))
        ax.text((x0 + x1) / 2 + dx, (y0 + y1) / 2 + dy, label, ha="center",
                va="center", color=color, fontsize=9)
    assets = {"Wind": "Western wind", "West hub": "West hub · load",
              "City": "City · load and gas\nOptional PV and battery",
              "East hub": "East hub", "Solar": "East solar · existing PV"}
    for name, (_, x, y) in buses.items():
        ax.scatter(x, y, color="#192a38", s=38, zorder=3)
        lower = name.endswith("hub") or name == "Solar"
        ax.text(x - 0.08 if name == "East hub" else x, y - 0.13 if lower else y + 0.15,
                assets[name], ha="right" if name == "East hub" else "center",
                va="top" if lower else "bottom", fontsize=9)
    ax.text(0.65, 1.98, "West", ha="center", weight="bold")
    ax.text(3.55, 1.98, "East", ha="center", weight="bold")
    ax.set(xlim=(-0.7, 4.9), ylim=(-1.27, 2.2))
    ax.set_axis_off()
    save(fig, folder, "topology")


def heatmap(matrix: pd.DataFrame, scores: pd.DataFrame, folder: Path) -> None:
    feasible = scores.loc[scores.within_budget].sort_values("cost_meur")
    data = matrix.reindex(feasible.index)
    fig, ax = plt.subplots(figsize=(10, 7), layout="constrained")
    image = ax.imshow(data, cmap="cividis", vmin=0, aspect="auto")
    for i, row in enumerate(data.to_numpy()):
        for j, value in enumerate(row):
            ax.text(j, i, f"{value:,.0f}", ha="center", va="center", fontsize=8,
                    color="black" if value > 0.52 * data.max().max() else "white")
    ax.set(xticks=range(len(data.columns)), xticklabels=data.columns,
           yticks=range(len(data)), yticklabels=data.index)
    plt.setp(ax.get_xticklabels(), rotation=27, ha="right")
    fig.colorbar(image, ax=ax, label="Energy not served (MWh)")
    save(fig, folder, "scenario_ens")


def cost_frontiers(scores: pd.DataFrame, metadata: dict, folder: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.8), layout="constrained")
    for ax, metric, label, color in zip(axes, METRICS, OBJECTIVES, COLORS):
        front = scores.loc[~scores[f"dominated_{metric}"]].sort_values("cost_meur")
        inferior = scores.loc[scores[f"dominated_{metric}"]]
        best = scores.loc[metadata["selected"][metric]]
        ax.scatter(inferior.cost_meur, inferior[metric], color="#999999", alpha=0.6,
                   label="Dominated")
        ax.step(front.cost_meur, front[metric], where="post", color=color, alpha=0.65)
        ax.scatter(front.cost_meur, front[metric], color=color, label="Pareto frontier")
        ax.scatter(best.cost_meur, best[metric], color=color, marker="*", s=155,
                   edgecolor="black", linewidth=0.6, zorder=4, label="Budget optimum")
        ax.axvline(metadata["budget_meur"], color="black", linestyle=":", label="Budget")
        ax.set(ylabel=f"{label} (MWh)", ylim=(0, 1.08 * scores[metric].max()))
    axes[0].legend(frameon=False, fontsize=8)
    fig.supxlabel("Capital cost (million 2022 EUR)")
    save(fig, folder, "cost_frontiers")


def compare(matrix: pd.DataFrame, metadata: dict, folder: Path) -> None:
    fig, ax = plt.subplots(figsize=(9, 4), layout="constrained")
    x = np.arange(len(matrix.columns))
    ax.bar(x - 0.25, matrix.loc["None"], width=0.24, color="#aaaaaa", label="No investment")
    winners = [metadata["selected"][metric] for metric in METRICS]
    if winners[0] == winners[1]:
        ax.bar(x, matrix.loc[winners[0]], width=0.24, color=COLORS[0],
               label=f"Both objectives · {winners[0]}")
    else:
        for i, (name, label, color) in enumerate(zip(winners, OBJECTIVES, COLORS)):
            ax.bar(x + 0.25 * i, matrix.loc[name], width=0.24, color=color,
                   label=f"{label} optimum · {name}")
    ax.set(ylabel="Energy not served (MWh)", xticks=x, xticklabels=matrix.columns)
    plt.setp(ax.get_xticklabels(), rotation=24, ha="right")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), frameon=False, fontsize=8)
    save(fig, folder, "objectives")


def sensitivity_choices(data: pd.DataFrame, folder: Path) -> None:
    choices = data.pivot(index="case", columns="objective", values="portfolio")
    choices = choices.reindex(data.case.drop_duplicates())[list(METRICS)]
    labels = sorted(set(choices.to_numpy().flatten()))
    codes = choices.map(labels.index).to_numpy()
    palette = matplotlib.colors.ListedColormap(plt.get_cmap("Pastel1")(np.arange(len(labels)) % 9))
    fig, ax = plt.subplots(figsize=(8, 6), layout="constrained")
    ax.imshow(codes, cmap=palette, vmin=-0.5, vmax=len(labels) - 0.5, aspect="auto")
    for i, row in enumerate(choices.to_numpy()):
        for j, label in enumerate(row):
            ax.text(j, i, label, ha="center", va="center", fontsize=9)
    ax.set(xticks=[0, 1], xticklabels=OBJECTIVES, yticks=range(len(choices)),
           yticklabels=choices.index)
    ax.xaxis.tick_top()
    ax.tick_params(length=0)
    save(fig, folder, "sensitivity")


def plot(results: Path, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "pdf.fonttype": 42, "axes.spines.top": False,
                         "axes.spines.right": False})
    metadata = json.loads((results / "run.json").read_text())
    runs = pd.read_csv(results / "scenario_ens.csv", keep_default_na=False)
    scores = pd.read_csv(results / "portfolios.csv", index_col="portfolio", keep_default_na=False)
    matrix = runs.loc[runs.case == "Reference"].pivot(
        index="portfolio", columns="event", values="ens_mwh",
    )[[event["name"] for event in metadata["events"]]]
    topology(metadata, folder)
    heatmap(matrix, scores, folder)
    cost_frontiers(scores, metadata, folder)
    compare(matrix, metadata, folder)
    sensitivity_choices(pd.read_csv(results / "sensitivity.csv", keep_default_na=False), folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    parser.add_argument("--output", type=Path, default=ROOT / "figures")
    args = parser.parse_args()
    plot(args.results, args.output)
