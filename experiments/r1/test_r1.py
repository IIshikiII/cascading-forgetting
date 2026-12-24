"""Regression checks for the published R1 contrasts and input validation."""

import json
import tempfile
import unittest
from pathlib import Path

if __package__:
    from . import analyze as r1
else:
    import analyze as r1


class PairedAnalysis(unittest.TestCase):
    def test_count_endpoints(self):
        self.assertEqual(r1.probability(0, 100)["interval"][0], 0)
        self.assertGreater(r1.probability(0, 100)["interval"][1], 0)
        self.assertEqual(r1.probability(100, 100)["interval"][1], 1)

    def test_strict_inequality(self):
        value = {"interval": [0.2, 0.3]}
        self.assertEqual(r1.assess(value, ">", 0.2), "undetermined")
        self.assertEqual(r1.assess(value, ">=", 0.2), "confirmed")

    def test_mapping_uses_full_ticket_and_order(self):
        docs = {
            "a": {"body": "Заявка 213. Допуск получен."},
            "b": {"body": "Заявка 123. Заказ 456."},
        }
        public = {"root": "a", "docs": docs}
        self.assertEqual(r1.mapping(public), "missing")
        docs["b"]["body"] = "Заявка 213. Заказ 456."
        self.assertEqual(r1.mapping(public), "available")

    def test_pair_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            for label, filename, id_ in (
                ("input", "public", "r1-main-00000"),
                ("paired", "measures", "r1-main-00001"),
            ):
                part = Path(tmp) / f"r1-main-{label}-001"
                part.mkdir()
                (part / f"{filename}.jsonl").write_text(
                    json.dumps({"id": id_}), encoding="utf-8"
                )
            with self.assertRaisesRegex(ValueError, "matched pair"):
                next(r1.observations(Path(tmp), "main"))

    def test_joint_profiles(self):
        reference = {
            "main": (6723, 1867, 977, 2697, 0.15444030893716, 0.20125571232159),
            "repeat": (3180, 886, 476, 1290, 0.14269066810817, 0.21114853628146),
        }
        for cohort, (missing, plus, minus, removed, lo, hi) in reference.items():
            with self.subTest(cohort=cohort):
                rows = r1.read_profiles(r1.HERE / f"{cohort}.csv")
                report = r1.summarize(rows, cohort)
                panels = report["panels"]
                self.assertEqual(panels["Z_missing"]["n"], missing)
                self.assertEqual(panels["Z"]["C75"]["counts"]["10"], plus)
                self.assertEqual(panels["Z"]["C75"]["counts"]["01"], minus)
                self.assertEqual(panels["M"]["C75"]["counts"]["10"], 0)
                self.assertEqual(panels["M"]["C75"]["counts"]["01"], removed)
                effect = report["Z_minus_M"]["C75"]
                self.assertAlmostEqual(
                    effect["estimate"], (plus - minus + removed) / report["n"]
                )
                self.assertAlmostEqual(effect["interval"][0], lo, places=10)
                self.assertAlmostEqual(effect["interval"][1], hi, places=10)
                self.assertEqual(
                    report["hypotheses"], {f"H{i}": "confirmed" for i in range(1, 5)}
                )


if __name__ == "__main__":
    unittest.main()
