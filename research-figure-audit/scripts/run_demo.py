#!/usr/bin/env python3
"""Run the explicitly synthetic example; never use this as an official answer."""

import argparse
import json
from pathlib import Path

from figure_lib import render_figure, validate_case_output, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    spec = json.loads((root / "examples" / "figure_spec.json").read_text(encoding="utf-8"))
    spec["source"]["path"] = str(root / "examples" / "synthetic_measurements.csv")
    spec["synthetic_example"] = True
    manifest = render_figure(spec, output)
    result = {
        "case_id": "synthetic-public-interface-demo",
        "is_synthetic_example": True,
        "status": "success",
        "analysis_result": {
            "figure": f"{manifest['figure']}.png",
            "vector_figures": [f"{manifest['figure']}.svg", f"{manifest['figure']}.pdf"],
            "plot_data": f"{manifest['figure']}_plot_data.csv",
            "statistics": f"{manifest['figure']}_stats.json",
            "caption": f"{manifest['figure']}_caption.md",
            "pearson_r": manifest["analysis"]["pearson_r"],
        },
        "sources": [{"input": "examples/synthetic_measurements.csv", "sha256": manifest["source"]["sha256"]}],
        "uncertainty": [],
        "limitations": ["Synthetic two-group measurements demonstrate interface only; they are not official case data or benchmark results"],
        "change_records": manifest["cleaning"]["operations"],
        "quality": manifest["quality"],
    }
    write_json(output / "result.json", result)
    validation = validate_case_output(output, require_figure=True)
    write_json(output / "validation.json", validation)
    print(json.dumps({"example": "synthetic", "result": str(output / "result.json"),
                      "validation": validation["status"], "figure": manifest["figure"]}, ensure_ascii=False, indent=2))
    return 0 if validation["status"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
