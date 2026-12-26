#!/usr/bin/env python3
"""Validate candidate nodes and edges, then export an evidence-bound graph."""

import argparse
import json
from pathlib import Path

from evidence_kg_lib import build_graph, read_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", required=True, help="Candidate JSON conforming to the EvidenceKG schema")
    parser.add_argument("--sources", nargs="+", required=True, help="Source JSON files produced by parse_document.py")
    parser.add_argument("--output-dir", required=True, help="Directory for JSONL, GraphML, graph.json, and report.md")
    parser.add_argument("--fail-on-rejected", action="store_true", help="Return exit code 2 when any candidate is rejected")
    args = parser.parse_args()

    candidates = read_json(args.candidates)
    sources = [read_json(path) for path in args.sources]
    graph = build_graph(candidates, sources, args.output_dir)
    result = {"output_dir": str(Path(args.output_dir).resolve()), **graph["summary"]}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.fail_on_rejected and graph["rejected"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
