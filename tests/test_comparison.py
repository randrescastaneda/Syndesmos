import json
import unittest

from scripts import compare_gitnexus as comparison


class Comparison(unittest.TestCase):
    def test_provider_output_is_scoped_and_unverified(self):
        header = (
            "| a.filePath | a.name | b.filePath | b.name |\n| --- | --- | --- | --- |"
        )
        row = "| python/combined.py | combined | python/survey.py | total |"
        data = {
            "markdown": header + "\n" + row,
            "row_count": 1,
            "graph_integrity": {"status": "unverified"},
        }
        pairs, integrity = comparison.parse("GitNexus Cypher\n" + json.dumps(data))
        self.assertEqual(integrity, "unverified")
        self.assertEqual(
            pairs, {("python/combined.py", "combined", "python/survey.py", "total")}
        )
        for change in (
            {"row_count": 2},
            {"markdown": header + "\n| combined | total |"},
            {"markdown": header.replace("filePath", "name") + "\n" + row},
        ):
            with self.assertRaises(ValueError):
                comparison.parse(json.dumps({**data, **change}))

    def test_provider_does_not_replace_native_or_match_by_name(self):
        pair = ("python/survey.py", "report", "python/survey.py", "total")
        other = ("python/other.py", *pair[1:])
        native = {pair}
        result = comparison.score(native, {pair, other})
        self.assertEqual(result["native"]["matched"], 1)
        self.assertEqual(result["combined"]["matched"], 1)
        self.assertEqual(result["combined"]["extra"], [other])
        self.assertEqual(native, {pair})
