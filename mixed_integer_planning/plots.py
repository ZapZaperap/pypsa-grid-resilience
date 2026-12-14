"""Reproduce the Level 2b figures from saved dispatch and planning results."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.config import BUSES, LINES
from src.plotting import diagram_buses, save

from .config import POLICIES, ROOT

COLORS = ("#0072B2", "#A74C16")
METRICS = ("expected_ens_mwh", "worst_ens_mwh")
LABELS = ("Expected", "Worst-case")


def draw_grid(ax, status, flows=None):
    buses = diagram_buses(BUSES)
    for name, (bus0, bus1, _, _) in LINES.items():
        _, x0, y0 = buses[bus0]
        _, x1, y1 = buses[bus1]
        state = status if name == "Bypass" else "Closed"
        color = ("#0072B2" if state == "Closed" else "#888888") if name == "Bypass" else "#555555"
        ax.plot([x0, x1], [y0, y1], color=color, linestyle="-" if state == "Closed" else "--", lw=1.6)
        if flows is not None and abs(flows[f"flow_{name}_mw"]) > 0.05:
            forward = flows[f"flow_{name}_mw"] > 0
            start, end = (0.44, 0.58) if forward else (0.58, 0.44)
            ax.annotate("", (x0 + end * (x1 - x0), y0 + end * (y1 - y0)),
                        (x0 + start * (x1 - x0), y0 + start * (y1 - y0)),
                        arrowprops=dict(arrowstyle="-|>", color=color, lw=1.4))
        if flows is not None or name == "Bypass":
            value = 0 if flows is None else flows[f"flow_{name}_mw"]
            label = state if flows is None else (f"{value:+.1f} MW" if abs(value) >= 0.05 else "0.0 MW")
            if name == "Bypass":
                label = f"Bypass · {state}" if flows is None else f"Bypass · {state} · {label}"
            shift = {"Bypass": (0, 0.13), "Solar feeder": (0.32, 0),
                     "West feeder": (-0.17, -0.21), "City feeder": (0.30, -0.20)}
            dx, dy = shift.get(name, (0, 0.12))
            ax.text((x0 + x1) / 2 + dx, (y0 + y1) / 2 + dy, label,
                    color=color, ha="center", va="center", fontsize=8)
    for bus, (_, x, y) in buses.items():
        ax.scatter(x, y, color="#263746", s=20, zorder=3)
        bottom = bus.endswith("hub") or bus == "Solar"
        label = "East solar" if bus == "Solar" else bus
        ax.text(x - 0.08 if bus == "East hub" else x, y - 0.1 if bottom else y + 0.12, label,
                ha="right" if bus == "East hub" else "center",
                va="top" if bottom else "bottom", fontsize=8)
    ax.set(xlim=(-0.55, 4.55), ylim=(-1.25, 1.48))
    ax.set_axis_off()


def topology(reference, folder):
    fig, axes = plt.subplots(1, 3, figsize=(10, 2.6), layout="constrained")
    draw_grid(axes[0], "Not built")
    axes[0].set_title("Original grid")
    for ax, objective, title in zip(axes[1:], ("expected", "worst"), LABELS):
        fixed = reference.loc[reference.policy.eq(POLICIES[0]) & reference.objective.eq(objective)]
        draw_grid(ax, "Closed" if fixed.built.iloc[0] else "Not built")
        ax.set_title(f"{title} optimum · always closed")
    save(fig, folder, "topology")


def power_flow(data, folder):
    closed = data.loc[data.policy == POLICIES[0]]
    hour = int(closed.loc[closed["generator_Shed City_mw"].idxmax(), "hour"])
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 3), layout="constrained")
    for ax, policy in zip(axes, POLICIES):
        row = data.loc[data.policy.eq(policy) & data.hour.eq(hour)].iloc[0]
        draw_grid(ax, "Closed" if row.active else "Open", row)
        ax.set_title(f"{policy} · city shedding {max(0.0, row['generator_Shed City_mw']):.2f} MW")
    fig.suptitle(f"Normal operation · bypass-only portfolio · hour {hour} after 06:00", fontsize=10)
    save(fig, folder, "policy_power_flow")


def investments(reference, folder):
    columns = ("built", "solar_mw", "battery_mw", "battery_mwh")
    labels = ("Bypass built", "Solar (MW)", "Battery power (MW)", "Battery energy (MWh)")
    fig, axes = plt.subplots(1, 4, figsize=(9.4, 3), layout="constrained")
    x = np.arange(2)
    for ax, column, label in zip(axes, columns, labels):
        for i, (policy, color) in enumerate(zip(POLICIES, COLORS)):
            data = reference.loc[reference.policy == policy].set_index("objective")
            ax.bar(x + (i - 0.5) * 0.34, data.loc[["expected", "worst"], column],
                   width=0.33, color=color, label=policy)
        ax.set(xticks=x, xticklabels=LABELS, ylabel=label)
    axes[0].set(yticks=[0, 1], ylim=(0, 1.15))
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper center", ncols=2, frameon=False)
    save(fig, folder, "investments")


def objectives(results, comparison, folder):
    fig, axes = plt.subplots(1, 2, figsize=(8.5, 3.4), layout="constrained")
    budgets = results.loc[results.case.eq("Reference") | results.case.str.startswith("Budget ")]
    for ax, objective, metric, label in zip(axes, ("expected", "worst"), METRICS, LABELS):
        for policy, color, style in zip(POLICIES, COLORS, ("o-", "x--")):
            data = budgets.loc[budgets.policy.eq(policy) & budgets.objective.eq(objective)].sort_values("budget")
            ax.plot(data.budget, data[metric], style, color=color, label=policy)
        level2a = comparison.loc[comparison.objective.eq(objective)].iloc[0].level2a_ens_mwh
        ax.scatter(55, level2a, marker="D", color="#333333", label="Level 2a at €55M")
        ax.set(ylabel=f"{label} ENS (MWh)", ylim=(0, 1.08 * max(level2a, budgets[metric].max())))
    fig.supxlabel("Budget (million 2022 EUR)")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper center", ncols=3, frameon=False)
    save(fig, folder, "budget_ens")


def benchmarks(reference, comparison, ledger, events, folder):
    fig, axes = plt.subplots(1, 2, figsize=(8.2, 3.4), layout="constrained")
    weights = events.query(
        "case == 'Reference' and policy == 'Always closed' and objective == 'expected'"
    )[["event", "weight"]]
    event = ledger.loc[ledger.portfolio.eq("Tie + PV15")].merge(weights, on="event")
    for ax, objective, metric, title in zip(axes, ("expected", "worst"), METRICS, LABELS):
        tied = ((event.native_ens_mwh * event.weight).sum()
                if objective == "expected" else event.native_ens_mwh.max())
        level2a = comparison.loc[comparison.objective.eq(objective)].iloc[0].level2a_ens_mwh
        rows = reference.loc[reference.objective.eq(objective)].set_index("policy")
        ax.bar(["Level 1\nTie + PV15", "Level 2a", "Level 2b\nClosed", "Level 2b\nOpen"],
               [tied, level2a, *rows.loc[list(POLICIES), metric]],
               color=["#888888", "#555555", *COLORS])
        ax.set(ylabel=f"{title} ENS (MWh)")
    save(fig, folder, "study_comparison")


def sensitivity(results, folder):
    data = results.loc[~results.case.str.startswith("Budget ")]
    positions = {case: i for i, case in enumerate(data.case.drop_duplicates())}
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(9, 5.2), layout="constrained")
    for ax, objective, metric, title in zip(axes, ("expected", "worst"), METRICS, LABELS):
        for policy, color, shift in zip(POLICIES, COLORS, (-0.12, 0.12)):
            rows = data.loc[data.policy.eq(policy) & data.objective.eq(objective)]
            for built, marker in ((0, "x"), (1, "o")):
                group = rows.loc[rows.built == built]
                ax.scatter(group[metric], group.case.map(positions) + shift, color=color, marker=marker,
                           label=f"{policy} · {'build' if built else 'no build'}")
        ax.set(xlabel=f"{title} ENS (MWh)", xlim=(0, 1.06 * data[metric].max()),
               yticks=list(positions.values()), yticklabels=list(positions))
        ax.grid(axis="y", alpha=0.22)
    axes[0].invert_yaxis()
    handles, labels = axes[-1].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper center", ncols=2, frameon=False, fontsize=8)
    save(fig, folder, "sensitivity")


def reference_events(events, folder):
    rows = events.loc[events.case.eq("Reference")]
    series = (
        ("Always closed", "expected", "Expected · always closed", COLORS[0]),
        ("Normally open", "expected", "Expected · normally open", COLORS[1]),
        ("Always closed", "worst", "Worst-case · no bypass", "#555555"),
    )
    order = rows.event.drop_duplicates()
    x = np.arange(len(order))
    fig, ax = plt.subplots(figsize=(8.5, 3.8), layout="constrained")
    for i, (policy, objective, label, color) in enumerate(series):
        selected = rows.loc[rows.policy.eq(policy) & rows.objective.eq(objective)]
        values = selected.set_index("event").loc[order, "ens_mwh"]
        positions = x + (i - 1) * 0.25
        ax.bar(positions, values, width=0.24, color=color, label=label)
        peak = int(np.argmax(values.to_numpy()))
        ax.scatter(positions[peak], values.iloc[peak] + 30, marker="v", color=color, s=22)
    ax.set(ylabel="Energy not served (MWh)", xticks=x, xticklabels=order,
           ylim=(0, 1.12 * rows.ens_mwh.max()))
    plt.setp(ax.get_xticklabels(), rotation=23, ha="right")
    fig.legend(*ax.get_legend_handles_labels(), loc="outside upper center", ncols=3,
               frameon=False, fontsize=8)
    save(fig, folder, "reference_event_ens")


def plot(results: Path, folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 9, "pdf.fonttype": 42, "axes.spines.top": False,
                         "axes.spines.right": False})
    solutions = pd.read_csv(results / "solutions.csv")
    reference = solutions.loc[solutions.case == "Reference"]
    comparison = pd.read_csv(results / "comparison.csv")
    topology(reference, folder)
    power_flow(pd.read_csv(results / "normal_policy_dispatch.csv"), folder)
    investments(reference, folder)
    objectives(solutions, comparison, folder)
    ledger = pd.read_csv(results / "level1_checks.csv")
    events = pd.read_csv(results / "event_ens.csv")
    benchmarks(reference, comparison, ledger, events, folder)
    reference_events(events, folder)
    sensitivity(solutions, folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    parser.add_argument("--output", type=Path, default=ROOT / "figures")
    args = parser.parse_args()
    plot(args.results, args.output)
