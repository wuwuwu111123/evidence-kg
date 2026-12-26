---
name: research-figure-audit
description: This skill should be used for scientific CSV, TSV, JSON, Excel or SQLite analysis that requires an actual reproducible figure, statistics, captions, data-quality checks, publication-ready SVG/PDF/high-DPI PNG export, or verification that visual elements match source data. It supports chart selection, explicit cleaning, error-bar definitions, correlation and prediction diagnostics, figure-data lineage, and structured case results with honest uncertainty.
agent_created: true
---

# Research Figure Audit

## Purpose

Turn scientific tables or SQLite query results into reproducible, publication-ready figures while preserving the chain from raw input to every plotted value. Focus on chart-data fit, visual encoding, self-contained captions, readable export and element-level auditability rather than decorative plotting.

## Non-negotiable rules

- Read the actual `/input/case.json`, `/input/task.md`, data dictionary and supplied materials before analysis. Never infer a task or scientific result from a dataset name.
- Preserve every original `output_contract` field and `case_id` in `/app/output/result.json`; add evidence fields without replacing requested fields.
- Create `/app/work` and `/app/output`. Save an honest partial `result.json` early, then improve it. Work within the runtime budget.
- Never submit prepared official answers, invent observations, silently delete anomalies, fabricate significance, or claim an unrun comparison.
- Distinguish missing material, indeterminate interpretation, failed query/execution and partial completion. Record the exact manual takeover point.
- Treat input files as read-only. Record SHA-256, schema, query, row counts, cleaning rules, code, package versions and plotted rows.
- Produce real editable/vector artifacts and rendered previews when figures are requested. A textual chart recommendation alone is incomplete.

## Execution workflow

### 1. Extract the contract and inventory inputs

Read the complete case and task statement. List `/input` recursively. Identify requested statistics, figures, formats, units, group definitions, error bars, significance, panels and output fields. Build a small checklist mapping each requirement to an output file and verification step.

Inspect `environment/resources.yaml` when supplied. Use the provided scientific Python and SQLite tools. Install nothing unless the runtime permits it and the dependency is documented.

### 2. Inspect before transforming

For CSV/TSV/JSON/Excel, run:

```bash
python /skills/weekly-skill/scripts/inspect_data.py --input /input/DATA.csv --output-dir /app/work/inspect
```

For SQLite, first inspect all tables and columns:

```bash
python /skills/weekly-skill/scripts/inspect_data.py --input /input/DATA.sqlite --output-dir /app/work/inspect
```

Then select an explicit table or read-only SELECT/WITH query:

```bash
python /skills/weekly-skill/scripts/inspect_data.py --input /input/DATA.sqlite --query-file /app/work/query.sql --output-dir /app/work/inspect_query
```

Read `profile.json`, field samples, missingness, duplicate count and numeric summaries. Check the data dictionary against actual dtypes; do not coerce identifiers or categorical codes into continuous measurements without justification. Preserve `source_snapshot.csv`, `source_query.txt` and the original hash.

### 3. Declare analysis and cleaning rules

Write the rules before plotting. Record filters, duplicate handling, missing-data exclusions, unit conversions, aggregation, formulas and row counts. Never silently winsorize, impute, remove outliers or average repeated measurements.

Use robust statistics or a transformed axis only when the task and data support it. Label every transformation. For inferential tests, check applicability, report test statistic, degrees of freedom when applicable, exact effect size and uncertainty; address multiple comparisons. Do not add significance letters or stars from visual separation alone.

### 4. Select an honest encoding

- Use scatter plots for two continuous measurements; add identity or fit lines only with definitions and numerical summaries.
- Use lines for ordered/time x values, not unordered categories.
- Use histograms or box plots with raw points for distributions; report n and avoid hiding small samples.
- Use bars for explicitly aggregated category summaries or counts. Keep a zero baseline by default and declare mean/median/sum/count and error-bar meaning.
- Use correlation heatmaps only for a numeric matrix; state method, pairwise missingness and fixed color range. Do not imply causation.
- Avoid pie charts for precise unordered comparisons, dual axes that invite false correspondence, and area/angle encodings when position/length suffices.
- Facet, filter or aggregate when categories exceed readable limits. Use color plus shape/line style and an Okabe-Ito palette; verify grayscale readability.

