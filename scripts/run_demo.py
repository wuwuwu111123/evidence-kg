#!/usr/bin/env python3
"""Run the synthetic two-paper EvidenceKG demonstration end to end."""

import argparse
import json
from pathlib import Path

from evidence_kg_lib import build_graph, make_case_result, query_compare, query_conclusion, query_usage, write_json
from parse_document import parse_document


def main():
    skill_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=str(skill_root / "examples" / "output"))
    args = parser.parse_args()
    output = Path(args.output_dir)
    source_output = output / "sources"
    source_output.mkdir(parents=True, exist_ok=True)

    sources = []
    for doc_id, title in (
        ("paper-01", "Evidence Graphs for Scientific Comparison"),
        ("paper-02", "Replication of Method B"),
    ):
        document = parse_document(skill_root / "examples" / f"{doc_id}.txt", doc_id, title)
        document["source_path"] = f"examples/{doc_id}.txt"
        write_json(source_output / f"{doc_id}.json", document)
        sources.append(document)

    candidates_path = skill_root / "examples" / "candidates.json"
    candidates = json.loads(candidates_path.read_text(encoding="utf-8"))
    graph = build_graph(candidates, sources, output)
    queries = {
        "query-compare.json": query_compare(graph, "Method B", "Dataset D", "F1"),
        "query-conclusion.json": query_conclusion(graph, "Conclusion C: attention improves citation classification"),
        "query-usage.json": query_usage(graph, "MB"),
    }
    for filename, result in queries.items():
        write_json(output / filename, result)
    case_result = make_case_result(
        case_id="synthetic-demo-01", graph=graph, queries=list(queries.values()),
        undetermined=["Whether the two Alex Doe records represent the same person"],
        synthetic=True,
    )
    write_json(output / "case_result.json", case_result)
    print(json.dumps({
        "output_dir": str(output.resolve()), "graph": graph["summary"],
        "run_status": case_result["run_status"],
        "queries": {name: result["answer"] for name, result in queries.items()},
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
