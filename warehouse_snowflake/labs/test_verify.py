import csv
import shutil
import tempfile
import unittest
from pathlib import Path
from .verify import ROOT, verify

class EvidenceTests(unittest.TestCase):
    def test_actual_pinned_evidence(self):
        self.assertEqual(verify()["cdc"], "PASS")
    def test_detects_bad_cdc_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for p in ROOT.glob("*.csv"):
                shutil.copy(p, d / p.name)
            p = d / "task_execution.csv"
            with p.open(newline="") as f:
                rows = list(csv.DictReader(f))
            rows[0]["STREAM_ROWS_AFTER"] = "1"
            with p.open("w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaises(AssertionError):
                verify(d)
