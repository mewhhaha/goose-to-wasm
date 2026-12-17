"""Regression cases for overlapping compiler clocks and paired trials."""

import struct
import unittest

from compile_lab import summary
from compile_profile import timeline


class CompileLab(unittest.TestCase):
    def trace(self, life_end, checked, reported=5):
        rows = []

        def record(kind, tid, ms, arg=0):
            rows.append(struct.pack("6Q", ord(kind), tid, ms * 10**6, arg, 0, 0))

        record("M", 1, 0)
        record("F", 1, 20)
        record("T", 2, 21, 20 * 10**6)
        for t in (0, 5, 22, life_end, checked, checked, checked):
            record("C", 1, t)
        for t in (24, 30, 39):
            record("C", 2, t)
        record("B", 2, 40)
        record("S", 1, 33, 1)
        record("S", 2, 33, 2)
        record("S", 3, 33, 3)
        stats = {
            "parse": reported,
            "typecheck": checked - 5,
            "lifetime": life_end - 22,
            "optimize": 6,
            "backend": 9,
        }
        return timeline(
            b"".join(rows), {k + "_ns": v * 10**6 for k, v in stats.items()}
        )

    def test_overlap_caps_savings_and_separates_simultaneous_samples(self):
        trace, counts = self.trace(42, 43)
        phases = {p["name"]: p for p in trace["spans"]}
        self.assertEqual(trace["compile_ms"], 43)
        self.assertEqual(phases["Lifetimes"]["half_ms"], 2)
        self.assertEqual(phases["Emit"]["limit_ms"], 0)
        self.assertEqual(
            counts, {("Lifetimes", 1): 1, ("Emit", 2): 1, ("Parallel pool", 3): 1}
        )

    def test_worker_can_set_the_limit(self):
        trace, _ = self.trace(36, 41)
        phases = {p["name"]: p for p in trace["spans"]}
        self.assertEqual(phases["Lifetimes"]["limit_ms"], 0)
        self.assertEqual(phases["Emit"]["half_ms"], 4)
        self.assertEqual(phases["Optimize"]["half_ms"], 3)

    def test_changed_clock_semantics_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "parse"):
            self.trace(42, 43, reported=6)

    def test_paired_reduction_is_not_ratio_of_medians(self):
        def row(ms):
            return {
                "wall_ms": ms,
                "cpu_ms": ms,
                "minor_faults": 1,
                "instructions": None,
                "rss_kib": 2,
                "other_cpus": 0,
            }

        result = summary(
            [
                {"baseline": row(a), "candidate": row(b)}
                for a, b in [(100, 90), (20, 10), (10, 9)]
            ]
        )
        self.assertAlmostEqual(result["paired_reduction_pct"]["wall_ms"], 10)
        self.assertNotIn("instructions", result["paired_reduction_pct"])
