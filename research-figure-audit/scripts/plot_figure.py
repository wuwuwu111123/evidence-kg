#!/usr/bin/env python3
"""Render a scientific figure from a JSON spec with data and audit artifacts."""

import argparse
import json
import sys
from pathlib import Path

from figure_lib import VERSION, WorkflowError, render_figure, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, help="UTF-8 figure specification JSON")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    try:
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
        manifest = render_figure(spec, output)
        print(json.dumps({"status": manifest["quality"]["status"], "figure": manifest["figure"],
                          "output_dir": str(output), "warnings": manifest["quality"]["warnings"]},
                         ensure_ascii=False, indent=2))
        return 0
    except (WorkflowError, json.JSONDecodeError, OSError) as exc:
        failure = {"status": "failed", "failure_class": "figure_generation_failure", "reason": str(exc),
                   "skill_version": VERSION, "manual_takeover": "Inspect the spec, source schema and cleaning rules; retain any earlier partial outputs"}
        write_json(output / "figure_failure.json", failure)
        print(json.dumps(failure, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
