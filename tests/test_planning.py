"""Verify portfolio accounting and compatibility with Study 1."""

import unittest

import pandas as pd

from src.config import Assumptions
from src.dispatch import energy_not_served
from single_outage.experiments import simulate
from uncertainty_planning.config import BUDGET, EVENTS, PORTFOLIOS, Portfolio
from uncertainty_planning.planning import METRICS, dominated, score, select
from uncertainty_planning.run import dispatch, network_for


class PlanningTests(unittest.TestCase):
    def test_candidate_accounting(self):
        self.assertEqual(len({p.label for p in PORTFOLIOS}), 24)
        self.assertEqual(Portfolio(True, True, 2, True).cost, 85)
        self.assertEqual(Portfolio(False, False, 2, True).cost, 45)
        self.assertIn(Portfolio(), PORTFOLIOS)
        self.assertGreater(sum(p.cost <= BUDGET for p in PORTFOLIOS), 10)

    def test_planning_metrics_budget_and_ties(self):
        runs = pd.DataFrame([
            (portfolio, event, ens)
            for portfolio, values in {"None": (10, 10), "A": (0, 9), "B": (4, 6),
                                       "C": (4, 6)}.items()
            for event, ens in zip(("common", "rare"), values)
        ], columns=["portfolio", "event", "ens_mwh"])
        costs = pd.Series({"None": 0, "A": 5, "B": 6, "C": 7})
        scores = score(runs, pd.Series({"common": 3, "rare": 1}), costs)
        self.assertEqual(scores.at["A", METRICS[0]], 2.25)
        self.assertEqual(scores.at["A", METRICS[1]], 9)
        self.assertEqual(select(scores, 7, METRICS[0]).name, "A")
        self.assertEqual(select(scores, 7, METRICS[1]).name, "B")
        self.assertEqual(select(scores, 5, METRICS[1]).name, "A")
        self.assertTrue(dominated(scores, ("cost_meur", *METRICS)).at["C"])
        zero_weight = score(runs, pd.Series({"common": 1, "rare": 0}), costs)
        omitted = score(runs.loc[runs.event == "common"], pd.Series({"common": 1}), costs)
        self.assertEqual(zero_weight.at["A", METRICS[1]], 9)
        self.assertEqual(omitted.at["A", METRICS[1]], 0)
        with self.assertRaises(ValueError):
            score(runs, pd.Series({"common": 1, "rare": -1}), costs)

    def test_common_mode_preserves_load_and_disables_bypass(self):
        event = next(e for e in EVENTS if e.name == "Both interties fail")
        network = network_for(Portfolio(bypass=True), event)
        self.assertFalse({"Critical", "Bypass"} & set(network.lines.index))
        self.assertIn("City", network.loads.index)

    def test_study_one_reference_equivalence(self):
        for event, outage in zip(EVENTS[:2], (False, True)):
            with self.subTest(event=event.name):
                old_model, old = simulate("Baseline", 24, Assumptions(), outage=outage)
                new, objective = dispatch(Portfolio(), event)
                self.assertAlmostEqual(energy_not_served(old), energy_not_served(new))
                self.assertAlmostEqual(old_model.objective, objective)
                pd.testing.assert_series_equal(old.demand_City_mw, new.demand_City_mw)
