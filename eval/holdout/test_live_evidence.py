"""Re-score the actual captured provider export offline; never spend credits in CI."""
import csv
import json
import unittest
from pathlib import Path

from .run import frozen_cases, score_live

P = Path(__file__).resolve().parent / "evidence" / "live"

def rows(name):
    with (P / name).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))

class CapturedEvidence(unittest.TestCase):
    def test_actual_provider_export(self):
        manifest, gold = frozen_cases()
        export = [{k.lower(): v for k, v in r.items()} for r in rows("holdout_abc_export.csv")]
        self.assertEqual(len(export), 72)
        self.assertEqual(len({(r["arm"], r["case_id"]) for r in export}), 72)
        result, _ = score_live(export, gold, manifest)
        self.assertEqual(result, json.loads((P / "live_summary.json").read_text()))
        self.assertEqual(sum(v["total_reported_tokens"] for v in result["arms"].values()), 34995)
        for arm in result["arms"].values():
            self.assertEqual((arm["executed"], arm["matched"], arm["provider_responses"]), (24, 24, 24))
            self.assertEqual(arm["source_provenance_matches"], 21)
            self.assertEqual(arm["unavailable_incorrectly_observed"], 0)

    def test_query_history_and_shutdown(self):
        batch_inserts = [r for r in rows("query_history.csv")
                         if r["QUERY_TYPE"] == "INSERT" and r["ROWS_INSERTED"] == "12"]
        self.assertEqual(len(batch_inserts), 6)
        self.assertEqual({r["EXECUTION_STATUS"] for r in batch_inserts}, {"SUCCESS"})
        self.assertEqual(len({r["QUERY_ID"] for r in batch_inserts}), 6)
        self.assertEqual(rows("warehouse_shutdown.csv")[0]["state"], "SUSPENDED")
        search = rows("search_shutdown.csv")[0]
        self.assertEqual(search["indexing_state"], "SUSPENDED")
        self.assertEqual(search["serving_state"], "SUSPENDED")
