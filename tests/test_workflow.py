#!/usr/bin/env python3
"""End-to-end and adversarial tests for the EvidenceKG minimal skill."""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from evidence_kg_lib import build_graph, make_case_result, query_compare, query_conclusion, query_usage
from parse_document import parse_document


class EvidenceKGWorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = [
            parse_document(SKILL_ROOT / "examples" / "paper-01.txt", "paper-01", "Evidence Graphs for Scientific Comparison"),
            parse_document(SKILL_ROOT / "examples" / "paper-02.txt", "paper-02", "Replication of Method B"),
        ]
        cls.candidates = json.loads((SKILL_ROOT / "examples" / "candidates.json").read_text(encoding="utf-8"))

    def build(self, candidates=None):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        graph = build_graph(copy.deepcopy(candidates or self.candidates), self.sources, temporary.name)
        return graph, Path(temporary.name)

    def edge(self, candidates, candidate_id):
        return next(item for item in candidates["edges"] if item["candidate_id"] == candidate_id)

    def test_valid_end_to_end_graph_and_exports(self):
        graph, output = self.build()
        self.assertEqual(graph["summary"]["nodes"], 9)
        self.assertEqual(graph["summary"]["edges"], 7)
        self.assertEqual(graph["summary"]["rejected"], 0)
        self.assertEqual(graph["summary"]["review"], 1)
        self.assertEqual(graph["summary"]["alias_merges"], 1)
        self.assertTrue(graph["is_synthetic_example"])
        for filename in (
            "nodes.jsonl", "edges.jsonl", "evidence.jsonl", "alias_links.jsonl",
            "rejected.jsonl", "review.jsonl", "conflicts.jsonl", "graph.json",
            "graph.graphml", "report.md",
        ):
            self.assertTrue((output / filename).is_file(), filename)
        ET.parse(output / "graph.graphml")
        method_b = next(node for node in graph["nodes"] if node["type"] == "Method" and node["name"] == "Method B")
        self.assertIn("MB", method_b["aliases"])
        self.assertEqual(len(method_b["source_candidate_ids"]), 2)

    def test_three_queries_return_subgraph_and_evidence(self):
        graph, _ = self.build()
        comparison = query_compare(graph, "Method B", "Dataset D", "F1")
        self.assertEqual(len(comparison["edges"]), 1)
        self.assertTrue(comparison["subgraph"]["nodes"])
        self.assertTrue(comparison["evidence"])
        conclusion = query_conclusion(graph, "Conclusion C: attention improves citation classification")
        self.assertEqual(len(conclusion["edges"]), 1)
        self.assertEqual(conclusion["edges"][0]["assertion_type"], "author_result")
        usage = query_usage(graph, "MB")
        self.assertEqual(len([edge for edge in usage["edges"] if edge["predicate"] == "USES"]), 2)
        self.assertTrue(usage["evidence"])
        filtered_usage = query_usage(graph, "Method B", "Dataset D")
        self.assertEqual(len([edge for edge in filtered_usage["edges"] if edge["predicate"] == "EVALUATES_ON"]), 1)

    def test_wrong_quote_is_rejected(self):
        candidates = copy.deepcopy(self.candidates)
        self.edge(candidates, "e-outperform")["evidence"][0]["quote"] = "Method B achieved F1 0.99 and defeated every baseline."
        graph, _ = self.build(candidates)
        self.assertEqual(graph["summary"]["edges"], 6)
        rejected = next(item for item in graph["rejected"] if item["candidate_id"] == "e-outperform")
        self.assertTrue(any("continuous substring" in reason for reason in rejected["reasons"]))

    def test_missing_evidence_is_rejected(self):
        candidates = copy.deepcopy(self.candidates)
        self.edge(candidates, "e-outperform")["evidence"] = []
        graph, _ = self.build(candidates)
        rejected = next(item for item in graph["rejected"] if item["candidate_id"] == "e-outperform")
        self.assertTrue(any("at least one evidence" in reason for reason in rejected["reasons"]))

    def test_missing_comparison_metric_is_rejected(self):
        candidates = copy.deepcopy(self.candidates)
        del self.edge(candidates, "e-outperform")["conditions"]["metric"]
        graph, _ = self.build(candidates)
        rejected = next(item for item in graph["rejected"] if item["candidate_id"] == "e-outperform")
        self.assertTrue(any("conditions.metric" in reason for reason in rejected["reasons"]))

    def test_wrong_numeric_direction_is_rejected(self):
        candidates = copy.deepcopy(self.candidates)
        conditions = self.edge(candidates, "e-outperform")["conditions"]
        conditions["subject_value"] = 0.85
        conditions["object_value"] = 0.88
        graph, _ = self.build(candidates)
        rejected = next(item for item in graph["rejected"] if item["candidate_id"] == "e-outperform")
        self.assertTrue(any("contradict" in reason for reason in rejected["reasons"]))

    def test_background_mention_cannot_create_fact_edge(self):
        candidates = copy.deepcopy(self.candidates)
        self.edge(candidates, "e-use-b-01")["assertion_type"] = "background_mention"
        graph, _ = self.build(candidates)
        rejected = next(item for item in graph["rejected"] if item["candidate_id"] == "e-use-b-01")
        self.assertTrue(any("cannot support" in reason for reason in rejected["reasons"]))

    def test_same_name_researchers_remain_distinct(self):
        graph, _ = self.build()
        researchers = [node for node in graph["nodes"] if node["type"] == "Researcher" and node["name"] == "Alex Doe"]
        self.assertEqual(len(researchers), 2)
        self.assertNotEqual(researchers[0]["node_id"], researchers[1]["node_id"])
        self.assertEqual(graph["review"][0]["review_type"], "possible_same_name_conflict")

    def test_case_result_contains_required_status_and_review_fields(self):
        graph, _ = self.build()
        comparison = query_compare(graph, "Method B", "Dataset D", "F1")
        result = make_case_result(
            case_id="synthetic-test", graph=graph, queries=[comparison],
            undetermined=["Whether the two researchers are identical"], synthetic=True,
        )
        self.assertEqual(result["case_id"], "synthetic-test")
        self.assertEqual(result["run_status"]["status"], "partial")
        self.assertTrue(result["is_synthetic_example"])
        self.assertEqual(len(result["input"]["documents"]), 2)
        self.assertTrue(result["main_result"]["queries"])
        self.assertTrue(result["evidence"])
        self.assertTrue(result["uncertainties"]["review"])
        self.assertTrue(result["handoff"])

    def test_runtime_failure_is_distinct_from_insufficient_evidence(self):
        failed = make_case_result(case_id="failed-test", task_result=None, issue_type="runtime_failure")
        unresolved = make_case_result(case_id="unresolved-test", task_result=None, issue_type="insufficient_evidence")
        self.assertEqual(failed["run_status"]["status"], "failed")
        self.assertEqual(failed["run_status"]["issue_type"], "runtime_failure")
        self.assertEqual(unresolved["run_status"]["status"], "unresolved")
        self.assertEqual(unresolved["run_status"]["issue_type"], "insufficient_evidence")

    def test_source_parser_preserves_pages_and_paragraph_ids(self):
        paper = self.sources[0]
        self.assertEqual({item["page"] for item in paper["paragraphs"]}, {1, 2})
        conclusion = next(item for item in paper["paragraphs"] if "This experiment supports" in item["text"])
        self.assertEqual(conclusion["paragraph_id"], "paper-01:p0002:para003")
        self.assertEqual(conclusion["section"], "2 Experiments")


if __name__ == "__main__":
    unittest.main(verbosity=2)