Read `references/chart_rules.md` for edge cases and annotation rules.

### 5. Render through an auditable specification

Copy `examples/figure_spec.json` as a starting point, replace all values with case-specific values, and save the completed spec under `/app/output`. Run:

```bash
python /skills/weekly-skill/scripts/plot_figure.py --spec /app/output/figure_spec.json --output-dir /app/output/figure
```

Supported generic charts: `scatter`, `line`, `bar`, `hist`, `box`, `correlation`. Use `identity_line` for predicted-versus-observed diagnostics and `trendline` for a declared linear fit. Require an explicit `error_definition` whenever error bars are requested. Use English labels or configure an installed CJK font; never accept tofu glyphs.

For multiple figures, use separate named specs and output directories. For analysis outside generic capabilities, write a case-specific `/app/output/analysis.py` using the same source hash, cleaning records, plotted-data CSV, caption, manifest and export standards. Do not force a complex task into an unsuitable template.

### 6. Audit figure elements and numerical results

For every figure inspect:

- source hash, SQL/query and raw row count;
- retained and excluded row counts with reasons;
- x/y/hue/panel mappings, units, axis type and tick labels;
- group n, statistic, error-bar definition, color scale and fitted/identity line formula;
- caption independence, sample size, methods, limitations and panel labels;
- final physical width, minimum font size, legend placement, color-plus-shape encoding and absence of clipping;
- SVG and PDF existence plus PNG at 300 dpi or higher; 600 dpi is the default.

Use the generated `*_plot_data.csv`, `*_stats.json`, `*_caption.md` and `*_figure_manifest.json` to reconcile every displayed summary with source rows. Open the rendered PNG when image inspection is available; a successful file write does not prove readability.

### 7. Finalize and validate the case

Keep actual results and editable artifacts under `/app/output`, including `result.json`, analysis code, cleaned data or query results, statistics, figures, captions, specs, logs and change records. Preserve original contract fields exactly. Use `success` only when all required outputs are complete and checked; otherwise use `partial`, `unresolved`, `refused` or `failed` with reasons.

Run:

```bash
python /skills/weekly-skill/scripts/validate_result.py --output-dir /app/output --case /input/case.json --require-figure
```

Resolve hash mismatches, missing contract fields, absent figures and low-resolution exports. Record residual semantic limitations in `uncertainty`; automated validation cannot judge scientific correctness or visual aesthetics.

## Output contract

Read `references/output_contract.md` before writing the final JSON. Use these evidence fields alongside all case-specific fields:

- `case_id`: exact input identifier;
- `status`: success/partial/unresolved/refused/failed;
- `sources`: input IDs/paths, hashes, tables/queries and field/row locators;
- `uncertainty`: missing material, ambiguous definitions and unverified assumptions;
- `change_records`: every cleaning, transformation, aggregation and manual correction;
- analysis outputs: requested answers, cleaned tables, statistics, code and figure artifact paths;
- quality evidence: raw profile, validation report, runtime versions and failure logs.

## Failure handling

- **Material missing:** identify the absent file/field, mark affected outputs unresolved, retain unaffected analyses.
- **Cannot determine:** list plausible interpretations and the required clarification; do not choose silently.
- **Query/analysis failure:** preserve SQL or code, error text, inputs and manual takeover location.
- **Figure/export failure:** retain cleaned data, statistics and spec; report missing preview or vector artifact honestly.
- **Partial budget:** prioritize a valid `result.json`, raw evidence and one correct required figure over many unchecked figures.

## Resources

- `references/chart_rules.md`: chart, encoding, statistics, caption and publication rules.
- `references/output_contract.md`: result statuses, evidence and exception semantics.
- `references/runtime.md`: dependencies, installation, fonts, limits and reproducibility.
- `references/api_reference.md`: complete spec fields and command-line interface.
- `schemas/figure_spec.schema.json`: machine-readable generic figure specification.
- `scripts/inspect_data.py`: schema/profile/raw snapshot and SQLite inspection.
- `scripts/plot_figure.py`: plotting, statistics, captions, export and lineage manifest.
- `scripts/validate_result.py`: contract, artifact hash and DPI checks.
- `examples/`: explicitly synthetic minimum interface example, never an official answer.
- `tests/test_workflow.py`: synthetic unit and integration tests.
