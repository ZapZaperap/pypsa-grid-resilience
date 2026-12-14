"""Verify optional AC line physics with a small independent native benchmark."""

import unittest

from mixed_integer_planning.config import PILOT, REFERENCE, eligible
from mixed_integer_planning.model import solve
from uncertainty_planning.config import EVENTS


class MixedIntegerTests(unittest.TestCase):
    def test_policy_and_common_mode(self):
        heat = EVENTS[-1]
        self.assertTrue(eligible(heat, "Always closed"))
        self.assertFalse(eligible(heat, "Normally open"))
        self.assertTrue(eligible(PILOT[1], "Normally open"))
        self.assertFalse(eligible(PILOT[2], "Always closed"))

    def test_active_and_inactive_angle_models(self):
        for built in (0, 1):
            fixed = dict(fixed_capacities=(0, 0, 0), clean_dispatch=False)
            explicit = solve(REFERENCE, "Always closed", "expected", PILOT,
                             force_build=built, **fixed)
            native = solve(REFERENCE, "Always closed", "expected", PILOT,
                           fixed_build=built, **fixed)
            self.assertAlmostEqual(explicit[4]["Normal/Bypass"], 2550 / 18)
            for name in explicit[1]:
                self.assertAlmostEqual(explicit[1][name], native[1][name], places=5)
            if built:
                self.assertGreater(explicit[1]["Normal"], 2.9)
                self.assertLess(explicit[1]["Intertie trip"], explicit[1]["Both interties fail"])
                self.assertAlmostEqual(explicit[2][1]["flow_Bypass_mw"].min(), 35)
                self.assertTrue((explicit[2][2]["flow_Bypass_mw"] == 0).all())
            else:
                self.assertAlmostEqual(explicit[1]["Normal"], 0)
                self.assertAlmostEqual(explicit[1]["Intertie trip"], explicit[1]["Both interties fail"])
