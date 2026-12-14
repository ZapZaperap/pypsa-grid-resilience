"""Reproduce the study figures from the saved numerical results."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.config import SCENARIOS
from src.plotting import diagram_buses, save

from .experiments import ROOT

COLORS = dict(zip(SCENARIOS, ("#555555", "#0072B2", "#009E73", "#A45684")))
MARKERS = dict(zip(SCENARIOS, ("o", "s", "^", "D")))


def topology(metadata: dict, folder: Path) -> None:
    buses = diagram_buses(metadata["buses"])
    fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
    ax.axvspan(-0.65, 1.9, color="#eaf3fa")
    ax.axvspan(2.1, 4.65, color="#eef6ef")
    for x, label in ((0.6, "Generation-rich west"), (3.4, "Demand-rich east")):
        ax.text(x, 1.98, label, ha="center", weight="bold")
    for name, (bus0, bus1, rating, _) in metadata["lines"].items():
        _, x0, y0 = buses[bus0]
        _, x1, y1 = buses[bus1]
        color = {"Critical": "#B64627", "Bypass": COLORS["Redundancy"]}.get(name, "#555555")
        style = {"Critical": "--", "Bypass": ":"}.get(name, "-")
        ax.plot([x0, x1], [y0, y1], color=color, linestyle=style, linewidth=2)
        label = f"{rating} MW"
        if name == "Critical":
            label = f"Critical line (out)\n{label}"
        if name == "Bypass":
            label = f"A: bypass · {label}"
        shifts = {"Solar feeder": (0.25, 0), "Bypass": (0, 0.12), "Critical": (0, 0.12)}
        dx, dy = shifts.get(name, (0, -0.32))
        ax.text((x0 + x1) / 2 + dx, (y0 + y1) / 2 + dy, label, color=color,
                ha="center", va="bottom", fontsize=9)
    for name, (_, x, y) in buses.items():
        ax.scatter(x, y, color="#192a38", s=38, zorder=3)
        bottom = name in ("East hub", "West hub", "Solar")
        ax.text(x - 0.08 if name == "East hub" else x, y - 0.13 if bottom else y + 0.13,
                "\n".join(filter(None, (name, metadata["assets"][name]))),
                ha="right" if name == "East hub" else "center",
                va="top" if bottom else "bottom", fontsize=9)
    ax.set(xlim=(-0.65, 4.65), ylim=(-1.5, 2.2))
    ax.set_axis_off()
    save(fig, folder, "topology")


def curves(reference: pd.DataFrame, column: str, ylabel: str, folder: Path, name: str) -> None:
    fig, ax = plt.subplots(figsize=(6, 3.6), layout="constrained")
    for scenario, group in reference.dropna(subset=[column]).groupby("scenario", sort=False):
        ax.plot(group.duration_h, group[column], label=scenario, color=COLORS[scenario],
                marker=MARKERS[scenario])
    ax.set(xlabel="Outage duration (h)", ylabel=ylabel, ylim=(0, None),
           xticks=sorted(reference.duration_h.unique()))
    ax.legend(frameon=False)
    save(fig, folder, name)


def dispatch(data: pd.DataFrame, folder: Path) -> None:
    fig, axes = plt.subplots(2, 2, sharex=True, sharey=True, figsize=(9, 6), layout="constrained")
    keys = ["generator_Gas_mw", "solar", "flow_Bypass_mw", "discharge_mw", "generator_Shed City_mw"]
    labels = ["Gas", "Local solar", "Bypass imports", "Battery discharge", "Unserved"]
    colors = ["#9F7226", "#00866A", "#0072B2", "#A45684", "#CECECE"]
    for ax, scenario in zip(axes.flat, SCENARIOS):
        group = data.loc[data.scenario == scenario].copy()
        group["solar"] = group["generator_Existing solar_mw"] + group["generator_Added solar_mw"]
        end = group.hour.iloc[-1] + 1
        x = np.r_[group.hour, end]
        ax.stackplot(x, *(np.r_[group[key], group[key].iloc[-1]] for key in keys),
                     labels=labels, colors=colors, step="post")
        ax.step(x, np.r_[group.demand_City_mw, group.demand_City_mw.iloc[-1]],
                where="post", label="City demand", color="#18222d", linewidth=1)
        ax.set(title=scenario, xlim=(0, end), ylim=(0, None))
    fig.supxlabel("Hours since line failure")
    fig.supylabel("East region power (MW)")
    handles, legend = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, legend, loc="outside upper center", ncols=3, frameon=False)
    save(fig, folder, "dispatch")


def battery(data: pd.DataFrame, folder: Path) -> None:
    group = data.loc[data.scenario == "Battery"]
    x = np.r_[group.hour, group.hour.iloc[-1] + 1]
    fig, axes = plt.subplots(2, 1, sharex=True, figsize=(6, 4.5), layout="constrained")
    axes[0].plot(x, np.r_[group.initial_soc_mwh.iloc[0], group.soc_mwh], color=COLORS["Battery"])
    axes[0].scatter(0, group.initial_soc_mwh.iloc[0], color=COLORS["Battery"],
                    zorder=3, label="Initial charge")
    axes[0].set(ylabel="Stored energy (MWh)", ylim=(0, None))
    axes[0].legend(frameon=False)
    for key, label, color in (("charge_mw", "Charge", "#0072B2"),
                              ("discharge_mw", "Discharge", COLORS["Battery"])):
        axes[1].step(x, np.r_[group[key], group[key].iloc[-1]], where="post",
                     label=label, color=color)
    axes[1].set(xlabel="Hours since line failure", ylabel="Power (MW)", ylim=(-1, None))
    axes[1].legend(frameon=False)
    save(fig, folder, "battery")


def sensitivity(summary: pd.DataFrame, folder: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(9, 6.5), layout="constrained")
    panels = [
        ("Battery initial charge", "Battery", ["SOC 25%", "SOC 100%"]),
        ("Battery duration at rated power", "Battery", ["Battery 2 h", "Battery 8 h"]),
        ("Solar resource", "Local solar", ["Solar availability 0.5×", "Solar availability 1.15×"]),
    ]
    for ax, (title, scenario, cases) in zip(axes.flat, panels):
        for case, style in zip([*cases, "Reference"], ("--", ":", "-")):
            data = summary.loc[(summary.scenario == scenario) & (summary.case == case)]
            ax.plot(data.duration_h, data.avoided_mwh_per_meur, style, marker="o",
                    label=case, color=COLORS[scenario])
        ax.set_title(title)
        ax.legend(frameon=False, fontsize=8)
    ax = axes[1, 1]
    for scenario in SCENARIOS[1:]:
        data = summary.loc[summary.scenario == scenario]
        ref = data.loc[data.case == "Reference"]
        low = data.loc[data.case == f"{scenario} cost 1.5×"]
        high = data.loc[data.case == f"{scenario} cost 0.5×"]
        ax.fill_between(ref.duration_h, low.avoided_mwh_per_meur, high.avoided_mwh_per_meur,
                        color=COLORS[scenario], alpha=0.16)
        ax.plot(ref.duration_h, ref.avoided_mwh_per_meur, marker=MARKERS[scenario],
                color=COLORS[scenario], label=scenario)
    ax.set_title("Capital cost ±50% per upgrade")
    ax.legend(frameon=False, fontsize=8)
    for ax in axes.flat:
        ax.set(ylim=(0, None), xticks=sorted(summary.duration_h.unique()))
    fig.supxlabel("Outage duration (h)")
    fig.supylabel("Avoided ENS (MWh per million 2022 EUR)")
    save(fig, folder, "sensitivity")


def plot(results: Path, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({
        "font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.alpha": 0.25, "axes.axisbelow": True,
        "pdf.fonttype": 42,
    })
    summary = pd.read_csv(results / "summary.csv")
    hourly = pd.read_csv(results / "hourly.csv")
    reference = summary.loc[summary.case == "Reference"]
    selected = hourly.loc[(hourly.case == "Reference") & (hourly.duration_h == 24)]
    topology(json.loads((results / "run.json").read_text()), folder)
    dispatch(selected, folder)
    battery(selected, folder)
    curves(reference, "ens_mwh", "Energy not served (MWh)", folder, "ens")
    curves(reference, "avoided_mwh_per_meur", "Avoided ENS (MWh per million 2022 EUR)",
           folder, "cost_efficiency")
    sensitivity(summary, folder)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    parser.add_argument("--output", type=Path, default=ROOT / "figures")
    args = parser.parse_args()
    plot(args.results, args.output)


if __name__ == "__main__":
    main()
