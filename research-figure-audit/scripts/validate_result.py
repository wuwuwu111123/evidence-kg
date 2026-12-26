#!/usr/bin/env python3
"""Validate case result fields, figure artifact hashes and PNG resolution."""

import argparse
import json
import sys
from pathlib import Path

from figure_lib import validate_case_output, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, help="Case output containing result.json")
    parser.add_argument("--case", help="Original case.json used to check case_id and output_contract fields")
    parser.add_argument("--require-figure", action="store_true")
    parser.add_argument("--report", help="Validation JSON path; default OUTPUT_DIR/validation.json")
    args = parser.parse_args()
    output = Path(args.output_dir)
    case = json.loads(Path(args.case).read_text(encoding="utf-8")) if args.case else None
    report = validate_case_output(output, case=case, require_figure=args.require_figure)
    report_path = Path(args.report) if args.report else output / "validation.json"
    write_json(report_path, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
