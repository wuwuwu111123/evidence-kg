#!/usr/bin/env python3
"""Assemble a uniform structured result for one research-reading case."""

import argparse
import json

from evidence_kg_lib import load_graph, make_case_result, read_json, write_json

STATUSES = ["success", "partial", "unresolved", "refused", "failed"]
ISSUE_TYPES = [
    "none", "missing_material", "insufficient_evidence", "parse_failure",
    "validation_failure", "runtime_failure", "policy_refusal", "other",
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-id", required=True, help="Organizer-provided or local case identifier")
    parser.add_argument("--graph", help="Optional graph.json for graph-construction cases")
    parser.add_argument("--queries", nargs="*", default=[], help="Optional query result JSON files")
    parser.add_argument("--sources", nargs="*", default=[], help="Optional parsed source JSON files")
    parser.add_argument("--result", help="Optional JSON file containing translation, answer, extraction, or verification results")
    parser.add_argument("--evidence", help="Optional JSON array of additional evidence objects")
    parser.add_argument("--status", choices=STATUSES, help="Explicit status; otherwise derive a conservative status")
    parser.add_argument("--issue-type", choices=ISSUE_TYPES, default="none")
    parser.add_argument("--reason", default="", help="Human-readable status or failure reason")
    parser.add_argument("--missing", nargs="*", default=[], help="Missing materials or required fields")
    parser.add_argument("--undetermined", nargs="*", default=[], help="Questions that cannot be determined from the material")
    parser.add_argument("--handoff", nargs="*", default=[], help="Manual takeover locations and instructions")
    parser.add_argument("--synthetic", action="store_true", help="Mark the result as a synthetic example, never a formal case result")
    parser.add_argument("--output", required=True, help="Output case_result.json")
    args = parser.parse_args()

    if not any((args.graph, args.queries, args.result)):
        parser.error("Provide at least --graph, --queries, or --result")
    graph = load_graph(args.graph) if args.graph else None
    queries = [read_json(path) for path in args.queries]
    sources = [read_json(path) for path in args.sources]
    documents = [{
        "doc_id": source.get("doc_id"), "title": source.get("title", ""),
        "source_sha256": source.get("source_sha256", ""),
    } for source in sources] if sources else None
    task_result = read_json(args.result) if args.result else None
    extra_evidence = read_json(args.evidence) if args.evidence else []
    if not isinstance(extra_evidence, list):
        parser.error("--evidence must reference a JSON array")
    result = make_case_result(
        case_id=args.case_id, graph=graph, queries=queries, documents=documents,
        task_result=task_result, extra_evidence=extra_evidence, status=args.status,
        status_reason=args.reason, issue_type=args.issue_type, missing=args.missing,
        undetermined=args.undetermined, handoff=args.handoff, synthetic=args.synthetic,
    )
    write_json(args.output, result)
    print(json.dumps({
        "output": args.output, "case_id": args.case_id,
        "status": result["run_status"], "evidence": len(result["evidence"]),
        "handoff": len(result["handoff"]),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
