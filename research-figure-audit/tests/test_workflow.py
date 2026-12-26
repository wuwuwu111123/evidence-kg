import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from figure_lib import (WorkflowError, load_source, profile_frame, render_figure,
                        sqlite_schema, validate_case_output)


class FigureWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.work = Path(self.temp.name)
        self.frame = pd.DataFrame({
            "group": ["A", "A", "A", "B", "B", "B"],
            "time": [1, 2, 3, 1, 2, 3],
            "x": [1.0, 2.0, 3.0, 1.0, 2.0, 3.0],
            "y": [2.0, 4.1, 5.9, 3.0, 5.0, 7.2],
            "actual": [2.0, 4.0, 6.0, 3.0, 5.0, 7.0],
        })
        self.csv = self.work / "input.csv"
        self.frame.to_csv(self.csv, index=False)

    def tearDown(self):
        self.temp.cleanup()

    def spec(self, chart, **updates):
        value = {"name": chart, "source": {"path": str(self.csv)}, "chart": chart, "dpi": 300}
        value.update(updates)
        return value

    def test_profile_preserves_missing_and_duplicates(self):
        frame = self.frame.copy()
        frame.loc[0, "y"] = np.nan
        frame = pd.concat([frame, frame.iloc[[1]]], ignore_index=True)
        path = self.work / "profile.csv"
        frame.to_csv(path, index=False)
        loaded, source = load_source({"path": str(path)})
        profile = profile_frame(loaded, source)
        self.assertEqual(profile["rows"], 7)
        self.assertEqual(profile["duplicate_rows_excluding_source_row"], 1)
        self.assertEqual(profile["missing_cells"], 1)
        self.assertEqual(profile["fields"][3]["name"], "y")

    def test_scatter_exports_auditable_figure(self):
        manifest = render_figure(self.spec("scatter", x="x", y="y", hue="group", trendline=True), self.work / "scatter")
        self.assertEqual(manifest["analysis"]["n_complete_xy"], 6)
        self.assertIn("linear_fit_by_group", manifest["analysis"])
        self.assertEqual(set(manifest["analysis"]["linear_fit_by_group"]), {"A", "B"})
        self.assertEqual(manifest["quality"]["status"], "pass")
        for filename in manifest["files"]:
            self.assertTrue((self.work / "scatter" / filename).is_file())
        plot_data = pd.read_csv(self.work / "scatter" / "scatter_plot_data.csv")
        self.assertEqual(plot_data["_source_row"].tolist(), [1, 2, 3, 4, 5, 6])

    def test_identity_scatter_reports_prediction_metrics(self):
        manifest = render_figure(self.spec("scatter", x="actual", y="y", identity_line=True), self.work / "prediction")
        metrics = manifest["analysis"]["prediction_metrics_y_minus_x"]
        self.assertAlmostEqual(metrics["mae"], (0.1 + 0.1 + 0.2) / 6)
        self.assertIn("rmse", metrics)

    def test_bar_requires_aggregation_and_computes_error(self):
        with self.assertRaises(WorkflowError):
            render_figure(self.spec("bar", x="group", y="y"), self.work / "bad_bar")
        manifest = render_figure(self.spec(
            "bar", x="group", y="y", agg="mean", error="se",
            error_definition="Sample standard error of the mean, SD/sqrt(n)"
        ), self.work / "bar")
        stats = pd.read_csv(self.work / "bar" / "bar_plot_data.csv")
        self.assertAlmostEqual(stats.loc[stats["group"] == "A", "value"].iloc[0], np.mean([2.0, 4.1, 5.9]))
        self.assertTrue(manifest["analysis"]["zero_baseline"])

    def test_line_hist_box_and_correlation_run(self):
        cases = [
            self.spec("line", x="time", y="y", hue="group"),
            self.spec("hist", x="y", bins=5),
            self.spec("box", x="group", y="y"),
            self.spec("correlation", columns=["x", "y", "actual"], method="spearman"),
        ]
        for spec in cases:
            with self.subTest(chart=spec["chart"]):
                manifest = render_figure(spec, self.work / spec["chart"])
                self.assertTrue((self.work / spec["chart"] / f"{spec['chart']}.svg").is_file())

    def test_invalid_column_and_log_values_fail(self):
        with self.assertRaisesRegex(WorkflowError, "Required columns absent"):
            render_figure(self.spec("scatter", x="missing", y="y"), self.work / "missing")
        with self.assertRaisesRegex(WorkflowError, "zero or negative"):
            bad = self.frame.copy()
            bad.loc[0, "x"] = 0
            path = self.work / "zero.csv"
            bad.to_csv(path, index=False)
            render_figure(self.spec("scatter", source={"path": str(path)}, x="x", y="y", log_x=True, log_note="base-10 x"), self.work / "log")

    def test_too_many_categories_fail(self):
        frame = pd.DataFrame({"category": [f"C{i}" for i in range(21)], "value": range(21)})
        path = self.work / "many.csv"
        frame.to_csv(path, index=False)
        with self.assertRaisesRegex(WorkflowError, "21 categories"):
            render_figure(self.spec("bar", source={"path": str(path)}, x="category", y="value"), self.work / "many")

    def test_sqlite_schema_and_query(self):
        database = self.work / "input.sqlite"
        connection = sqlite3.connect(database)
        self.frame.to_sql("measurements", connection, index=False)
        connection.close()
        schema = sqlite_schema(database)
        self.assertEqual(schema[0]["table"], "measurements")
        self.assertEqual(schema[0]["row_count"], 6)
        loaded, source = load_source({"path": str(database), "query": "SELECT x, y FROM measurements WHERE x >= 2"})
        self.assertEqual(len(loaded), 4)
        self.assertIn("SELECT", source["query"])

    def test_result_validator_checks_contract_and_hash(self):
        output = self.work / "case"
        manifest = render_figure(self.spec("scatter", x="x", y="y"), output)
        result = {"case_id": "case-1", "status": "success", "answer": "ok", "sources": [],
                  "uncertainty": [], "change_records": []}
        (output / "result.json").write_text(json.dumps(result), encoding="utf-8")
        report = validate_case_output(output, case={"case_id": "case-1", "output_contract": {"required": ["answer"]}}, require_figure=True)
        self.assertEqual(report["status"], "pass")
        (output / "scatter.png").write_bytes(b"tampered")
        report = validate_case_output(output, require_figure=True)
        self.assertEqual(report["status"], "fail")
        self.assertTrue(any("Hash mismatch" in item for item in report["failures"]))

    def test_missing_material_is_not_success(self):
        output = self.work / "missing_result"
        output.mkdir()
        (output / "result.json").write_text(json.dumps({
            "case_id": "case-2", "status": "success", "sources": [], "uncertainty": [], "change_records": []
        }), encoding="utf-8")
        report = validate_case_output(output, require_figure=True)
        self.assertEqual(report["status"], "fail")
        self.assertTrue(any("No figure manifest" in item for item in report["failures"]))


if __name__ == "__main__":
    unittest.main()
