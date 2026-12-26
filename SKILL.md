---
name: evidence-kg
description: This skill should be used when reading scientific papers or research materials to build an evidence-traceable literature knowledge graph, extract grounded entities and relations, verify citations and comparisons, normalize aliases conservatively, or answer method-comparison, conclusion-provenance, and method-usage queries. It supports TXT, Markdown, optionally PDF, and returns page, section, paragraph, and verbatim-quote evidence for 科研阅读、文献问答、实体关系抽取、证据核验和知识图谱构建任务.
agent_created: true
---

# EvidenceKG

## Overview

Build a small, verifiable graph of papers, methods, tasks or datasets, metrics, and conclusions. Treat evidence traceability as a hard requirement: no node, relation, or alias merge enters the formal graph without a matching source quotation.

Use the deterministic scripts for parsing, validation, storage, export, and queries. Use model reasoning only for task routing and candidate extraction; never let model confidence replace source validation.

## Non-negotiable rules

- Extract only objects and relations stated in the supplied material.
- Copy each quote as a continuous fragment from one source paragraph; do not paraphrase evidence.
- Preserve relation direction, dataset, metric, experimental setting, and units.
- Distinguish author results from cited results, background mentions, hypotheses, and uncertainty.
- Reject unsupported relations instead of weakening validation rules.
- Keep same-name researchers separate unless explicit identity evidence supports a merge.
- Report missing information as `未报告`, uncertain judgments as `无法确定`, and contradictions as `材料冲突`.
- Do not treat synthetic examples as answers to organizer-provided cases.

## Workflow

### 1. Route the research-reading task

Identify whether the request concerns translation, question answering, extraction, verification, graph construction, or a combination. Read `references/extraction_checklist.md` before extraction or verification.

For translation and ordinary question answering, parse the source and cite page, section, paragraph, and quotation in the answer. Build a graph only when requested or when it materially supports the task.

### 2. Parse documents without losing locations

Create a separate working directory for outputs. Parse each TXT, Markdown, or PDF into source JSON:

```bash
python scripts/parse_document.py paper.pdf --doc-id paper-01 --title "Paper title" --output work/sources/paper-01.json
```

Use `[PAGE 2]` markers or form-feed characters in plain text to delimit pages. Without markers, assign the text to page 1 and avoid inventing page numbers.

Use PDF parsing only when PyMuPDF (`fitz`) or `pypdf` is already available. Otherwise, obtain a text conversion or request permission before installing a dependency. Inspect extraction quality before continuing, especially for tables, formulas, and scanned pages.

### 3. Extract constrained candidates

Read `references/schema.md` and `schemas/candidates.schema.json`. Create one candidate JSON containing `nodes`, `edges`, and optional `alias_links`.

Use stable, unique `candidate_id` values for candidate references. Bind every candidate to `doc_id`, `paragraph_id`, and a verbatim `quote`. Use only the allowed entity and relation types. Add `assertion_type` and `evidence_strength` to every edge.

For `OUTPERFORMS`, record `dataset`, `metric`, and `basis`. For numerical comparisons, also record both values and `higher_is_better`; the validator checks both direction and presence of the values in the quotation.

Treat `examples/candidates.json` as a format example, not as reusable scientific content.

### 4. Validate and export

Run:

```bash
python scripts/validate_graph.py --candidates work/candidates.json --sources work/sources/paper-01.json --output-dir work/graph
```

Add more source JSON paths after `--sources` for multiple papers. Inspect `rejected.jsonl`, `review.jsonl`, and `conflicts.jsonl` before using the graph.

The build produces:

- `nodes.jsonl`, `edges.jsonl`, `evidence.jsonl` as the graph foundation;
- `alias_links.jsonl` with merge reasons and evidence;
- `rejected.jsonl` for invalid or unsupported candidates;
- `review.jsonl` for unresolved same-name identities;
- `conflicts.jsonl` for incompatible relations;
- `graph.json` and `graph.graphml` for reuse;
- `report.md` for human review.

