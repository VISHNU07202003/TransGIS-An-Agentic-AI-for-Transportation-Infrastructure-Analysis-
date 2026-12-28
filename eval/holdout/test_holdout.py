"""Tests of freeze, raw path, scoring and bounded generated worksheets. Mocked rows are tests only."""
import json
import tempfile
import unittest
from pathlib import Path

from .freeze import cases, old_ids
from .run import frozen_cases, local, matches, score_live

SQL = Path(__file__).resolve().parents[2] / "warehouse_snowflake/cortex/holdout"


class Holdout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest, cls.gold = frozen_cases()

    def test_new_ids_and_frozen_oracle(self):
        self.assertEqual(24, len(self.gold))
        self.assertEqual(self.gold, cases())
        self.assertFalse(set(c["expected"].get("feature_id") for c in self.gold) & old_ids())
        ids = [c["expected"]["feature_id"] for c in self.gold if "feature_id" in c["expected"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_local_arms_real_not_simulated(self):
        with tempfile.TemporaryDirectory() as t:
            result = local(Path(t) / "run")
            for arm in ("A_RAW", "B_NORMALIZED"):
                self.assertEqual(result["arms"][arm]["executed"], 24)
                self.assertEqual(result["arms"][arm]["matched"], 13)
                self.assertEqual(result["arms"][arm]["provider_responses"], 0)
            self.assertEqual(result["arms"]["C_CORTEX"]["executed"], 0)
            self.assertEqual(result["arms"]["C_CORTEX"]["matched"], 0)
            self.assertEqual(result["arms"]["C_CORTEX"]["blocked_or_missing"], 24)

    def test_exact_typed_oracle(self):
        self.assertFalse(matches({"status": "UNAVAILABLE"}, {"status": "UNAVAILABLE", "value": None}))
        self.assertFalse(matches({"value": True}, {"value": 1}))
        self.assertTrue(matches({"candidate_ids": ["b", "a"]}, {"candidate_ids": ["a", "b"]}))
        self.assertFalse(matches({"candidate_ids": ["a", "b", "b"]}, {"candidate_ids": ["a", "b"]}))

    def test_missing_provider_blocked_even_if_answer_matches(self):
        c = self.gold[0]
        m = self.manifest
        row = dict(arm="A_RAW", case_id=c["id"], gold_sha256=m["gold_sha256"], prompt_sha256=m["prompt_sha256"],
                   ground_answer=json.dumps(c["expected"]))
        summary, results = score_live([row], self.gold, m)
        self.assertEqual(summary["arms"]["A_RAW"]["executed"], 0)
        self.assertEqual(len(results), 72)
        self.assertEqual(results[0]["execution"], "BLOCKED_MISSING_EVIDENCE")
        self.assertFalse(results[0]["match"])
        with self.assertRaises(ValueError):
            score_live([row, row], self.gold, m)
        row["gold_sha256"] = "wrong"
        with self.assertRaises(ValueError):
            score_live([row], self.gold, m)

    def test_named_block_c_requires_search_proof(self):
        c = next(x for x in self.gold if x["rag"])
        m = self.manifest
        row = dict(arm="C_CORTEX", case_id=c["id"], gold_sha256=m["gold_sha256"], prompt_sha256=m["prompt_sha256"],
                   ground_answer=json.dumps(c["expected"]), model_requested="llama3.3-70b", model_actual="llama3.3-70b", total_tokens="1",
                   provider_response=json.dumps(dict(model="llama3.3-70b", created=1, choices=[{}], usage={"total_tokens": 1})),
                   retrieval_response=json.dumps({"results": [{"FEATURE_ID": c["expected"]["feature_id"]}]}))
        summary, _ = score_live([row], self.gold, m)
        self.assertEqual(summary["arms"]["C_CORTEX"]["executed"], 0)
        row["retrieval_response"] = json.dumps({"request_id": "test-only", "results": [{"FEATURE_ID": c["expected"]["feature_id"]}]})
        summary, _ = score_live([row], self.gold, m)
        self.assertEqual(summary["arms"]["C_CORTEX"]["matched"], 1)

    def test_sql_scope_and_budget(self):
        batches = sorted(SQL.glob("03_*.sql"))
        self.assertEqual(len(batches), 6)
        for f in batches:
            sql = f.read_text()
            self.assertEqual(sql.count("AI_COMPLETE("), 1)
            self.assertIn("'max_tokens':180", sql)
            self.assertIn(self.manifest["gold_sha256"], sql)
            self.assertIn(self.manifest["prompt_sha256"], sql)
            self.assertIn("NOT EXISTS", sql)
        self.assertEqual((SQL / "02_search.sql").read_text().count("SNOWFLAKE.CORTEX.SEARCH_PREVIEW("), 3)
        self.assertNotIn("gold_answer", (SQL / "01_setup.sql").read_text())
        self.assertIn("TG_HOLDOUT_RAW_OBS", (SQL / "01_setup.sql").read_text())
        self.assertIn("f.arm=g.arm", (SQL / "04_export.sql").read_text())


if __name__ == "__main__":
    unittest.main()
