#!/usr/bin/env python3
"""Deterministic validation, storage, export, and query helpers for EvidenceKG."""

import json
import re
import unicodedata
import hashlib
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

NODE_TYPES = {"Paper", "Researcher", "Method", "Task", "Dataset", "Metric", "Conclusion"}
PREDICATES = {"USES", "EVALUATES_ON", "MEASURED_BY", "OUTPERFORMS", "SUPPORTS", "CONTRADICTS"}
ASSERTION_TYPES = {"author_result", "cited_result", "background_mention", "hypothesis", "uncertain"}
EVIDENCE_STRENGTHS = {"direct", "indirect", "uncertain"}
NON_FACT_ASSERTIONS = {"background_mention", "hypothesis", "uncertain"}
DIRECT_ONLY_PREDICATES = {"OUTPERFORMS", "SUPPORTS", "CONTRADICTS"}
PREFIXES = {
    "Paper": "paper", "Researcher": "researcher", "Method": "method",
    "Task": "task", "Dataset": "dataset", "Metric": "metric", "Conclusion": "conclusion",
}


def normalize_text(value):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(value))).strip()


def normalize_name(value):
    value = normalize_text(value).casefold()
    value = re.sub(r"[\s\-_‐‑‒–—]+", " ", value)
    return value.strip()


