"""Small checks for the scorer, interval construction and cue manipulation."""

import tempfile
import unittest
from pathlib import Path

if __package__:
    from . import analyze
else:
    import analyze


def row(text, finish="stop", condition="M"):
    return {
        "target": "124",
        "condition": condition,
        "probe": "short",
        "replies": {"test": {"answer": text, "finish": finish}},
    }


class CloudTests(unittest.TestCase):
    def test_missing_outcome_stays_unknown(self):
        self.assertEqual(analyze.bit(row("124", "length"), "test"), (0, 1))
        self.assertEqual(analyze.bit(row("n/a"), "test"), (0, 1))
        self.assertEqual(analyze.bit(row("«Уточнить!»"), "test"), (0, 0))
        self.assertEqual(analyze.subtract((0, 1), (0, 1)), (-1, 1))

    def test_action_scoring(self):
        observation = row("розыск.")
        observation.update(
            probe="apply", actions=["РОЗЫСК", "ВОЗВРАТ"], target="РОЗЫСК"
        )
        self.assertEqual(analyze.score(observation, "test"), "target")
        observation["replies"]["test"]["answer"] = "возврат"
        self.assertEqual(analyze.score(observation, "test"), "other")

    def test_numeric_reply_without_field(self):
        observation = row("234", condition="blank")
        self.assertEqual(analyze.bit(observation, "test"), (1, 1))
        observation["replies"]["test"]["retried"] = True
        self.assertEqual(analyze.bit(observation, "test", censor_retries=True), (0, 1))

    def test_exact_bounds_and_unresolved_cases(self):
        self.assertEqual(
            analyze.infer([(0, 0)] * 480, analyze.C2_TAIL, (0, 1))["interval_pp"],
            [0, 1.78],
        )
        self.assertEqual(
            analyze.infer([(1, 1)] * 130 + [(0, 0)] * 350, analyze.C2_TAIL)[
                "interval_pp"
            ],
            [18.43, 34.81],
        )
        self.assertEqual(
            analyze.infer([(-1, 1), (1, 1)], analyze.C2_TAIL)["sample_pp"], [0, 100]
        )
        with self.assertRaises(ValueError):
            analyze.infer([(-2, 1)], analyze.C2_TAIL)

    def test_unpaired_dataset_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = Path(tmpdir) / "empty.jsonl"
            p.touch()
            with self.assertRaisesRegex(ValueError, "Incomplete history"):
                analyze.histories(p, "c2")

    def test_cue_edits_are_confined_to_expected_fields(self):
        case = {}
        window = "1. Заявка 10001. Участок 124.\n2. A.\n3. B."
        for state in analyze.STATES:
            body = window
            if state in ("S", "link"):
                body = body.replace("124.", "124. Заказ 123.")
            if state == "blank":
                body = body.replace("Участок 124.", "Участок не указан.")
            for probe in ("long", "short"):
                ref = " (наряд 123)" if probe == "long" else ""
                question = f"Какой номер участка у заявки 10001{ref}?"
                case[state, probe] = {
                    "target": "124",
                    "messages": [
                        {"role": "system", "content": "Instructions"},
                        {
                            "role": "user",
                            "content": f"Доступные записи\n{body}\n\nВопрос\n{question}",
                        },
                    ],
                }
        analyze.verify_cue(case)
        case["M", "short"]["messages"][1]["content"] += "?"
        with self.assertRaisesRegex(ValueError, "Input changed"):
            analyze.verify_cue(case)
