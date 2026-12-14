# Study 4 · Level 2b discrete transmission investment

How does the option to build a passive backup line change resilience planning under expected and worst-case energy not served (ENS)? This study extends the [Level 2a coupled model](../continuous_planning/README.md) with one binary bypass investment. It uses the original five-bus network, the seven [Level 1 events](../uncertainty_planning/README.md#event-set), and 24 hours of scenario-dependent dispatch.

## Investment and operating policies

The planner chooses one scenario-independent solar capacity $S$ in MW, battery power $P$ in MW, battery stored energy $E$ in MWh, and a binary bypass decision $z$. The wind-to-city bypass has a 35 MW rating, 18 Ω reactance, and illustrative €30 million capital cost. At the reference, the budget in millions of illustrative 2022 EUR is

```math
S+0.40P+0.15E+30z\le 55.
```

The **always-closed** policy connects a built bypass in every event where the line survives. The **normally-open** policy connects a built and surviving bypass only when the original intertie or the city feeder is physically removed. It stays open under normal operation, low wind alone, and heat stress with the city feeder derated but intact. The common-mode event removes both interties under either policy. This is a deliberately conservative switching rule. It does not search for an optimal operational policy, and a congestion-triggered rule is a separate extension. Here line status is prescribed for the entire realised event, conditional on the investment. The model assumes dispatch is feasible on the resulting grid and does not simulate switching transients or reconnection procedures.

## Conditional power flow

The model creates one physical network copy per event. Failed original lines are omitted. An eligible optional bypass is represented by a passive PyPSA `Line`, so its signed flow enters the ordinary nodal balances. A normally-open or physically failed bypass is omitted for that event. This representation differs from a controllable transfer technology such as an HVDC link, whose dispatch need not follow the AC angles at its endpoints.

PyPSA 1.0.7 builds cycle constraints from the topology supplied when the model is created. A cycle matrix containing the optional bypass would remain in force when the binary variable is zero. The MILP removes that KVL block and replaces it with explicit phase-angle equations. Nodal balances, fixed thermal ratings, generation limits, and storage equations remain in PyPSA. This reproduces the standard lossless linear flow model for every fixed topology. [PyPSA linear power flow](https://docs.pypsa.org/v1.0.7/user-guide/linear-power-flow/)

With phase angles in milliradians and all AC buses at 115 kV, $`b_l=115^2/(1000x_l)`$ in MW/mrad. For each surviving original line $`l=(i,j)`$, enforce $`f_l=b_l(\theta_i-\theta_j)`$ and $`|f_l|\le F_l`$. For the eligible candidate, enforce

```math
-F_lz\le f_l\le F_lz,\qquad
-M_{l,s}(1-z)\le f_l-b_l(\theta_i-\theta_j)\le M_{l,s}(1-z).
```

**Angle references and bounds.** For each connected component of the graph containing the surviving original lines and any eligible candidate, select one reference bus and set its angle to zero. Bound each angle in that component by the sum of rated absolute angle drops on its edges, $`\sum_l F_l/b_l`$. Any realised component has a simple path from an anchor whose absolute drop is no larger than this sum. If turning off the candidate splits a potential component, the part without the reference can choose its own common offset. It can therefore be placed inside the envelope without changing any flow. Choosing separate fixed zero angles at both endpoints before knowing the build decision could instead restrict the connected solution.

When the bypass is off its flow is zero. If its endpoints are still connected through original lines, a shortest path weighted by rated angle drops gives an upper bound on the magnitude of the endpoint angle difference. Otherwise the sum of the two bus bounds is valid. Multiplying the appropriate bound by $`b_l`$ gives a scenario-specific $M$ in MW. The normal configuration at reference ratings gives $`M=(5\cdot150+12\cdot110+4\cdot120)/18=141.67`$ MW. The resulting constraints permit the flow–angle law only when the line is active and permit zero transfer through an open line. [Fisher, O’Neill and Ferris, Optimal Transmission Switching](https://pages.cs.wisc.edu/~ferris/papers/transmission.pdf)

## Objectives and dispatch

As in Level 2a, investment is common across events and recourse knows the realised event and its complete hourly profiles. The battery starts with 60% of installed energy unless varied in sensitivity. The battery can charge only from connected supply, with 85% round-trip efficiency and no terminal charge target.

The first solve minimises $`\sum_s p_s ENS_s`$ or minimises an epigraph $w$ with $`w\ge ENS_s`$ for all events. The second minimises capital expenditure while preserving that optimum within $`10^{-6}`$ MWh. With the resulting investments fixed, a third solve minimises the sum of ENS across events. A fourth pass minimises grid-side charge plus discharge while preserving **each event’s** ENS within $`10^{-6}`$ MWh. This removes artificial simultaneous operation without adding hourly binaries. Operating cost does not enter the planning objectives.

## Reproduce

From the project root with the existing environment active:

```bash
python -m mixed_integer_planning.run --pilot-only
python -m mixed_integer_planning.run --skip-pilot
python -m unittest discover -s tests -v
```

Running the study without flags runs the pilot and full study in sequence. The pilot uses Normal, Intertie trip and Both interties fail with renormalised original weights. The full model uses all seven, with the original weights in the reference case. The runner records chosen capacities, policy, line status, scenario ENS, hourly flows, big-M coefficients, enumeration, solve timings, node counts, and optimality gaps under `mixed_integer_planning/results/`. The solver uses one thread, feasibility tolerances of $`10^{-8}`$, zero relative MIP gap and $`10^{-8}`$ absolute MIP gap.

The [analysis notebook](analysis_mixed_integer_planning.ipynb) compares the reference portfolios, policies and sensitivities and regenerates the figures. See the [project setup](../README.md#reproduce-the-results) for notebook execution.

## Results

All reference optima spend €55 million. Expected planning buys the bypass under either policy, while worst-case planning spends the budget on solar.

| Policy and objective | Bypass | Solar (MW) | Battery (MW / MWh) | Expected ENS (MWh) | Worst-case ENS (MWh) |
|---|---|---:|---:|---:|---:|
| Always closed, expected | Built | 16.25 | 4.31 / 46.83 | **243.79** | 1,103.56 |
| Normally open, expected | Built | 16.74 | 3.35 / 46.14 | **289.08** | 1,100.58 |
| Either policy, worst-case | Unbuilt | 55.00 | 0 / 0 | 569.68 | **946.60** |

### Which event sets the worst case?

The table reports 24-hour ENS in MWh from the reference redispatch. Each portfolio has a single maximum. The no-bypass worst-case portfolio is identical under both operating policies.

| Disruption | Weight | Expected optimum, always closed | Expected optimum, normally open | Worst-case optimum, no bypass |
|---|---:|---:|---:|---:|
| Normal | 20% | 0.00 | 0.00 | 0.00 |
| Intertie trip | 25% | 269.07 | 269.93 | 876.36 |
| City feeder trip | 15% | 345.59 | 342.62 | **946.60** |
| Low wind | 15% | 210.80 | 211.32 | 251.46 |
| Intertie trip + low wind | 10% | 308.36 | 309.21 | 876.36 |
| Both interties fail | 5% | **1,103.56** | **1,100.58** | 876.36 |
| Heat stress | 10% | 70.50 | 525.54 | 394.34 |

**Both expected-optimal portfolios are limited by the common-mode loss.** The original intertie and bypass are both out, so western wind supplies zero MWh to the eastern island. The city feeder survives and delivers 82.03 MWh from existing eastern PV. The city gas plant runs at its 18 MW limit throughout, delivering 432 MWh. Added city PV delivers 111.09 or 114.44 MWh, and the battery delivers 25.90 or 25.52 MWh after losses, with no recharge. These resources fall well short of the city's 1,754.59 MWh demand. The low-wind multiplier is absent in this event. During the separate intertie trip with low wind, the surviving bypass still delivers about 794–798 MWh.

**The solar-only portfolio is limited by the city feeder trip.** With the feeder removed and no bypass, the city is electrically isolated from both western wind and the existing eastern PV. The original intertie remains connected elsewhere. The city serves 432 MWh from gas at its limit and 375.99 MWh from its 55 MW of added PV. The city PV output is limited by hourly availability, and the portfolio has no battery. In the common-mode case the feeder survives, so existing eastern PV can serve the city. That case sheds 876.36 MWh and ranks below the feeder trip.

**Severity and weight play different roles.** The expected objective rewards the bypass for preserving imports across the 50% combined weight on the intertie trip, feeder trip, and intertie trip with low wind. The common-mode event has just 5% weight, so its large ENS enters the weighted objective at that scale. The worst-case objective takes the largest ENS regardless of weight. Even after reoptimising local capacities for worst-case ENS with the bypass forced built, the native enumeration gives **1,069.65 MWh** under either policy, with both interties failing. Spending the full budget on city PV lowers the maximum to **946.60 MWh** under the same event set.

![Energy not served by event for the three reference portfolios](figures/reference_event_ens.png)

![Original and optimised transmission topology](figures/topology.png)

![Reference investment by planning objective and policy](figures/investments.png)

![Budget and resilience by policy](figures/budget_ens.png)

With always-closed operation, Level 2b lowers expected ENS by 33.67 MWh relative to the Level 1 €45 million bypass-plus-15-MW-PV benchmark. At equal €45 million budget it achieves 275.35 MWh, 2.11 MWh below that benchmark. Level 2b cuts expected ENS by 324.96 MWh compared with the Level 2a no-bypass optimum at €55 million, and the worst-case result reproduces Level 2a. The comparison figure fixes the named Level 1 portfolio in both panels. Level 1's unrestricted worst-case winner was PV30 plus battery at 1,084.31 MWh.

![Fixed Level 1 comparison and Level 2a and 2b optima](figures/study_comparison.png)

The bypass-only benchmark reproduces Level 1's **2.98 MWh normal-operation shedding** under always-closed operation. At 18:00 the bypass reaches 35 MW, while the original feeder carries 26.4 MW. Opening the bypass permits 63.0 MW through the original feeder and removes shedding for the event. The optimised always-closed reference portfolio has enough local resources to eliminate this normal-case ENS. Its advantage across the event mix comes mainly from heat stress, with 70.50 MWh ENS under always-closed operation versus 525.54 MWh under normally-open operation. The conservative rule keeps the bypass open while the original feeder is derated.

![Normal-operation flows for the same bypass-only investment under both policies](figures/policy_power_flow.png)

## Sensitivity

The budget cases use €30, €45, €70 and €85 million alongside the €55 million reference. Common-mode weights rise from 5% to 20% or 50%, with the other weights rescaled proportionally. The bypass, solar, or battery cost assumptions rise by 25% in separate cases. The line-physics sensitivity increases bypass reactance from 18 Ω to 27 Ω while retaining its 35 MW rating. The battery starting fraction also falls from 60% to 30% and 0%.

The build decision holds across these tested ranges. The local mix changes. For example, increasing common-mode weight to 50% replaces the expected portfolio’s storage with 25 MW of PV under both policies. An empty starting battery reduces expected-optimal storage energy to 18.80 MWh when always closed and 4.44 MWh when normally open. Raising the bypass reactance lowers always-closed expected ENS from 243.79 to 236.51 MWh. The reoptimised heat-stress dispatch reaches zero ENS because the higher reactance changes how flows are shared between the two available routes. The normally-open result is unchanged by that reactance change because the bypass operates there only as a bridge during the selected contingencies.

![Sensitivity of ENS and the build decision](figures/sensitivity.png)

## Validation and limitations

The native benchmark constructs separate networks with the bypass physically present or absent and leaves PyPSA’s original KVL formulation active. It independently optimises continuous investments in each fixed-build configuration. The runner compares primary ENS and the secondary capital cost across the complete binary enumeration for the pilot and both full reference policies. It also checks fixed Level 1 portfolios and the no-build optimum against saved Level 1 and Level 2a outputs when available.

All four pilot and four full reference comparisons matched exhaustive enumeration. Fourteen fixed-portfolio event results reproduced Level 1, and the no-build objectives reproduced Level 2a. All twelve automated tests passed. The full run completed 52 configurations and 208 MILP solve stages, with reported relative gaps of zero. The primary solver pass took 0.10–0.52 seconds across the full configurations. Running the sweep with three worker processes and one HiGHS thread per process took approximately 13 minutes 30 seconds wall-clock including the native benchmarks. The cleanup pass removed simultaneous battery charging and discharging above the validation tolerance without materially altering ENS.

This study uses one illustrative candidate and event set. A rerouting benefit or penalty follows from the modelled passive flow equations, and does not establish feasibility of a real switching procedure. The event weights do not estimate yearly reliability. [Graph-theoretic vulnerability analysis](../uncertainty_planning/README.md#future-work) remains a separate future study.