Correct a rejected candidate only when the original material supports the correction. Never bypass quote, relation, condition, or direction checks to increase graph size.

### 5. Run the three evidence-returning queries

Compare methods under a defined scope:

```bash
python scripts/query_graph.py --graph work/graph/graph.json compare --method "Method B" --dataset "Dataset D" --metric "F1" --output work/query-compare.json
```

Trace conclusion support and contradiction:

```bash
python scripts/query_graph.py --graph work/graph/graph.json conclusion --conclusion "Conclusion C" --output work/query-conclusion.json
```

Find papers, evaluation targets, and metrics for a method or verified alias:

```bash
python scripts/query_graph.py --graph work/graph/graph.json usage --method "MB" --output work/query-usage.json
```

Each query returns an answer, matching edges, a result subgraph, evidence records, and unresolved items. An empty result means `未报告满足条件的关系`, not a negative scientific conclusion.

### 6. Deliver a reviewable answer

Return results in this order:

1. Direct answer or task result.
2. Applicable dataset, metric, setting, and other conditions.
3. Evidence table with document, page, section, paragraph, and original quotation.
4. Result subgraph or exported graph paths when graph construction is requested.
5. Rejected, unresolved, missing, and conflicting information.

Keep the answer concise, but retain enough original text for independent verification.

### 7. Finalize one structured result per case

Always create `case_result.json` with the organizer-provided case identifier:

```bash
python scripts/finalize_case.py --case-id "case-01" --graph work/graph/graph.json --queries work/query-compare.json work/query-conclusion.json work/query-usage.json --output work/case_result.json
```

For translation, question answering, extraction, or verification without a graph, place the main answer and structured fields in a JSON file and pass it through `--result`; pass source JSON through `--sources` and any additional evidence array through `--evidence`.

Use these status values consistently:

- `success`: all requested results are complete and key conclusions have evidence;
- `partial`: some results are available, but material is missing or candidates remain rejected or unresolved;
- `unresolved`: the supplied evidence cannot support a determination;
- `refused`: the task cannot be performed, with a specific reason;
- `failed`: parsing, validation, or runtime execution did not complete.

Set `issue_type` to `missing_material`, `insufficient_evidence`, `parse_failure`, `validation_failure`, `runtime_failure`, `policy_refusal`, or `other` as appropriate. Record missing files or fields under `missing_material`, undetermined scientific questions under `undetermined`, and actionable locations under `handoff`. Never collapse missing material, insufficient evidence, and runtime failure into one generic error.

The result follows `schemas/case_result.schema.json` and retains input identifiers, main results, evidence, status, uncertainties, output paths, and manual takeover locations. Set `--synthetic` only for examples; never mark an organizer-provided case as synthetic.

## Self-test and demonstration

Run the standard-library unit tests:

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

Run the synthetic two-paper demonstration:

```bash
python scripts/run_demo.py --output-dir work/demo
```

Use the demo to verify installation and inspect expected outputs. Do not copy its entities or conclusions into real cases.

## Resources

- `references/schema.md`: entity, relation, evidence, assertion, and alias rules.
- `references/extraction_checklist.md`: task routing and scientific-reading checks.
- `references/api_reference.md`: complete command-line and file-format reference.
- `references/runtime.md`: Python version, installation, optional dependency sources, and path conditions.
- `requirements.txt` and `requirements-pdf.txt`: mandatory and optional dependency declarations.
- `schemas/candidates.schema.json`: machine-readable candidate JSON Schema.
- `schemas/case_result.schema.json`: uniform per-case output Schema.
- `scripts/parse_document.py`: page- and paragraph-aware source parser.
- `scripts/evidence_kg_lib.py`: deterministic validation, export, and query library.
- `scripts/validate_graph.py`: graph builder and evidence validator.
- `scripts/query_graph.py`: comparison, conclusion, and usage queries.
- `scripts/finalize_case.py`: uniform per-case result and status assembler.
- `scripts/run_demo.py`: end-to-end synthetic demonstration.
- `tests/test_workflow.py`: valid workflow and adversarial rejection tests.
