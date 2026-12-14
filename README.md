# Electricity grid resilience with PyPSA

Four synthetic studies use a five-bus network and PyPSA/HiGHS to investigate grid resilience. This research branch also contains a fifth study on graph-theoretic vulnerability. Monetary assumptions use illustrative 2022 EUR. The original numerical amounts are retained without exchange-rate conversion or historical calibration.

- [Study 1 · Single-outage resilience](single_outage/README.md) compares a bypass, local solar, and battery storage for one intertie outage lasting 6 to 48 hours. Run it with `python -m single_outage.experiments` and `python -m single_outage.plots`.
- [Study 2 · Infrastructure planning under uncertainty](uncertainty_planning/README.md) compares investments selected for expected and worst-case energy not served across seven event types. Run it with `python -m uncertainty_planning.run` and `python -m uncertainty_planning.plots`.
- [Study 3 · Level 2a continuous planning](continuous_planning/README.md) sizes solar, battery power, and battery energy in a coupled LP with fixed transmission infrastructure. Run it with `python -m continuous_planning.run` and `python -m continuous_planning.plots`.
- [Study 4 · Level 2b discrete transmission planning](mixed_integer_planning/README.md) adds a binary passive bypass and compares always-closed and normally-open policies. Run it with `python -m mixed_integer_planning.run` and `python -m mixed_integer_planning.plots`.
- [Study 5 · Graph-theoretic vulnerability](graph_vulnerability/README.md) compares edge centrality and intact loading with operational outcomes across synthetic grids. Run it with `python -m graph_vulnerability.run` and `python -m graph_vulnerability.plots`.

![Five-bus model with western wind, eastern gas and solar, and an optional transmission bypass](uncertainty_planning/figures/topology.png)

Use CPython 3.14 and run the commands from this directory.

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Each study has its own runner, documentation, results, and figures. They use shared functionality in `src/` where appropriate and can run independently.
