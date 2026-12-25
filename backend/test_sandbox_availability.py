"""Regression coverage for exposure availability and usable-link accounting."""

import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import main


def write_csv(path, fieldnames, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


class SandboxAvailabilityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        processed = self.folder / "processed"
        processed.mkdir()
        self.processed = processed
        main.ANALYSES["sandbox-test"] = self.folder
        self.addCleanup(main.ANALYSES.pop, "sandbox-test", None)
        payload = {"zones": {"Area A": {"id": "A"}, "Area B": {"id": "B"}}}
        mocked = patch.object(main, "result_payload", return_value=payload)
        mocked.start()
        self.addCleanup(mocked.stop)
        write_csv(processed / "area_metadata_clean.csv", ["area_id", "area_name"],
                  [{"area_id": "A", "area_name": "Area A"}, {"area_id": "B", "area_name": "Area B"}])
        self.scores = {"A": "10", "B": "20"}

    def run_sandbox(self, edges, request=None):
        write_csv(self.processed / "risk_scores_daily.csv", ["date", "area_id", "clinic_score"],
                  [{"date": "2026-08-01", "area_id": area, "clinic_score": score}
                   for area, score in self.scores.items()])
        write_csv(self.processed / "mobility_edges_clean.csv",
                  ["week_start", "origin_area_id", "destination_area_id", "estimated_daily_trips"], edges)
        return main.sandbox("sandbox-test", request or main.SandboxRequest())

    @staticmethod
    def edge(origin="A", destination="B", week="2026-08-01", trips="100"):
        return {"week_start": week, "origin_area_id": origin,
                "destination_area_id": destination, "estimated_daily_trips": trips}

    def assert_unavailable(self, result):
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["validation"]["mobility_status"], "unavailable")
        for value in result["summary"].values():
            self.assertIsNone(value)
        for change in result["changes"]:
            self.assertIsNone(change["baseline_exposure"])
            self.assertIsNone(change["intervention_exposure"])
        self.assertEqual(result["largest_reductions"], [])

    def test_missing_mobility_week_is_unavailable(self):
        result = self.run_sandbox([self.edge(week="2026-08-08")])
        self.assert_unavailable(result)
        self.assertIn("No mobility links match", result["validation"]["mobility_message"])

    def test_empty_mobility_is_unavailable(self):
        self.assert_unavailable(self.run_sandbox([]))

    def test_all_unmatched_links_are_unavailable(self):
        result = self.run_sandbox([self.edge(origin="OTHER")])
        self.assert_unavailable(result)
        self.assertEqual(result["validation"]["unmatched_mobility_rows"], 1)

    def test_zero_usable_origin_scores_are_unavailable(self):
        self.scores["A"] = ""
        result = self.run_sandbox([self.edge()])
        self.assert_unavailable(result)
        self.assertEqual(result["validation"]["unavailable_links"], 1)

    def test_partial_results_count_only_usable_links(self):
        self.scores["B"] = ""
        result = self.run_sandbox([self.edge(), self.edge(origin="B", destination="A", trips="50"),
                                   self.edge(origin="OTHER", trips="25")])
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["validation"]["usable_links"], 1)
        self.assertEqual(result["summary"]["baseline_total_trips"], 100)
        self.assertEqual(result["summary"]["baseline_total_exposure"], 10)
        self.assertIn("cover only 1 usable link", result["validation"]["mobility_message"])

    def test_zero_intervention_and_genuine_zero_exposure(self):
        result = self.run_sandbox([self.edge()])
        self.assertEqual(result["status"], "available")
        self.assertEqual(result["summary"]["baseline_total_exposure"], 10)
        self.assertEqual(result["summary"]["intervention_total_exposure"], 10)
        self.assertEqual(result["summary"]["absolute_change"], 0)
        self.scores["A"] = "0"
        zero = self.run_sandbox([self.edge()])
        self.assertEqual(zero["status"], "available")
        self.assertEqual(zero["summary"]["baseline_total_exposure"], 0)
        self.assertEqual(zero["summary"]["intervention_total_exposure"], 0)


if __name__ == "__main__":
    unittest.main()
