# Electricity grid resilience under uncertain disruptions

How should a power system invest before it knows which disruption will occur? This project explores that question with PyPSA, Linopy and HiGHS on a synthetic five-bus network, following one system from outage dispatch through the choice of renewable, storage and transmission investments.

Renewable generation can be geographically concentrated, while demand and local backup capacity may be elsewhere. A second transmission route can restore access to remote generation after one line fails. Its value depends on which equipment survives, how much generation is available, and whether the planner prioritises typical outcomes or the most severe event.

![Five-bus network with western wind, eastern demand, and an optional transmission bypass](uncertainty_planning/figures/topology.png)

The four studies use this five-bus network. The dashed bypass, city feeder uprate, and added solar and battery are candidate investments whose availability depends on the study.

## From outage dispatch to network investment

**Single-line outages.** A bypass, local solar and a battery were compared over outages of 6–48 hours. The bypass led because it reconnected the city to available western wind. During the 48-hour outage it reduced energy not served (ENS) from 2,506 to 826 MWh. Solar's contribution followed daylight, while the reference battery avoided 66 MWh at each duration because it relied on its initial charge. Sensitivity to outage length and starting charge changed the relative ranking of solar and storage. [Study 1 details](single_outage/README.md) · [Analysis notebook](single_outage/analysis_single_outage.ipynb)

![Energy not served versus outage duration for the baseline, bypass, solar and battery](single_outage/figures/ens.png)

**Level 1 · Planning across failures.** The next study asked whether the bypass still led across seven disruption scenarios, including low wind and failure of both interties. At a €55 million budget, portfolio enumeration selected a bypass with 15 MW of solar on optimizing for expected ENS and 30 MW of solar with a battery on optimzing for worst-case ENS. Omitting the common-mode failure made both objectives choose the bypass with solar. A worst-case planner's decision can depend on which failures are considered even when their expected weights are small. [Level 1 details](uncertainty_planning/README.md) · [Analysis notebook](uncertainty_planning/analysis_uncertainty_planning.ipynb)

**Level 2a · Continuous investment.** Enumeration limited the sizes and combinations available. A coupled linear programme instead chose shared solar capacity, battery power, and battery energy before the event, with dispatch adapting afterwards. With transmission fixed and a €55 million budget, the expected-ENS solution included a small battery, while the worst-case solution bought 55 MW of solar. The expected benefit of adding storage was under 1 MWh compared with the all-solar choice and disappeared in the lower starting-charge cases. [Level 2a details](continuous_planning/README.md) · [Analysis notebook](continuous_planning/analysis_continuous_planning.ipynb)

![Expected and worst-case energy not served versus budget for continuous sizing and fixed-grid enumeration](continuous_planning/figures/budget_ens.png)

**Level 2b · Discrete transmission investment.** A shared binary decision determined whether to build the bypass. Expected planning built it under both operating policies. Worst-case planning spent the budget on solar, because failure of both interties defeats the bypass and leaves fewer funds for local supply. The always-closed policy connects the bypass whenever it survives. The normally-open rule closes it only after specified line trips. Opening the line avoids congestion caused by loop flows in the normal bypass-only case, but the conservative rule also forgoes imports during heat stress when the feeder is derated and still connected. [Level 2b details](mixed_integer_planning/README.md) · [Analysis notebook](mixed_integer_planning/analysis_mixed_integer_planning.ipynb)

![Energy not served in each Level 2b event, with each portfolio’s worst event marked](mixed_integer_planning/figures/reference_event_ens.png)

## Mathematical approach

Each event has an hourly dispatch problem with nodal balances, line and generator limits, storage dynamics, and bounded load shedding. **Expected ENS** is the weighted mean of event losses. **Worst-case ENS** is the maximum over the events considered. Investments are shared across events and respect one budget. Dispatch can adapt to the realised disruption. In Level 2b a built and closed passive line obeys the linear flow–angle law. An open or failed line carries zero flow and imposes no angle relation. Fixed-topology enumeration provides an independent check on the mixed-integer results.

## Reproduce the results

The saved tables are included, so the notebooks can regenerate the figures without rerunning the dispatch or investment sweeps. From the project root, activate CPython 3.14 and install the notebook environment.

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-notebooks.txt
jupyter lab
```

Open an analysis notebook and run its cells in order. Each notebook displays its figures and writes PNG and PDF versions to its study's `figures/` directory. To execute all four from the command line and keep the executed copies outside Git:

```bash
python -m nbconvert --to notebook --execute --output-dir .venv/executed-notebooks */analysis_*.ipynb
```

To recompute the saved numerical results, run the relevant module from the root. Each study README describes its settings and outputs.

```bash
python -m single_outage.experiments
python -m uncertainty_planning.run
python -m continuous_planning.run
python -m mixed_integer_planning.run
python -m unittest discover -s tests -v
```

### Keeping notebooks output-free in Git

Set up the clean filter and commit hook once per clone. The filter removes cell outputs and execution counts when Git stages a notebook and leaves the saved working copy available for interactive viewing. The pre-commit hook and GitHub Actions check reject notebooks with execution state in Git. Exported figures are unaffected.

```bash
git config --local filter.notebook-output.clean 'python3 scripts/notebook_policy.py --strip-stdin'
git config --local filter.notebook-output.required true
pre-commit install
```

## Limitations

The network, events and profiles are synthetic. Scenario weights and costs in EUR are illustrative, so results describe trade-offs within the model and do not estimate annual outage risk or investment returns. Linearised power flow omits voltage and frequency dynamics and blackout restoration. The event dispatch has perfect foresight over each simulated window, and the assumed initial battery inventory affects storage value.

## AI-assisted development

I directed the research questions, investigated modelling assumptions and evaluated results. I used OpenAI Codex and ChatGPT extensively to explore modelling approaches and assist with implementation, testing and documentation.
