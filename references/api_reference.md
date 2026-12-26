# EvidenceKG 命令行与文件参考

## 环境

需要 Python 3.9 或更高版本。TXT、Markdown、图谱校验、查询、导出和测试仅使用 Python 标准库。PDF 解析需要环境中已有 PyMuPDF（导入名 `fitz`）或 `pypdf`。版本、安装方式、依赖来源和路径条件见 `references/runtime.md`。

以下命令默认在 Skill 根目录执行，输出应放在独立工作目录。

## 1. 原文解析

```bash
python scripts/parse_document.py INPUT --doc-id DOC_ID --title "TITLE" --output SOURCE_JSON
```

支持 `.txt`、`.md`、`.markdown`、`.pdf`。文本页标记为单独一行 `[PAGE 2]` 或 `--- PAGE 2 ---`，也支持换页符。没有页标记时全部位于第 1 页。

源 JSON 包含文档 SHA-256 和段落数组。每个段落包含：

- `paragraph_id`：如 `paper-01:p0002:para003`；
- `page`、`section`、`kind`；
- `text`：用于连续子串校验的原文。

## 2. 图谱校验与导出

```bash
python scripts/validate_graph.py --candidates CANDIDATES --sources SOURCE_1 SOURCE_2 --output-dir OUTPUT_DIR
```

可选 `--fail-on-rejected`：存在拒绝候选时返回退出码 2，适用于自动检查。正常构建即使存在拒绝候选也会输出有效子图和审查文件。

候选顶层字段：

- `schema_version`：固定为 `1.0`；
- `theme`：可选科研主题；
- `nodes`：实体候选数组；
- `alias_links`：可选别名合并数组；
- `edges`：关系候选数组。

最小节点：

```json
{
  "candidate_id": "n-method-a",
  "type": "Method",
  "name": "Method A",
  "aliases": ["MA"],
  "evidence": [{"doc_id": "paper-01", "paragraph_id": "paper-01:p0001:para003", "quote": "Method A (MA)"}]
}
```

最小关系：

```json
{
  "candidate_id": "e-use-a",
  "subject": "n-paper-01",
  "predicate": "USES",
  "object": "n-method-a",
  "conditions": {},
  "assertion_type": "author_result",
  "evidence_strength": "direct",
  "evidence": [{"doc_id": "paper-01", "paragraph_id": "paper-01:p0001:para003", "quote": "We propose Method A (MA)."}]
}
```

完整字段约束见 `schemas/candidates.schema.json`，科研约束见 `references/schema.md`。

## 3. 查询

### 方法比较

```bash
python scripts/query_graph.py --graph GRAPH_JSON compare --method "METHOD" [--dataset "DATASET"] [--metric "METRIC"] [--direction outperforms|outperformed_by] [--output RESULT_JSON]
```

默认查找该方法优于其他方法的直接证据。`outperformed_by` 查找其他方法优于该方法的证据。

### 结论溯源

```bash
python scripts/query_graph.py --graph GRAPH_JSON conclusion --conclusion "CONCLUSION" [--output RESULT_JSON]
```

返回 SUPPORTS 和 CONTRADICTS 关系，并保留 author_result 或 cited_result 等陈述类型。

### 方法使用

```bash
python scripts/query_graph.py --graph GRAPH_JSON usage --method "METHOD_OR_ALIAS" [--task "TASK"] [--output RESULT_JSON]
```

返回 USES、EVALUATES_ON、MEASURED_BY 三类关系。方法名和已验证别名使用相同的安全归一匹配。

所有查询输出：`answer`、`edges`、`subgraph`、`evidence`、`uncertainties`。找不到唯一节点时返回无法确定和候选节点，不模糊猜测。

## 4. 单案例结构化结果

图谱案例：

```bash
python scripts/finalize_case.py --case-id "case-01" --graph work/graph/graph.json --queries work/query-compare.json work/query-conclusion.json work/query-usage.json --output work/case_result.json
```

非图谱科研阅读案例：

```bash
python scripts/finalize_case.py --case-id "case-02" --result work/answer.json --sources work/sources/paper-01.json --evidence work/answer_evidence.json --output work/case_result.json
```

异常示例：

```bash
python scripts/finalize_case.py --case-id "case-03" --result work/partial_answer.json --status partial --issue-type missing_material --missing "第 6 页表格图像无法读取" --handoff "人工核对输入文件第 6 页表 2" --output work/case_result.json
```

状态为 `success`、`partial`、`unresolved`、`refused`、`failed`。材料缺失使用 `missing_material`，证据不足使用 `insufficient_evidence`，解析失败、校验失败和运行异常分别使用 `parse_failure`、`validation_failure`、`runtime_failure`。结果结构见 `schemas/case_result.schema.json`。

## 5. 测试与演示

```bash
python -m unittest discover -s tests -p "test_*.py" -v
python scripts/run_demo.py --output-dir work/demo
```

演示生成两个源 JSON、完整图谱、GraphML、Markdown 报告、三个查询 JSON 和一份 `case_result.json`。示例论文与候选均为合成数据，只用于验证程序；输出中 `is_synthetic_example` 固定为 true。

## 6. 输出文件语义

- 正式事实仅位于 `nodes.jsonl` 和 `edges.jsonl`。
- `evidence.jsonl` 通过 `owner_type + owner_id` 绑定节点、边或别名合并。
- `rejected.jsonl` 中内容不得作为事实使用。
- `review.jsonl` 中同名对象不得自动合并。
- `conflicts.jsonl` 中关系必须连同冲突状态一起报告。
- `graph.json` 汇总所有内容，适合查询和复核。
- `graph.graphml` 可导入 Gephi、yEd 等工具；边数据包含条件、陈述类型和证据定位。
- `report.md` 是可人工阅读的证据报告。
- `case_result.json` 是每案一份的正式结构化结果，包含输入标识、主结果、证据、运行状态、不确定性和人工接管位置。
