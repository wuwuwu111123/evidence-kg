#!/usr/bin/env python3
"""Run evidence-returning comparison, conclusion, and method-usage queries."""

import argparse
import json
from pathlib import Path

from evidence_kg_lib import load_graph, query_compare, query_conclusion, query_usage, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph", required=True, help="Path to graph.json")
    subparsers = parser.add_subparsers(dest="command", required=True)

    compare = subparsers.add_parser("compare", help="Find OUTPERFORMS relations for a method")
    compare.add_argument("--method", required=True)
    compare.add_argument("--dataset")
    compare.add_argument("--metric")
    compare.add_argument("--direction", choices=["outperforms", "outperformed_by"], default="outperforms")
    compare.add_argument("--output")

    conclusion = subparsers.add_parser("conclusion", help="Trace support and contradiction evidence for a conclusion")
    conclusion.add_argument("--conclusion", required=True)
    conclusion.add_argument("--output")

    usage = subparsers.add_parser("usage", help="Find papers, datasets or tasks, and metrics associated with a method")
    usage.add_argument("--method", required=True)
    usage.add_argument("--task")
    usage.add_argument("--output")

    args = parser.parse_args()
    graph = load_graph(args.graph)
    if args.command == "compare":
        result = query_compare(graph, args.method, args.dataset, args.metric, args.direction)
    elif args.command == "conclusion":
        result = query_conclusion(graph, args.conclusion)
    else:
        result = query_usage(graph, args.method, args.task)

    if args.output:
        write_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
