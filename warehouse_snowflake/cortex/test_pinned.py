import csv
import json
import unittest
from .verify import ROOT, score

class PinnedEvidence(unittest.TestCase):
    def test_both_real_runs(self):
        gold=json.loads((ROOT/"gold.json").read_text())
        for name, expected in [("cortex_export.csv",15),("cortex_export_v2.csv",88)]:
            with (ROOT/"evidence"/name).open(newline="",encoding="utf-8-sig") as f:
                summary, _ = score(csv.DictReader(f),gold)
            self.assertEqual(summary["provider_responses"],88)
            self.assertEqual(summary["matches"],expected)
            self.assertEqual(summary["rag_cases_with_search_proof"],4)
            self.assertEqual(summary["adversarial_grounded_refusals"],4)
