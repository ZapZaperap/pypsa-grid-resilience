# Study 2 · Infrastructure planning under uncertain disruptions

How does the preferred infrastructure portfolio change with the disruptions considered and with the use of expected or worst-case resilience? [Study 1](../single_outage/README.md) varied the duration of a single intertie outage and compared standalone upgrades. This study fixes the event horizon, chooses among portfolios before the event is known, and evaluates each portfolio against several disruptions.

## Physical model

![Five-bus network and candidate upgrades](figures/topology.png)

The study reuses the five-bus network, hourly profiles and operating costs from Study 1. The 280 MW western wind fleet serves the western hub load and supplies a city with 18 MW of gas generation and access to an existing 12 MW solar plant. Four 115 kV lines connect the baseline network. The optional bypass connects the wind bus directly to the city. Added PV is at the city bus in this study, so it remains accessible if the city feeder is lost. No baseline assets are changed.

Each event starts at 06:00 and lasts 24 hours. An out-of-service line is physically omitted, and the full demand remains present even when a bus is islanded. The battery starts with 36 MWh (60% of nameplate), has symmetric one-way efficiencies of $`\sqrt{0.85}`$, and can charge if connected generation can supply it. The model assumes perfect foresight during the event and no opportunity to charge beforehand in anticipation of a specific failure. There is no cyclic or terminal state-of-charge target.

### Event set

| Event | Weight | Mechanism |
|---|---:|---|
| Normal | 20% | Intact network and reference profiles |
| Intertie trip | 25% | Original intertie removed. A purchased bypass survives. |
| City feeder trip | 15% | East hub to city connection removed. The city loses access to eastern hub generation and imports except through an installed bypass. |
| Low wind | 15% | Wind profile scaled to 45% of reference with all purchased lines in service. |
| Intertie trip + low wind | 10% | The critical line fails while the western wind profile is at 45%. Available import energy can limit the bypass. |
| Both interties fail | 5% | Common-mode corridor disruption removes the critical line and any purchased bypass. |
| Heat stress | 10% | City load is 20% higher and the city feeder has 35% of its installed rating. |

Weights are illustrative and normalised within each expected-value evaluation. The normal case is included in the weighted event mix. These values do not estimate yearly event probabilities or annual ENS. Worst-case ENS includes every listed event, including common-mode failure when its illustrative weight is zero.

### Investment choices

| Upgrade | Fixed increment | Cost (million 2022 EUR) |
|---|---|---:|
| Tie | 35 MW independent passive bypass | 30 |
| Feeder | Add 40 MW to the city feeder rating | 10 |
| PV | 15 MW AC per block at the city, up to two blocks | 15 per block |
| Battery | 15 MW / 60 MWh | 15 |

The line and battery assumptions are inherited or scaled from Study 1. Its cost references and illustrative limitations apply here. The feeder coefficient is an illustrative uprating cost for an existing corridor. The uprate changes the thermal rating while holding reactance fixed and gives no benefit when the feeder is physically removed. In the heat event it increases the derated limit from 42 to 56 MW. Enumeration includes all $`2\times 2\times 3\times 2=24`$ combinations, with the no-investment portfolio included. Every combination is simulated once per event so dispatch results can be reused as the budget and prices change. The reference budget is €55 million. A cheaper portfolio can be selected when it reaches the same objective.

## Dispatch and planning objectives

