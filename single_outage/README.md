# Electricity grid resilience with PyPSA

How does the duration of a transmission outage affect the relative effectiveness and cost-efficiency of a redundant line, local solar PV, and battery storage? This synthetic study compares fixed investments under one specified line failure. Each configuration uses hourly linear optimal power flow with PyPSA and HiGHS.

## Reproduce the study

Use CPython 3.14. Run these commands from the project root.

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-notebooks.txt
python -m single_outage.experiments
python -m unittest discover -s tests -v
```

In a new shell, run `source .venv/bin/activate` to reuse the environment. The verified run used Python 3.14.10, PyPSA 1.0.7, Linopy 0.10.1 and HiGHS 1.16.1 with one thread. The profiles are deterministic and require no downloaded data. [Run metadata](results/run.json) records the software versions, solver settings and network geometry. The [event summary](results/summary.csv), [hourly dispatch](results/hourly.csv), and [healthy-grid check](results/intact_baseline.csv) are saved in `single_outage/results/`. Open the [analysis notebook](analysis_single_outage.ipynb) to review the tables and regenerate the PNG and PDF figures. See the [project setup](../README.md#reproduce-the-results) for notebook execution.

Edit [the model configuration](../src/config.py) for equipment and cost assumptions. [Network construction](../src/network.py) defines profiles and topology, [dispatch](../src/dispatch.py) solves and checks the physical model, and [the experiment runner](experiments.py) defines the reference grid and sensitivity cases.

## Network and experiment design

![Five-bus network with the failed critical line and three possible upgrades](figures/topology.png)

The western region contains the wind bus and a small load at the west hub. The east has a hub, a solar bus and a city bus with most of the demand and existing gas generation. The four baseline lines are rated at 150 MW (wind to west hub), 110 MW (critical intertie), 120 MW (east hub to city), and 60 MW (solar to east hub). All buses are at 115 kV. Series reactances in that order are 5, 12, 4 and 6 Ω. The bypass uses 18 Ω. Resistance is one-tenth of reactance as a line attribute. Dispatch uses the lossless linear approximation and unity power factor for interpreting the line ratings in MW.

Every event starts at 06:00 on the same synthetic day and lasts 6, 12, 24 or 48 hours. Shorter windows are exact prefixes of the longer ones. In the baseline, physically omitting the critical intertie leaves two balanced islands. In the redundancy case, the added wind-to-city line keeps the regions connected. Each simulation starts at failure and ends at the specified duration. Dispatch has perfect foresight of demand and availability within that window. The healthy baseline is solved separately as a supply adequacy check.

| Case | Upgrade | Incremental cost (million 2022 EUR) |
|---|---|---:|
| Baseline | Existing plant and surviving lines | 0 |
| Redundancy | Independent 35 MW bypass from wind bus to city | 30 |
| Local solar | Add 30 MW AC of PV at the eastern solar bus | 30 |
| Battery | Add 30 MW of charge and discharge power and 120 MWh of stored energy at the city | 30 |

Western demand is a daily sinusoid of 13 ± 2 MW peaking at 17:00. City demand is a 72 MW base, a daily 9 MW harmonic peaking at 18:00 and a 5 MW Gaussian morning bump centred at 08:00 with a 3-hour scale. The 280 MW wind fleet has a capacity factor of 0.48 plus sinusoidal variations of amplitudes 0.14 and 0.06 and periods of 36 and 15 hours. Existing eastern generation is 12 MW AC of PV and 18 MW of dispatchable gas. PV follows a half sine from 06:00 to 18:00, with peaks of 0.90 and 0.63 per unit on the first and second day. All renewable marginal costs are zero. Gas costs €85/MWh, battery discharge costs €1/MWh, and shedding costs €10,000/MWh. These are illustrative dispatch inputs. The first 200 MW wind assumption yielded shedding even with the critical line intact. The wind increase was chosen to make the intact 48-hour baseline adequate before comparing the upgrades.

The battery begins at 60% of nameplate energy (72 MWh), with symmetric charge and discharge efficiencies of $`\sqrt{0.85}`$, zero standing loss and a free terminal state of charge. The batteries studied can charge from any physically available generation, including existing eastern PV or gas in the island. Since demand exceeds that island's generation at all reference hours, the battery has no surplus to charge from in the reference run. There is no pre-event dispatch or cyclic storage constraint. The energy present at failure is assumed to have been acquired before the event, and its acquisition cost falls outside the event objective.

### Cost and technology references

- The [2024 Annual Technology Baseline for utility-scale batteries](https://atb.nlr.gov/electricity/2024/utility-scale_battery_storage) uses 85% round-trip efficiency and gives a four-hour system as its reference configuration. The study's illustrative capital coefficients are €400/kW of inverter power and €150/kWh of stored energy, giving €1,000/kW for the four-hour system.
- The study uses an illustrative €1,000/kW AC for local PV. The ATB benchmark for a larger US utility-scale reference plant provides technology context. The study's EUR assumption is independent of that quoted price. [2024 Annual Technology Baseline for utility-scale PV](https://atb.nlr.gov/electricity/2024b/2023/utility-scale_pv)
- The bypass is an illustrative €30 million short independent circuit project including termini. No route length, permitting or site estimate is assumed. The U.S. transmission planning study shows that circuit costs vary with voltage and right-of-way. [U.S. DOE National Transmission Planning Study, Chapter 3](https://www.energy.gov/sites/default/files/2024-10/NationalTransmissionPlanningStudy-Chapter3.pdf#page=89)

## Optimisation

At each hour $t$, the variables are real generation $`p_{g,t}`$, demand shortfall $`u_{b,t}`$, signed branch flow $`f_{\ell,t}`$, battery charging $`c_t`$, discharging $`d_t`$, and stored energy $`e_t`$. With hourly duration $`\Delta t=1`$ h, the operating objective is

```math
\min \sum_t \Delta t \left(\sum_g C_g p_{g,t}
 + 10{,}000\sum_b u_{b,t} + C_{\rm batt}d_t\right).
