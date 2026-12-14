# Study 3 · Level 2a continuous investment optimisation

How should a planner size local solar and battery power and energy before knowing which disruption will occur? This study extends the [Level 1 enumeration](../uncertainty_planning/README.md) to continuous investments. It holds the original five-bus transmission infrastructure fixed and uses the same seven 24-hour events, profiles, and illustrative weights. The two previous studies retain their existing investment and bypass assumptions.

## Physical scenarios

Each event starts at 06:00. A line failure physically removes the line from that event's topology. The heat case retains its feeder derating and higher city demand. Local solar is installed at the city bus and sees the same availability profile as existing PV. The absent bypass and unchanged feeder rating match the subset of Level 1 portfolios with neither transmission investment.

| Event | Reference weight |
|---|---:|
| Normal | 20% |
| Intertie trip | 25% |
| City feeder trip | 15% |
| Low wind | 15% |
| Intertie trip + low wind | 10% |
| Both interties fail | 5% |
| Heat stress | 10% |

With no bypass in the installed grid, intertie trip and both-interties-fail remove the same installed line and share the same profiles. They are retained for comparison with Level 1 and together contribute $`0.30\,ENS_{\rm trip}`$ to reference expected ENS. Duplicating the event does not change a maximum over events. The intertie-trip-plus-low-wind event still changes western wind availability. The weights represent an illustrative event mix, so the weighted result has units of MWh per modelled event.

## Two-stage LP

The shared first-stage vector is $`x=(S,P,E)\ge 0`$, with $S$ in MW of solar, $P$ in MW of bidirectional AC battery power, and $E$ in MWh of stored energy. Reference investment in millions of 2022 EUR obeys

```math
I(x)=1.00S+0.40P+0.15E\le 55.
```

