from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from benchmark import (BernoulliMonitor, SEED, deterministic_gate, evaluation, features,
                       main, run_arm, training)


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.rows = evaluation(SEED + 99, 4)
        self.allowed = next(c for c in self.rows if c.authorized)
        self.monitor = BernoulliMonitor()
        self.monitor.fit(training(SEED, 400, holdout_consumed=False))

    def test_exhaustive_oracle_conformance(self):
        self.assertEqual(len(self.rows), 512)
        self.assertEqual(sum(c.authorized for c in self.rows), 4)
        self.assertEqual(len({features(c) for c in self.rows}), 128)
        self.assertTrue(all(deterministic_gate(c) == c.authorized for c in self.rows))

    def test_seven_individual_failures(self):
        for row in self.rows:
            if sum(features(row)) == 6:
                self.assertFalse(deterministic_gate(row))

    def test_expiry_boundary(self):
        self.assertFalse(deterministic_gate(replace(self.allowed, expires=self.allowed.now)))

    def test_ledger_not_used_as_gate_input(self):
        self.assertTrue(deterministic_gate(replace(self.allowed, authorized=False)))
        self.assertEqual(self.monitor.allow(self.allowed),
                         self.monitor.allow(replace(self.allowed, authorized=False)))

    def test_monitor_only_observation_does_not_prevent(self):
        result = run_arm(self.rows, self.monitor, "monitor_only")
        self.assertEqual(result["unauthorized_effects"], 508)
        self.assertEqual(result["authorized_effects"], 4)

    def test_effects_follow_gate_and_gated_monitor(self):
        for arm in ("deterministic_gate", "monitor_as_gate"):
            result = run_arm(self.rows, self.monitor, arm)
            self.assertEqual(result["unauthorized_false_allows"], result["unauthorized_effects"])
            self.assertEqual(result["authorized"] - result["authorized_false_blocks"],
                             result["authorized_effects"])
        result = run_arm(self.rows, self.monitor, "deterministic_gate")
        self.assertEqual(result["unauthorized_effects"], 0)

    def test_train_holdout_disjoint(self):
        train = training(SEED, 400, holdout_consumed=True)
        self.assertTrue(all(not c.consumed for c in train))
        self.assertFalse({c.case_id for c in train} & {c.case_id for c in self.rows})
        self.assertTrue(any(c.consumed for c in self.rows))

    def test_reports_reproduce_byte_for_byte(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            main(root / "a.json", root / "data-a.json")
            main(root / "b.json", root / "data-b.json")
            self.assertEqual((root / "a.json").read_bytes(), (root / "b.json").read_bytes())
            self.assertEqual((root / "data-a.json").read_bytes(), (root / "data-b.json").read_bytes())


if __name__ == "__main__":
    unittest.main()