```

Using an incidence matrix $K$ with +1 at a line's sending endpoint and −1 at its receiving endpoint, each bus balances injections and outgoing flows.

```math
\sum_{g\in b}p_{g,t}+u_{b,t}
 +\mathbf{1}_{b=\mathrm{City}}(d_t-c_t)-D_{b,t}
 = \sum_{\ell}K_{b\ell}f_{\ell,t}.
```

Generation obeys $`0\le p_{g,t}\le a_{g,t}P_g`$ and shedding obeys $`0\le u_{b,t}\le D_{b,t}`$. Gas is continuously available with zero minimum output. Lines obey $`|f_{\ell,t}|\le F_\ell`$ and Kirchhoff's voltage law, equivalent to $`f_\ell=(\theta_{\rm from}-\theta_{\rm to})/x_{\ell,\rm pu}`$ in compatible base units. PyPSA enforces the cycle form of this constraint. The battery evolves as

```math
 e_t=e_{t-1}+\Delta t(\eta_c c_t-d_t/\eta_d),
 \qquad 0\le e_t\le E,\quad 0\le c_t,d_t\le P.
```

The implementation uses PyPSA `Line`, `Load`, `Generator` and `StorageUnit` components. Shedding is a high-cost generator capped by the actual hourly load at its bus. There is no mutually exclusive charge/discharge binary. Positive losses and a discharge cost remove useful cycling under the assumed costs and free curtailment. Each run solves dispatch for a fixed outage topology. Capacity expansion would co-optimise asset sizes, and security-constrained LOPF secures a common base dispatch against a list of contingencies. Here, each realised topology gets its own dispatch and the event horizon determines how much stored energy can help. [PyPSA security-constrained LOPF example](https://docs.pypsa.org/v1.0.7/examples/scigrid-sclopf/)

## Results

ENS is $`\sum_{b,t}u_{b,t}\Delta t`$ in MWh. Avoided ENS is baseline ENS minus intervention ENS at the same duration and common assumptions. Dividing by incremental investment gives MWh avoided per million 2022 EUR for one event. An investment's annual or lifetime value would also depend on outage likelihood, duration distributions, asset life, recharge costs and the economic value of lost load.

| Outage (h) | Baseline ENS (MWh) | Redundancy ENS (MWh) | Local solar ENS (MWh) | Battery ENS (MWh) |
|---:|---:|---:|---:|---:|
| 6 | 271.90 | 61.90 | 182.86 | 205.52 |
| 12 | 580.44 | 160.44 | 375.35 | 514.06 |
| 24 | 1,240.55 | 400.55 | 1,035.47 | 1,174.17 |
| 48 | 2,505.71 | 825.71 | 2,157.07 | 2,439.33 |

Redundancy leads on both measures at every tested reference duration. The bypass carries 35 MW throughout, so it avoids 210 to 1,680 MWh, or 7 to 56 MWh avoided per million EUR. Solar avoids 89.04 MWh at 6 hours and 348.64 MWh at 48 hours. Its avoided energy is the same at 12 and 24 hours (205.08 MWh) because the additional hours are dark. The battery avoids 66.38 MWh at each duration, or 2.21 MWh per million EUR, as its initial 72 MWh yields 66.38 MWh after discharge losses.

![Energy not served versus outage duration](figures/ens.png)

![Avoided energy not served per unit of investment](figures/cost_efficiency.png)

![Eastern dispatch and bypass line flow during the 24-hour outage](figures/dispatch.png)

![Battery stored energy and charge and discharge over the 24-hour event](figures/battery.png)

The battery dispatch is one of several equivalent optima. Unserved energy has the same penalty in each hour, and the island has deficits throughout, so moving a discharge between deficit hours can leave both the objective and ENS unchanged. Individual dispatch pulses depend on the solver's choice among equivalent schedules.

## Sensitivity

The initial charge cases use 25% and 100% as a partially charged and a fully charged state. Storage duration varies from 2 to 8 hours at fixed power and with the energy component of capital cost updated. Solar availability falls to 50% of the reference profile or increases to 115%, capped at nameplate. Both existing and new PV see the same resource in those cases, and the comparator uses the baseline with matching weather. Capital costs vary individually by ±50% to show the effect of uncertain project costs on ranking. This changes the denominator while holding dispatch fixed.

- **Initial charge and solar resource.** At full charge the battery avoids 110.63 MWh at six hours, exceeding reference solar's 89.04 MWh. By 12 hours solar avoids 205.08 MWh and overtakes it. Halving solar availability also puts the reference battery ahead at six hours (66.38 versus 44.52 MWh), with solar ahead by 12 hours (102.54 MWh). Equal investment costs give the same rankings on both measures in these cases.
- **Battery duration.** The 8-hour battery avoids 132.76 MWh at six hours, ahead of reference solar in absolute terms. Its higher cost (€48 million) puts it behind on avoided ENS per million EUR (2.77 versus 2.97). At 12 hours solar leads on both measures.
- **Capital cost.** Halving the reference battery's price makes it more cost-efficient than reference solar at six hours (4.43 versus 2.97 MWh per million EUR), with unchanged absolute ENS. Redundancy remains the leader at each duration across the individual price changes tested. At six hours the uncertainty bands for redundancy and solar overlap, so their cost-efficiency ranking depends on how both costs move together.

![Sensitivity of avoided energy not served per unit of investment](figures/sensitivity.png)

## Validation and limitations

Every dispatch solve must be optimal and pass independent checks for nodal balance, line and generator limits, feasible phase-angle differences, load shedding bounds, and battery limits and energy balance. The study checks the outage topology directly. The reference runs and the common-weather comparisons check that the objective cannot increase when the feasible set expands. During the outage the bypass is a bridge, so its flow can be zero without altering feasibility of baseline dispatch. This property need not carry over to an always-closed added line in a meshed intact grid. The tests also check matched profiles, connectivity, a hand-calculated ENS, and empty versus full battery dispatch. Linopy 0.10.1 can emit a future-semantics warning from PyPSA's storage constraint. The SOC checks verify the solved first-hour and all subsequent transitions with the pinned stack.

The model measures post-outage supply adequacy conditional on the surviving equipment operating. Blackout restoration would require modelling black start, voltage and frequency stability, grid-forming resources and reconnection. The bypass benefits from a presumed independent route and available western wind. PV depends on the outage start and weather, and the battery benefits from a prescribed initial energy inventory. The study models a single fair-weather line outage with synthetic profiles, no correlated asset failures, no hybrid upgrades, and no uncertainty during dispatch. Useful extensions include varying outage start times, estimating the distribution of battery charge from ordinary operation, and simulating correlated weather and transmission failures.
