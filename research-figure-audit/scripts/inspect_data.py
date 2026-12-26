#!/usr/bin/env python3
"""Inspect a table or SQLite database and preserve an auditable raw snapshot."""

import argparse
import json
import sys
from pathlib import Path

from figure_lib import WorkflowError, is_sqlite, load_source, profile_frame, sqlite_schema, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="CSV/TSV/JSON/Excel/SQLite path")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--table", help="SQLite table; omit with --query")
    parser.add_argument("--query", help="Read-only SELECT query")
    parser.add_argument("--query-file", help="UTF-8 file containing a SELECT query")
    parser.add_argument("--sheet", default=None, help="Excel sheet name or index")
    args = parser.parse_args()
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    try:
        if is_sqlite(args.input) and not args.table and not args.query and not args.query_file:
            report = {"source": str(args.input), "database_schema": sqlite_schema(args.input),
                      "next_step": "Select a table or write an explicit read-only SELECT query, then rerun inspection"}
            write_json(output / "profile.json", report)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0
        query = Path(args.query_file).read_text(encoding="utf-8") if args.query_file else args.query
        if query and not query.lstrip().upper().startswith(("SELECT", "WITH")):
            raise WorkflowError("Only read-only SELECT/WITH queries are accepted")
        source = {"path": args.input, "table": args.table, "query": query, "sheet": args.sheet}
        frame, source_info = load_source(source)
        report = profile_frame(frame, source_info)
        frame.drop(columns=["_source_row"]).to_csv(output / "source_snapshot.csv", index=False)
        write_json(output / "profile.json", report)
        (output / "source_query.txt").write_text(query or ("table: " + args.table if args.table else "direct file load"), encoding="utf-8")
        print(json.dumps({"status": "success", "rows": report["rows"], "columns": report["columns"],
                          "output_dir": str(output), "warnings": report["warnings"]}, ensure_ascii=False, indent=2))
        return 0
    except WorkflowError as exc:
        failure = {"status": "failed", "failure_class": "input_or_query_failure", "reason": str(exc),
                   "manual_takeover": "Check input path, schema, column names and query; do not fabricate missing data"}
        write_json(output / "profile.json", failure)
        print(json.dumps(failure, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
