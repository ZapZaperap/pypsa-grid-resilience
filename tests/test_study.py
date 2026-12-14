"""Focused tests for the outage representation, storage, and event metrics."""

import unittest

import pandas as pd

from src import config as c
from src.dispatch import energy_not_served
from single_outage.experiments import simulate
from src.network import profiles


class StudyTests(unittest.TestCase):
    def test_profiles_share_the_same_prefix(self):
        pd.testing.assert_frame_equal(profiles(6, 6), profiles(48, 6).iloc[:6])

    def test_outage_and_bypass_connectivity(self):
        baseline, interrupted = simulate("Baseline", 6, c.Assumptions())
        bypass, redundant = simulate("Redundancy", 6, c.Assumptions())
        _, intact = simulate("Redundancy", 6, c.Assumptions(), outage=False)
        self.assertEqual(len(baseline.sub_networks), 2)
        self.assertEqual(len(bypass.sub_networks), 1)
        self.assertTrue((redundant["flow_Bypass_mw"] > 0).all())
        self.assertTrue((redundant["flow_Critical_mw"] == 0).all())
        self.assertLessEqual(bypass.objective, baseline.objective)
        self.assertAlmostEqual(energy_not_served(intact), 0)
        self.assertGreater(energy_not_served(interrupted), 0)

    def test_battery_on_island(self):
        _, empty = simulate("Battery", 6, c.Assumptions(initial_soc=0))
        _, full = simulate("Battery", 6, c.Assumptions(initial_soc=1))
        self.assertAlmostEqual(empty.discharge_mw.sum(), 0)
        self.assertAlmostEqual(full.charge_mw.sum(), 0)
        self.assertAlmostEqual(
            energy_not_served(empty) - energy_not_served(full),
            4 * c.BATTERY_MW * c.EFFICIENCY,
        )

    def test_ens_uses_both_buses_and_time_weights(self):
        hourly = pd.DataFrame({
            "generator_Shed West hub_mw": [2, 1],
            "generator_Shed City_mw": [4, 3],
            "dt_h": [0.5, 2],
        })
        self.assertEqual(energy_not_served(hourly), 11)