These illustrative coefficients match Level 1. In particular, its 15 MW / 60 MWh battery costs €15 million. See [Study 1's technology references](../single_outage/README.md#cost-and-technology-references). There is no prescribed duration ratio in the main LP.

The second-stage variables are scenario-dependent generation, load shedding, signed line flows, battery charging and discharging, and stored energy. Each event's recourse has perfect foresight over its own 24 hours. PV obeys $`0\le p^{\rm PV}_{s,t}\le a_{s,t}S`$. The physical power balances, thermal limits, and cycle-based Kirchhoff constraints use PyPSA's standard formulation.

With grid-side charge $c$ and discharge $d$, 85% round-trip efficiency and one-hour steps,

```math
0\le c_{s,t},d_{s,t}\le P,\qquad
e_{s,t}=e_{s,t-1}+\sqrt{0.85}\,c_{s,t}\Delta t
-d_{s,t}\Delta t/\sqrt{0.85},\qquad
0\le e_{s,t}\le E,\quad e_{s,-1}=fE.
```

The starting fraction $f$ is 60% in the reference, with 30% and 0% sensitivities. The same fraction applies to every event. Installed energy capacity therefore brings a larger pre-event energy inventory when $`f>0`$. No advance charging is scheduled. There is no target for terminal energy and no cost for the pre-event inventory. Once the event starts, charging draws electricity through the local nodal balance.

Let $`ENS_s=\sum_{b,t}u_{s,b,t}\Delta t`$, where $`0\le u_{s,b,t}\le D_{s,b,t}`$. The first solve minimises either

```math
\sum_s p_s ENS_s
\quad\text{or}\quad
z\ \text{subject to }z\ge ENS_s\quad\forall s.
```

The second solve minimises $`I(x)`$ while keeping the primary objective within $`10^{-6}`$ MWh of its optimum. The third fixes the chosen capacities and minimises the sum of event ENS. This obtains minimum ENS for every event, including events with slack in the minimax solution. No operating costs enter these LP objectives. Exact hourly dispatch may be non-unique. HiGHS uses one thread and primal and dual feasibility tolerances of $`10^{-8}`$. Validation uses an absolute tolerance of $`10^{-5}`$.

### Implementation

The deterministic equivalent is one PyPSA network containing seven electrically separate copies of the event networks built from Level 1. Each copy's failed lines are removed before PyPSA creates flow equations, so its cycle basis matches the actual topology. The installed PyPSA 1.0.7 KVL builder uses a topology by investment period. Separate physical copies let it build the right constraints for each event using the standard deterministic LP machinery. [PyPSA stochastic optimisation documentation](https://docs.pypsa.org/v1.0.7/user-guide/optimization/stochastic/)

Each copy contains an extendible PV generator, a `Store` and two one-way `Link` components. Linopy equates local capacity variables to the single shared investment vector, with discharge-link input capacity multiplied by its efficiency to give grid-side power. A fixed-output first-hour injection into the storage bus represents $fE$ of pre-existing energy. Zero standing loss and the store balance carry the remaining energy forward. No line or link connects different event copies.

## Reproduce

From the project root with the [existing environment](../README.md) active:

```bash
python -m continuous_planning.run
python -m unittest discover -s tests -v
```

The runner records solutions, event ENS, hourly schedules, Level 1 benchmarks and metadata under `continuous_planning/results/`. Plotting reads those files and writes PNG and PDF versions to `continuous_planning/figures/`. The benchmarks are regenerated with Level 1's fixed-capacity battery representation. The runner also compares them with the saved Level 1 reference if that file is present.

The [analysis notebook](analysis_continuous_planning.ipynb) compares the saved solutions and exports PNG and PDF figures. See the [project setup](../README.md#reproduce-the-results) for notebook execution.

## Results

Both reference solutions spend €55 million. The table shows both objectives evaluated after fixing the selected investments and re-dispatching each event.

| Portfolio | Solar (MW) | Battery (MW / MWh) | Cost (million EUR) | Expected ENS (MWh) | Worst-case ENS (MWh) |
|---|---:|---:|---:|---:|---:|
| Level 1, same grid, best for either objective | 30.00 | 15.00 / 60.00 | 45.00 | 635.71 | 1,084.31 |
| Level 2a, expected optimum | 51.34 | 1.56 / 20.24 | 55.00 | **568.75** | 960.41 |
| Level 2a, worst-case optimum | 55.00 | 0 / 0 | 55.00 | 569.69 | **946.60** |

The city feeder trip is the worst event for both optima. Its isolated city can still use the added solar and gas. At this budget, spending the marginal dollar on PV best reduces the binding event's ENS. The expected solution instead uses a little storage to improve the weighted result across events. The change is only **0.94 MWh of expected ENS** relative to the all-solar solution, at the cost of **13.81 MWh higher worst-case ENS**. That is a small expected gain under illustrative costs, weights and initial charge.

![Reference investment capacities](figures/capacities.png)

Relative to the best comparable Level 1 portfolio, continuous sizing improves the targeted metrics by **66.96 MWh expected** and **137.71 MWh worst-case** at the same budget ceiling. Level 1 spends €45 million and cannot buy more than 30 MW of PV on the comparable fixed grid. The difference therefore includes both the larger candidate range and use of more of the budget. At an equal €45 million spend, continuous sizing chooses 45 MW of PV and still improves the two metrics by 31.40 and 69.35 MWh. The unrestricted Level 1 portfolios that include transmission investments have a different feasible set.

![Expected and worst-case ENS over the capital budget](figures/budget_ens.png)

![Expected and worst-case performance of the solutions across budgets](figures/tradeoff.png)

![Reference investment choices compared with the Level 1 portfolios](figures/level1_comparison.png)

## Sensitivity

The budget sweep includes 0, 15, 30, 45, 55, 70 and 85 million EUR. The common-mode weight rises to 20% or 50%, with the other weights rescaled proportionally. Solar or both battery cost coefficients rise by 25% in separate cases. Starting charge sensitivity uses 0%, 30% and 60%.

- At 0% and 30% initial charge, both objectives select 55 MW of PV and no storage at the reference budget. A 25% increase in battery cost has the same effect. Raising solar cost 25% makes both objectives select 44 MW of PV and no storage at that budget.
- Raising the common-mode weight also raises the combined weight of the two equivalent intertie failures, from 30% to about 41% or 63%. The expected optimum shifts towards more PV and less battery energy, reaching 54.17 MW solar and 3.19 MWh of storage at the highest weight. The worst-case portfolio is unchanged because its event set stays fixed.
- The reference expected solution's nominal $`E/P`$ is **13.02 hours**, or about **7.20 hours at rated AC discharge** from the specified 60% start after losses, with no recharge. This is a long-duration design compared with Level 1's four-hour battery. It is physically possible in the energy balance, but extrapolates the illustrative linear battery costs beyond the reference package. At budgets of €70 million and €85 million the worst-case solution also buys storage, at nominal durations of 2.87 and 3.48 hours.

![Investment mix across sensitivity cases](figures/sensitivity.png)

## Validation and limitations

The runner verifies that the local capacity constraints reference the shared LP variables and that the solved local capacities agree with the shared vector in every event. It checks nodal balance, line and generator bounds, failed-line absence, load limits, storage dynamics, ENS, budget compliance, and nested-budget objective monotonicity. The reference capacities are also evaluated in separate Level 1-style dispatch solves. Fixed Level 1 capacities are checked in both representations and against saved ENS where available. Comparisons use only the six Level 1 portfolios with the same transmission infrastructure.

The completed run solved 26 three-pass planning cases, six fixed-capacity coupled benchmarks and 56 independent dispatch checks in approximately 8 minutes 29 seconds. All ten tests passed. PyPSA emitted its existing Linopy warning about future storage indexing semantics. The first-hour inventory and energy-balance checks passed under the pinned versions.

The grid is synthetic and the model assumes surviving equipment can operate during an outage. The investment menu allows continuous sizing and does not model vendor increments, site limits, outage probabilities, or long-run charging costs. An independently sized battery can have a long nominal $`E/P`$ duration because the model values initial inventory and the ability to spread discharge over the event.

The linear battery model permits simultaneous charge and discharge. The ENS-only redispatch selected six such hours across 4,368 saved scenario-hours, all outside the reference cases. These schedules satisfy the energy balance, but hourly operation is non-unique and does not predict inverter behaviour. A further fixed-capacity dispatch pass that preserves each event's ENS and penalises throughput could remove unnecessary cycling.

## Future work

Level 2b could add discrete investments in transmission and study normally-open operating policies. The [graph-theoretic vulnerability study](../uncertainty_planning/README.md#future-work) remains a separate future extension.
