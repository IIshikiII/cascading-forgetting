import unittest

from cascading_forgetting import revoke


class RevocationTests(unittest.TestCase):
    def test_missing_first_link(self):
        graph = [("summary", "approval")]
        active = {"root", "summary", "approval", "unrelated"}
        for method in ("S", "Z", "M"):
            actual = revoke("root", ["summary"], graph, active, method)
            expected = {"root", "summary"}
            if method == "M":
                expected.add("approval")
            self.assertEqual(actual, expected)

    def test_stale_intermediate_and_cycle(self):
        graph = [("r", "archived"), ("archived", "a"), ("a", "archived")]
        self.assertEqual(revoke("r", [], graph, ["r", "a", "b"], "Z"), {"r", "a"})

    def test_invalid_request(self):
        with self.assertRaises(ValueError):
            revoke("missing", [], [], ["r"], "M")
        with self.assertRaises(ValueError):
            revoke("r", [], [], ["r"], "unknown")