For each fixed portfolio $x$ and realised event $s$, PyPSA minimises the operating cost over hourly generator outputs, load shedding, signed line flows and storage operation. The constraints used in [Study 1](../single_outage/README.md#optimisation) enforce nodal balances, generation availability, thermal ratings, Kirchhoff's voltage law and battery energy balance. Load shedding at each demand bus is capped at that hour's demand and costs 10,000 EUR/MWh. Gas costs 85 EUR/MWh, battery discharge costs 1 EUR/MWh, and renewable marginal costs are zero.

For $`ENS_s(x)`$ equal to the sum of unserved power over buses and hours, investment cost $`I(x)`$, budget $B$, and normalised weights $`p_s`$, the two outer objectives are

```math
\min_{x:I(x)\le B}\sum_s p_s ENS_s(x),
\qquad
\min_{x:I(x)\le B}\max_s ENS_s(x).
```

This has the structure of two-stage planning with recourse. The investment portfolio is common across scenarios, with event-dependent operational decisions after the disruption. Enumeration solves the outer decision over a finite candidate menu using independent continuous dispatch solves. This study has no shared capacity decision variables inside PyPSA. Numerical ties within $`10^{-5}`$ MWh are resolved by lower capital cost, then by portfolio label. Cost-resilience dominance requires an improvement in at least one dimension and no deterioration in any of the compared dimensions.

## Reproduce the study

Activate the CPython 3.14 environment described in the [project README](../README.md) and run from the project root.

```bash
python -m uncertainty_planning.run
python -m unittest discover -s tests -v
```

The first command runs both reference and sensitivity cases. To update portfolio rankings and sensitivities from the saved dispatch, run `python -m uncertainty_planning.planning`. Outputs under `uncertainty_planning/results/` include `scenario_ens.csv`, `hourly.csv`, `portfolios.csv`, `sensitivity.csv`, `ens_check.csv`, and `run.json`. The latter records the package versions, solver, scenario definitions and reference selections from the original run. Figures are written separately as PNG and PDF pairs. The inputs are deterministic and the HiGHS solves use one thread each.

The [analysis notebook](analysis_uncertainty_planning.ipynb) compares portfolios and regenerates the PNG and PDF figures. See the [project setup](../README.md#reproduce-the-results) for notebook execution.

## Results

Eighteen portfolios fit the reference budget. The two objectives select different portfolios and both have a least-cost minimiser at €45 million.

| Portfolio | Capital cost (million 2022 EUR) | Expected ENS (MWh) | Worst-case ENS (MWh) | Binding event for worst-case ENS |
|---|---:|---:|---:|---|
| No investment | 0 | 799.82 | 1,322.59 | City feeder trip |
| Bypass + 15 MW PV | 45 | **277.46** | 1,138.01 | Both interties fail |
| 30 MW PV + battery | 45 | 635.71 | **1,084.31** | City feeder trip |

Expected-ENS planning favours the bypass because it supplies the city after either individual line trip and helps in the heat event. The selected portfolio reduces weighted expected ENS by 522.36 MWh. Worst-case planning favours resources at the city bus because they keep serving some demand when the city loses both western paths or its inlet feeder. Its selected portfolio reduces worst-case ENS by 238.27 MWh relative to no investment. The battery adds 33.19 MWh of avoided ENS during the city feeder trip relative to PV alone, consistent with the discharge efficiency applied to 36 MWh of initial stored energy.

![ENS by event for every budget-feasible portfolio](figures/scenario_ens.png)

The standalone bypass costs €30 million and achieves 331.74 MWh expected ENS. Standalone 30 MW solar also costs €30 million and achieves 1,117.50 MWh worst-case ENS. The €45 million combinations improve the corresponding objectives, but the case for the additional spend depends on how decision makers value those reductions. An uprated feeder alongside the bypass and 15 MW PV adds €10 million and leaves both ENS metrics unchanged, so the cheaper portfolio dominates it. Adding the feeder to PV30 plus battery cuts heat-event ENS and expected ENS while leaving the worst case tied. Spending the full €55 million therefore improves some outcomes without improving the minimised worst case.

![Expected and worst-case ENS against capital expenditure](figures/cost_frontiers.png)

The always-closed bypass produces 2.98 MWh of ENS in the normal case, including in the expected-optimal portfolio. During three evening hours it is at its 35 MW limit, while the city feeder carries only 26.4–26.6 MW and the gas unit is at 18 MW. The parallel paths share flows according to their reactances, which prevents unrestricted rerouting to the original path. This result is an operating constraint of the specified topology. A normally open or switchable bypass would be a different design.

![Selected portfolios by disruption scenario](figures/objectives.png)

## Sensitivity

Budgets span €30–85 million. Common-mode weights span 0–50% with the other weights rescaled proportionally. Two scenario-set comparisons omit the common-mode failure or retain only the single-line trips. Bypass price varies by ±25% with other prices fixed. Each low-wind event is also solved with 30% and 65% of reference wind availability. Those two wind levels span more severe and milder resource shortages without changing the line failure definitions.

![Selected investment portfolios across the sensitivity cases](figures/sensitivity.png)

- **Event set versus weights.** Removing the common-mode event makes both objectives choose the bypass with 15 MW PV. Its worst-case ENS over the remaining events falls to 380.04 MWh. Keeping the event with zero expected weight preserves the original worst-case choice. Expected planning retains the bypass with 15 MW PV even when common-mode weight rises to 50% because the advantage in the other events still outweighs its common-mode deficit.
- **Budget and prices.** At a €30 million budget, the choices are the bypass alone and 30 MW PV alone. At a €70 million budget, both choices include a bypass, with the expected objective adding 15 MW PV and a battery and the worst-case objective adding 30 MW PV. The former has just 9.27 MWh lower expected ENS than the latter under these illustrative assumptions. Reducing the bypass price by 25% makes these same choices feasible at the reference budget. At an €85 million budget both objectives choose a bypass, 30 MW PV and battery for €75 million.
- **Wind severity.** Moving the low-wind multiplier from 45% to 30% or 65% changes expected ENS but leaves both selections unchanged. Neither low-wind event sets the worst case for the reference winners, and the bypass still offers large benefits when one line fails and western wind remains available.

## Validation and limitations

Each solve checks optimality, nodal power balance, line and generation limits, angle consistency, load bounds and battery energy balance. The runner checks that failed lines are absent and can carry no flow. It compares all reference-budget eligible cases with a second solve minimising only ENS to check the influence of operating costs. It also checks objective monotonicity when an uprate enlarges a rating, added solar or storage can idle, or a bypass is a bridge or is itself out of service. An always-closed bypass in the intact mesh changes phase-angle relationships, so a feasible-set inclusion argument does not apply there. The automated tests include direct comparisons between the no-investment portfolio and Study 1's intact and critical-trip dispatch.

The reported run completed 264 dispatch solves and 126 ENS-only cross-checks. Operating costs did not change ENS in the checked cases. All eight tests passed. PyPSA emitted the same future Linopy storage-semantics warning as in Study 1. The validated state-of-charge transitions include the first hour.

Results depend on the scenario catalogue, prescribed battery inventory, one time of day, assumed lossless flows, simplified upgrades and their prices. The system can dispatch surviving resources following a disruption. Actual restoration, correlated failures beyond those listed, the cost of charging before an event, and annual investment returns require additional modelling.

## Future work

- **Direct investment optimisation (Level 2).** Introduce common capacity variables and scenario-dependent dispatch in PyPSA/Linopy. Compare stochastic, robust or discrete investment formulations with the enumerated results.
- **Graph-theoretic vulnerability.** Compare bridge status, connectivity and edge betweenness with operational ENS and redispatch costs. Vary demand and available generation to see when structural metrics are predictive.
