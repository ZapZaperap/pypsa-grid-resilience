"""Verify shared capacity, equivalent outages and exact ENS accounting."""

import unittest

from continuous_planning.config import Case
from continuous_planning.model import build, extract, optimise
from continuous_planning.run import metrics
from uncertainty_planning.config import EVENTS


class ContinuousTests(unittest.TestCase):
    def test_weighted_ens_and_combined_weight(self):
        case = Case()
        values = {event.name: 0.0 for event in EVENTS}
        values["Intertie trip"] = values["Both interties fail"] = 100
        self.assertAlmostEqual(sum(case.weights().values()), 1)
        self.assertAlmostEqual(metrics(values, case)["expected_ens_mwh"], 30)
        self.assertEqual(metrics(values, case)["worst_ens_mwh"], 100)

    def test_shared_fixed_battery_and_removed_lines(self):
        network = build()
        case = Case()
        capacities, cost, _ = optimise(network, case, "expected", fixed=(0, 15, 60))
        shared_label = int(network.model["Shared-capacity"].labels.sel(asset="battery_mwh"))
        for event in EVENTS:
            prefix = f"{event.name}/"
            self.assertIn(shared_label, network.model.constraints[f"Couple-{prefix}3"].vars.values)
            for line in event.failed:
                self.assertNotIn(prefix + line, network.lines.index)
        self.assertAlmostEqual(cost, 15)
        event = EVENTS[1]
        ens, data = extract(network, event, capacities, case.initial_soc)
        equivalent, _ = extract(network, EVENTS[5], capacities, case.initial_soc)
        self.assertAlmostEqual(ens, equivalent)
        self.assertAlmostEqual(data.initial_soc_mwh.iloc[0], 36)
        self.assertAlmostEqual(data.charge_mw.sum(), 0)
        self.assertAlmostEqual(data["flow_Critical_mw"].abs().sum(), 0)