def stable_hash(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def write_jsonl(path, records):
    content = "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in records)
    Path(path).write_text(content, encoding="utf-8")


class SourceIndex:
    def __init__(self, sources):
        self.documents = {}
        self.paragraphs = {}
        for source in sources:
            doc_id = source.get("doc_id")
            if not doc_id or doc_id in self.documents:
                raise ValueError(f"Missing or duplicate doc_id: {doc_id}")
            self.documents[doc_id] = source
            for paragraph in source.get("paragraphs", []):
                paragraph_id = paragraph.get("paragraph_id")
                if not paragraph_id or paragraph_id in self.paragraphs:
                    raise ValueError(f"Missing or duplicate paragraph_id: {paragraph_id}")
                self.paragraphs[paragraph_id] = (doc_id, paragraph)

    def validate(self, raw_items, owner_label):
        errors = []
        validated = []
        if not isinstance(raw_items, list) or not raw_items:
            return [], [f"{owner_label}: at least one evidence item is required"]
        for index, item in enumerate(raw_items):
            label = f"{owner_label}.evidence[{index}]"
            if not isinstance(item, dict):
                errors.append(f"{label}: evidence must be an object")
                continue
            doc_id = item.get("doc_id")
            paragraph_id = item.get("paragraph_id")
            quote = item.get("quote")
            if doc_id not in self.documents:
                errors.append(f"{label}: unknown doc_id {doc_id!r}")
                continue
            if paragraph_id not in self.paragraphs:
                errors.append(f"{label}: unknown paragraph_id {paragraph_id!r}")
                continue
            actual_doc_id, paragraph = self.paragraphs[paragraph_id]
            if actual_doc_id != doc_id:
                errors.append(f"{label}: paragraph belongs to {actual_doc_id}, not {doc_id}")
                continue
            if "page" in item and item["page"] != paragraph["page"]:
                errors.append(f"{label}: page {item['page']} does not match source page {paragraph['page']}")
            if not isinstance(quote, str) or not quote.strip():
                errors.append(f"{label}: quote must be a non-empty string")
                continue
            if normalize_text(quote) not in normalize_text(paragraph.get("text", "")):
                errors.append(f"{label}: quote is not a continuous substring of the source paragraph")
                continue
            validated.append({
                "doc_id": doc_id,
                "page": paragraph["page"],
                "section": paragraph.get("section", "Unsectioned"),
                "paragraph_id": paragraph_id,
                "quote": quote,
            })
        return validated, errors


class UnionFind:
    def __init__(self, items):
        self.parent = {item: item for item in items}

    def find(self, item):
        parent = self.parent[item]
        if parent != item:
            self.parent[item] = self.find(parent)
        return self.parent[item]

    def union(self, left, right):
        left_root, right_root = self.find(left), self.find(right)
        if left_root != right_root:
            self.parent[right_root] = left_root


class EvidenceRegistry:
    def __init__(self):
        self.records = []
        self.seen = {}

    def add(self, owner_type, owner_id, items):
        ids = []
        for item in items:
            key = (owner_type, owner_id, item["doc_id"], item["paragraph_id"], normalize_text(item["quote"]))
            if key in self.seen:
                ids.append(self.seen[key])
                continue
            evidence_id = f"evidence-{len(self.records) + 1:04d}"
            record = {"evidence_id": evidence_id, "owner_type": owner_type, "owner_id": owner_id, **item}
            self.records.append(record)
            self.seen[key] = evidence_id
            ids.append(evidence_id)
        return ids


def rejection(kind, candidate_id, errors):
    return {"candidate_type": kind, "candidate_id": candidate_id, "reasons": errors}


def validate_relation_types(node_type, predicate, object_type):
    if predicate == "USES":
        return node_type == "Paper" and object_type == "Method"
    if predicate == "EVALUATES_ON":
        return node_type == "Method" and object_type in {"Dataset", "Task"}
    if predicate == "MEASURED_BY":
        return node_type == "Method" and object_type == "Metric"
    if predicate == "OUTPERFORMS":
        return node_type == "Method" and object_type == "Method"
    if predicate == "SUPPORTS":
        return node_type == "Paper" and object_type == "Conclusion"
    if predicate == "CONTRADICTS":
        return node_type in {"Paper", "Conclusion"} and object_type == "Conclusion"
    return False


def numeric_values_in_text(text):
    return [float(value) for value in re.findall(r"(?<![\w.])[-+]?\d*\.?\d+(?![\w.])", text)]


def validate_outperformance(edge, evidence_items):
    errors = []
    conditions = edge.get("conditions", {})
    for field in ("dataset", "metric", "basis"):
        if not conditions.get(field):
            errors.append(f"OUTPERFORMS requires conditions.{field}")
    basis = conditions.get("basis")
    if basis not in {"explicit_text", "numeric_values"}:
        errors.append("conditions.basis must be explicit_text or numeric_values")
    if basis == "numeric_values":
        try:
            subject_value = float(conditions["subject_value"])
            object_value = float(conditions["object_value"])
            higher_is_better = conditions["higher_is_better"]
            if not isinstance(higher_is_better, bool):
                errors.append("conditions.higher_is_better must be boolean")
            elif subject_value == object_value:
                errors.append("equal numeric values cannot support OUTPERFORMS")
            elif (subject_value > object_value) != higher_is_better:
                errors.append("numeric values contradict the claimed OUTPERFORMS direction")
            quoted_numbers = []
            for item in evidence_items:
                quoted_numbers.extend(numeric_values_in_text(item["quote"]))
            for label, expected in (("subject_value", subject_value), ("object_value", object_value)):
                if not any(abs(actual - expected) < 1e-12 for actual in quoted_numbers):
                    errors.append(f"conditions.{label}={expected} is not present in the evidence quote")
        except (KeyError, TypeError, ValueError):
            errors.append("numeric_values requires numeric subject_value, object_value, and boolean higher_is_better")
    return errors


def markdown_escape(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def graph_to_graphml(graph):
    namespace = "http://graphml.graphdrawing.org/xmlns"
    ET.register_namespace("", namespace)
    root = ET.Element(f"{{{namespace}}}graphml")
    for key_id, name, target in (
        ("node-name", "name", "node"), ("node-type", "type", "node"),
        ("edge-predicate", "predicate", "edge"), ("edge-conditions", "conditions", "edge"),
        ("edge-assertion", "assertion_type", "edge"), ("edge-evidence", "evidence", "edge"),
    ):
        ET.SubElement(root, f"{{{namespace}}}key", {
            "id": key_id, "for": target, "attr.name": name, "attr.type": "string",
        })
    graph_element = ET.SubElement(root, f"{{{namespace}}}graph", {"id": "EvidenceKG", "edgedefault": "directed"})
    for node in graph["nodes"]:
        element = ET.SubElement(graph_element, f"{{{namespace}}}node", {"id": node["node_id"]})
        for key_id, value in (("node-name", node["name"]), ("node-type", node["type"])):
            data = ET.SubElement(element, f"{{{namespace}}}data", {"key": key_id})
            data.text = str(value)
    evidence_by_id = {item["evidence_id"]: item for item in graph["evidence"]}
    for edge in graph["edges"]:
        element = ET.SubElement(graph_element, f"{{{namespace}}}edge", {
            "id": edge["edge_id"], "source": edge["subject"], "target": edge["object"],
        })
        locators = [
            f"{evidence_by_id[item]['doc_id']} p.{evidence_by_id[item]['page']} {evidence_by_id[item]['paragraph_id']}"
            for item in edge["evidence_ids"]
        ]
        values = (
            ("edge-predicate", edge["predicate"]),
            ("edge-conditions", json.dumps(edge.get("conditions", {}), ensure_ascii=False)),
            ("edge-assertion", edge["assertion_type"]),
            ("edge-evidence", "; ".join(locators)),
        )
        for key_id, value in values:
            data = ET.SubElement(element, f"{{{namespace}}}data", {"key": key_id})
            data.text = value
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def graph_to_markdown(graph):
    summary = graph["summary"]
    lines = [
        "# EvidenceKG 证据图谱报告", "",
    ]
    if graph.get("is_synthetic_example"):
        lines.extend(["> 合成最小调用示例，仅用于说明接口与自查，不是正式测试案例结果。", ""])
    lines.extend([
        f"主题：{graph.get('theme') or '未指定'}", "",
        f"节点 {summary['nodes']} 个；关系 {summary['edges']} 条；证据 {summary['evidence']} 条；"
        f"拒绝候选 {summary['rejected']} 条；待复核 {summary['review']} 条；冲突 {summary['conflicts']} 条。", "",
        "## 节点", "", "| ID | 类型 | 名称 | 别名 | 证据 |", "|---|---|---|---|---|",
    ])
    for node in graph["nodes"]:
        lines.append("| {node_id} | {type} | {name} | {aliases} | {count} 条 |".format(
            node_id=markdown_escape(node["node_id"]), type=node["type"],
            name=markdown_escape(node["name"]), aliases=markdown_escape(", ".join(node["aliases"])),
            count=len(node["evidence_ids"]),
        ))
    evidence_by_id = {item["evidence_id"]: item for item in graph["evidence"]}
    lines.extend(["", "## 别名合并依据", ""])
    if graph.get("alias_merges"):
        for merge in graph["alias_merges"]:
            lines.append(f"- {merge['source_node_id']}：{merge['reason']}")
            for evidence_id in merge["evidence_ids"]:
                item = evidence_by_id[evidence_id]
                lines.append(f"  - {item['doc_id']} 第 {item['page']} 页：{item['quote']}")
    else:
        lines.append("无。")
    lines.extend(["", "## 关系与证据", ""])
    for edge in graph["edges"]:
        lines.append(f"### {edge['subject']} —{edge['predicate']}→ {edge['object']}")
        lines.append("")
        lines.append(f"- 条件：`{json.dumps(edge.get('conditions', {}), ensure_ascii=False)}`")
        lines.append(f"- 陈述类型：{edge['assertion_type']}；证据强度：{edge['evidence_strength']}")
        for evidence_id in edge["evidence_ids"]:
            item = evidence_by_id[evidence_id]
            lines.append(f"- 证据：{item['doc_id']}，第 {item['page']} 页，{item['section']}，{item['paragraph_id']}")
            lines.append(f"  > {item['quote']}")
        lines.append("")
    lines.extend(["## 被拒绝候选", ""])
    if graph["rejected"]:
        for item in graph["rejected"]:
            lines.append(f"- {item['candidate_type']} `{item['candidate_id']}`：{'；'.join(item['reasons'])}")
    else:
        lines.append("无。")
    lines.extend(["", "## 待复核同名对象", ""])
    if graph["review"]:
        for item in graph["review"]:
            lines.append(f"- {item['reason']}：{', '.join(item['node_ids'])}")
    else:
        lines.append("无。")
    lines.extend(["", "## 冲突", ""])
    if graph["conflicts"]:
        for item in graph["conflicts"]:
            lines.append(f"- {item['reason']}：{', '.join(item['edge_ids'])}")
    else:
        lines.append("无。")
    lines.extend(["", "## 未确定项处理", "", "被拒绝候选、待复核对象和冲突均不得作为确定事实回答。材料未报告的信息应标记为“未报告”。"])
    return "\n".join(lines) + "\n"


def build_graph(candidates, sources, output_dir):
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    index = SourceIndex(sources)
    rejected = []
    valid_nodes = []
    seen_candidate_ids = set()

    for position, node in enumerate(candidates.get("nodes", [])):
        candidate_id = node.get("candidate_id", f"node-{position}") if isinstance(node, dict) else f"node-{position}"
        errors = []
        if not isinstance(node, dict):
            rejected.append(rejection("node", candidate_id, ["node must be an object"]))
            continue
        if candidate_id in seen_candidate_ids:
            errors.append("duplicate candidate_id")
        seen_candidate_ids.add(candidate_id)
        if node.get("type") not in NODE_TYPES:
            errors.append(f"invalid entity type {node.get('type')!r}")
        if not isinstance(node.get("name"), str) or not node["name"].strip():
            errors.append("name must be a non-empty string")
        evidence_items, evidence_errors = index.validate(node.get("evidence"), f"node {candidate_id}")
        errors.extend(evidence_errors)
        if errors:
            rejected.append(rejection("node", candidate_id, errors))
        else:
            valid_nodes.append({**node, "_position": position, "_validated_evidence": evidence_items})

    node_by_candidate = {node["candidate_id"]: node for node in valid_nodes}
    union_find = UnionFind(node_by_candidate)
    safe_name_groups = defaultdict(list)
    for node in valid_nodes:
        if node["type"] != "Researcher":
            safe_name_groups[(node["type"], normalize_name(node["name"]))].append(node["candidate_id"])
    for group in safe_name_groups.values():
        for candidate_id in group[1:]:
            union_find.union(group[0], candidate_id)

    valid_alias_links = []
    for position, link in enumerate(candidates.get("alias_links", [])):
        candidate_id = f"alias-{position}"
        if not isinstance(link, dict):
            rejected.append(rejection("alias", candidate_id, ["alias link must be an object"]))
            continue
        source, target = link.get("source"), link.get("target")
        errors = []
        if source not in node_by_candidate or target not in node_by_candidate:
            errors.append("alias endpoints must reference valid nodes")
        elif source == target:
            errors.append("alias endpoints must be different")
        elif node_by_candidate[source]["type"] != node_by_candidate[target]["type"]:
            errors.append("alias endpoints must have the same entity type")
        if not normalize_text(link.get("reason", "")):
            errors.append("alias merge reason is required")
        evidence_items, evidence_errors = index.validate(link.get("evidence"), f"alias {candidate_id}")
        errors.extend(evidence_errors)
        if errors:
            rejected.append(rejection("alias", candidate_id, errors))
        else:
            union_find.union(source, target)
            valid_alias_links.append({**link, "_validated_evidence": evidence_items})

    groups = defaultdict(list)
    for node in valid_nodes:
        groups[union_find.find(node["candidate_id"])].append(node)
    evidence_registry = EvidenceRegistry()
    nodes = []
    candidate_to_node_id = {}
    for members in groups.values():
        members.sort(key=lambda item: item["_position"])
        canonical = members[0]
        identity = f"{canonical['type']}|{normalize_name(canonical['name'])}"
        if canonical["type"] == "Researcher":
            identity += "|" + "|".join(sorted(item["candidate_id"] for item in members))
        node_id = f"{PREFIXES[canonical['type']]}-{stable_hash(identity)}"
        aliases = set()
        properties = dict(canonical.get("properties", {}))
        all_evidence = []
        for member in members:
            if normalize_text(member["name"]) != normalize_text(canonical["name"]):
                aliases.add(member["name"])
            aliases.update(member.get("aliases", []))
            all_evidence.extend(member["_validated_evidence"])
            candidate_to_node_id[member["candidate_id"]] = node_id
        aliases = sorted(alias for alias in aliases if normalize_text(alias) != normalize_text(canonical["name"]))
        evidence_ids = evidence_registry.add("node", node_id, all_evidence)
        nodes.append({
            "node_id": node_id, "type": canonical["type"], "name": canonical["name"],
            "aliases": aliases, "properties": properties,
            "source_candidate_ids": [item["candidate_id"] for item in members],
            "evidence_ids": evidence_ids,
        })
    node_by_id = {node["node_id"]: node for node in nodes}
    alias_merges = []
    for position, link in enumerate(valid_alias_links):
        alias_id = f"alias-{position + 1:04d}"
        evidence_ids = evidence_registry.add("alias", alias_id, link["_validated_evidence"])
        alias_merges.append({
            "alias_id": alias_id,
            "source_node_id": candidate_to_node_id[link["source"]],
            "target_node_id": candidate_to_node_id[link["target"]],
            "reason": link["reason"],
            "evidence_ids": evidence_ids,
        })

    review = []
    researcher_groups = defaultdict(list)
    for node in nodes:
        if node["type"] == "Researcher":
            researcher_groups[normalize_name(node["name"])].append(node["node_id"])
    for name, node_ids in researcher_groups.items():
        if len(node_ids) > 1:
            review.append({
                "review_type": "possible_same_name_conflict", "normalized_name": name,
                "node_ids": sorted(node_ids),
                "reason": "Researchers with the same name were not merged without identity evidence",
            })

    edges = []
    edge_ids_seen = set()
    for position, edge in enumerate(candidates.get("edges", [])):
        candidate_id = edge.get("candidate_id", f"edge-{position}") if isinstance(edge, dict) else f"edge-{position}"
        if not isinstance(edge, dict):
            rejected.append(rejection("edge", candidate_id, ["edge must be an object"]))
            continue
        errors = []
        subject_candidate, object_candidate = edge.get("subject"), edge.get("object")
        if subject_candidate not in candidate_to_node_id or object_candidate not in candidate_to_node_id:
            errors.append("edge endpoints must reference valid nodes")
            subject_id = object_id = None
        else:
            subject_id, object_id = candidate_to_node_id[subject_candidate], candidate_to_node_id[object_candidate]
        predicate = edge.get("predicate")
        if predicate not in PREDICATES:
            errors.append(f"invalid predicate {predicate!r}")
        elif subject_id and not validate_relation_types(node_by_id[subject_id]["type"], predicate, node_by_id[object_id]["type"]):
            errors.append(f"invalid direction or entity types for {predicate}")
        assertion_type = edge.get("assertion_type")
        if assertion_type not in ASSERTION_TYPES:
            errors.append(f"invalid assertion_type {assertion_type!r}")
        elif assertion_type in NON_FACT_ASSERTIONS:
            errors.append(f"{assertion_type} cannot support a formal fact edge")
        evidence_strength = edge.get("evidence_strength")
        if evidence_strength not in EVIDENCE_STRENGTHS:
            errors.append(f"invalid evidence_strength {evidence_strength!r}")
        elif predicate in DIRECT_ONLY_PREDICATES and evidence_strength != "direct":
            errors.append(f"{predicate} requires direct evidence")
        if not isinstance(edge.get("conditions", {}), dict):
            errors.append("conditions must be an object")
        evidence_items, evidence_errors = index.validate(edge.get("evidence"), f"edge {candidate_id}")
        errors.extend(evidence_errors)
        if predicate == "OUTPERFORMS" and isinstance(edge.get("conditions", {}), dict):
            errors.extend(validate_outperformance(edge, evidence_items))
        if errors:
            rejected.append(rejection("edge", candidate_id, errors))
            continue
        identity = json.dumps({
            "subject": subject_id, "predicate": predicate, "object": object_id,
            "conditions": edge.get("conditions", {}), "assertion_type": assertion_type,
        }, ensure_ascii=False, sort_keys=True)
        edge_id = f"edge-{stable_hash(identity)}"
        if edge_id in edge_ids_seen:
            edge_id = f"{edge_id}-{stable_hash(candidate_id)}"
        edge_ids_seen.add(edge_id)
        evidence_ids = evidence_registry.add("edge", edge_id, evidence_items)
        edges.append({
            "edge_id": edge_id, "subject": subject_id, "predicate": predicate, "object": object_id,
            "conditions": edge.get("conditions", {}), "assertion_type": assertion_type,
            "evidence_strength": evidence_strength, "source_candidate_id": candidate_id,
            "evidence_ids": evidence_ids,
        })

    conflicts = []
    outperformance_edges = [edge for edge in edges if edge["predicate"] == "OUTPERFORMS"]
    for index_left, left in enumerate(outperformance_edges):
        for right in outperformance_edges[index_left + 1:]:
            left_conditions = left["conditions"]
            right_conditions = right["conditions"]
            same_scope = all(left_conditions.get(key) == right_conditions.get(key) for key in ("dataset", "metric", "setting"))
            if same_scope and left["subject"] == right["object"] and left["object"] == right["subject"]:
                conflicts.append({
                    "conflict_type": "opposite_outperformance", "edge_ids": [left["edge_id"], right["edge_id"]],
                    "reason": "Opposite OUTPERFORMS relations occur under the same dataset, metric, and setting",
                })

    graph = {
        "schema_version": "1.0", "theme": candidates.get("theme", ""),
        "is_synthetic_example": bool(candidates.get("is_synthetic_example", False)),
        "documents": [{
            "doc_id": doc_id, "title": source.get("title", ""), "source_sha256": source.get("source_sha256", "")
        } for doc_id, source in index.documents.items()],
        "nodes": nodes, "edges": edges, "evidence": evidence_registry.records,
        "alias_merges": alias_merges, "rejected": rejected, "review": review, "conflicts": conflicts,
        "summary": {
            "nodes": len(nodes), "edges": len(edges), "evidence": len(evidence_registry.records),
            "alias_merges": len(alias_merges), "rejected": len(rejected),
            "review": len(review), "conflicts": len(conflicts),
        },
    }
    write_jsonl(output / "nodes.jsonl", nodes)
    write_jsonl(output / "edges.jsonl", edges)
    write_jsonl(output / "evidence.jsonl", evidence_registry.records)
    write_jsonl(output / "alias_links.jsonl", alias_merges)
    write_jsonl(output / "rejected.jsonl", rejected)
    write_jsonl(output / "review.jsonl", review)
    write_jsonl(output / "conflicts.jsonl", conflicts)
    write_json(output / "graph.json", graph)
    (output / "graph.graphml").write_bytes(graph_to_graphml(graph))
    (output / "report.md").write_text(graph_to_markdown(graph), encoding="utf-8")
    return graph


def make_case_result(
    case_id, graph=None, queries=None, documents=None, task_result=None, extra_evidence=None,
    status=None, status_reason="", issue_type="none", missing=None, undetermined=None,
    handoff=None, synthetic=False,
):
    """Create the uniform per-case result required for independent review."""
    graph = graph or {}
    queries = queries or []
    missing = missing or []
    undetermined = undetermined or []
    handoff = list(handoff or [])
    rejected = graph.get("rejected", [])
    review = graph.get("review", [])
    conflicts = graph.get("conflicts", [])
    for item in rejected:
        handoff.append({"location": item["candidate_id"], "reason": "; ".join(item["reasons"])})
    for item in review:
        handoff.append({"location": ", ".join(item["node_ids"]), "reason": item["reason"]})
    for item in conflicts:
        handoff.append({"location": ", ".join(item["edge_ids"]), "reason": item["reason"]})
    if status is None:
        if issue_type in {"parse_failure", "validation_failure", "runtime_failure"}:
            status = "failed"
        elif issue_type == "insufficient_evidence":
            status = "unresolved"
        elif missing or rejected or review or conflicts:
            status = "partial"
        else:
            status = "success"
    if not status_reason:
        if status == "success":
            status_reason = "任务完成，关键结果均已绑定可回查证据。"
        elif status == "partial":
            status_reason = "已输出可核验部分，仍有缺失、拒绝候选或待复核项需要人工处理。"
        elif status == "unresolved":
            status_reason = "材料证据不足，无法形成确定结论。"
        elif status == "failed":
            status_reason = "运行未完成，请根据 issue_type 和 handoff 定位失败环节。"
        else:
            status_reason = "未执行该任务，请查看原因。"
    graph_documents = graph.get("documents", [])
    evidence = list(graph.get("evidence", []))
    evidence.extend(extra_evidence or [])
    main_result = {
        "theme": graph.get("theme", ""),
        "graph_summary": graph.get("summary"),
        "task_result": task_result,
        "queries": queries,
    }
    return {
        "schema_version": "1.0",
        "case_id": case_id,
        "is_synthetic_example": bool(synthetic),
        "input": {"case_id": case_id, "documents": documents if documents is not None else graph_documents},
        "run_status": {"status": status, "issue_type": issue_type, "reason": status_reason},
        "main_result": main_result,
        "evidence": evidence,
        "uncertainties": {
            "missing_material": missing,
            "undetermined": undetermined,
            "rejected": rejected,
            "review": review,
            "conflicts": conflicts,
        },
        "handoff": handoff,
        "outputs": {
            "graph_json": "graph.json" if graph else None,
            "graphml": "graph.graphml" if graph else None,
            "report": "report.md" if graph else None,
        },
    }


def load_graph(path):
    graph = read_json(path)
    for key in ("nodes", "edges", "evidence"):
        if key not in graph:
            raise ValueError(f"Invalid graph.json: missing {key}")
    return graph


def find_nodes(graph, query, entity_type=None):
    normalized = normalize_name(query)
    return [node for node in graph["nodes"] if (
        (entity_type is None or node["type"] == entity_type) and
        (normalize_name(node["name"]) == normalized or any(normalize_name(alias) == normalized for alias in node["aliases"]))
    )]


def evidence_for_edge(graph, edge):
    by_id = {item["evidence_id"]: item for item in graph["evidence"]}
    return [by_id[item] for item in edge["evidence_ids"]]


def query_result(graph, query, answer, selected_edges, extra=None):
    node_ids = sorted({item for edge in selected_edges for item in (edge["subject"], edge["object"])})
    nodes = [node for node in graph["nodes"] if node["node_id"] in node_ids]
    evidence = []
    seen = set()
    detailed_edges = []
    for edge in selected_edges:
        items = evidence_for_edge(graph, edge)
        detailed_edges.append({**edge, "evidence": items})
        for item in items:
            if item["evidence_id"] not in seen:
                evidence.append(item)
                seen.add(item["evidence_id"])
    uncertainties = [
        *({"review_type": item["review_type"], "reason": item["reason"]} for item in graph.get("review", [])),
        *({"conflict_type": item["conflict_type"], "reason": item["reason"], "edge_ids": item["edge_ids"]} for item in graph.get("conflicts", [])),
        *({"candidate_id": item["candidate_id"], "reasons": item["reasons"]} for item in graph.get("rejected", [])),
    ]
    result = {
        "query": query, "answer": answer, "edges": detailed_edges,
        "subgraph": {"nodes": nodes, "edges": selected_edges}, "evidence": evidence,
        "uncertainties": uncertainties,
    }
    if extra:
        result.update(extra)
    return result


def query_compare(graph, method, dataset=None, metric=None, direction="outperforms"):
    matches = find_nodes(graph, method, "Method")
    query = {"type": "compare", "method": method, "dataset": dataset, "metric": metric, "direction": direction}
    if len(matches) != 1:
        answer = "未找到唯一方法节点；无法确定。" if matches else "材料中未报告该方法；无法确定。"
        return query_result(graph, query, answer, [], {"candidate_nodes": matches})
    method_id = matches[0]["node_id"]
    selected = []
    for edge in graph["edges"]:
        if edge["predicate"] != "OUTPERFORMS":
            continue
        if direction == "outperforms" and edge["subject"] != method_id:
            continue
        if direction == "outperformed_by" and edge["object"] != method_id:
            continue
        conditions = edge["conditions"]
        if dataset and normalize_name(conditions.get("dataset", "")) != normalize_name(dataset):
            continue
        if metric and normalize_name(conditions.get("metric", "")) != normalize_name(metric):
            continue
        selected.append(edge)
    answer = f"找到 {len(selected)} 条有直接证据的比较关系。" if selected else "未报告满足条件的比较关系。"
    return query_result(graph, query, answer, selected)


def query_conclusion(graph, conclusion):
    matches = find_nodes(graph, conclusion, "Conclusion")
    query = {"type": "conclusion", "conclusion": conclusion}
    if len(matches) != 1:
        answer = "未找到唯一结论节点；无法确定。" if matches else "材料中未报告该结论；无法确定。"
        return query_result(graph, query, answer, [], {"candidate_nodes": matches})
    conclusion_id = matches[0]["node_id"]
    selected = [edge for edge in graph["edges"] if (
        edge["object"] == conclusion_id and edge["predicate"] in {"SUPPORTS", "CONTRADICTS"}
    )]
    support_count = sum(edge["predicate"] == "SUPPORTS" for edge in selected)
    contradiction_count = sum(edge["predicate"] == "CONTRADICTS" for edge in selected)
    answer = f"找到 {support_count} 条支持关系和 {contradiction_count} 条冲突关系。"
    return query_result(graph, query, answer, selected)


def query_usage(graph, method, task=None):
    matches = find_nodes(graph, method, "Method")
    query = {"type": "usage", "method": method, "task": task}
    if len(matches) != 1:
        answer = "未找到唯一方法节点；无法确定。" if matches else "材料中未报告该方法；无法确定。"
        return query_result(graph, query, answer, [], {"candidate_nodes": matches})
    method_id = matches[0]["node_id"]
    uses = [edge for edge in graph["edges"] if edge["predicate"] == "USES" and edge["object"] == method_id]
    evaluations = [edge for edge in graph["edges"] if edge["predicate"] == "EVALUATES_ON" and edge["subject"] == method_id]
    if task:
        node_by_id = {node["node_id"]: node for node in graph["nodes"]}
        evaluations = [edge for edge in evaluations if (
            normalize_name(edge["conditions"].get("task", "")) == normalize_name(task) or
            normalize_name(node_by_id[edge["object"]]["name"]) == normalize_name(task)
        )]
    metrics = [edge for edge in graph["edges"] if edge["predicate"] == "MEASURED_BY" and edge["subject"] == method_id]
    selected = uses + evaluations + metrics
    answer = f"找到 {len(uses)} 条使用关系、{len(evaluations)} 条评估关系和 {len(metrics)} 条指标关系。"
    return query_result(graph, query, answer, selected)
