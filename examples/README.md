# 最小调用示例（合成数据）

本目录全部内容均为**合成示例**，只用于说明接口、完整流程和自查方法，不是组织方正式测试案例、白板或正式答案。

## 输入

- `paper-01.txt`、`paper-02.txt`：两篇虚构的短论文，含页标记、方法、数据集、指标、结论和同名研究者。
- `candidates.json`：按 Schema 编写的候选实体、关系与别名链接，包含 `is_synthetic_example: true`。

## 一键调用

从 Skill 根目录执行：

```bash
python scripts/run_demo.py --output-dir work/demo
```

脚本实际执行原文解析、证据校验、别名合并、图谱构建、导出和三类查询，不读取预制图谱作为运行结果。

## 分步调用

```bash
python scripts/parse_document.py examples/paper-01.txt --doc-id paper-01 --title "Evidence Graphs for Scientific Comparison" --output work/sources/paper-01.json
python scripts/parse_document.py examples/paper-02.txt --doc-id paper-02 --title "Replication of Method B" --output work/sources/paper-02.json
python scripts/validate_graph.py --candidates examples/candidates.json --sources work/sources/paper-01.json work/sources/paper-02.json --output-dir work/graph
python scripts/query_graph.py --graph work/graph/graph.json compare --method "Method B" --dataset "Dataset D" --metric "F1" --output work/query-compare.json
python scripts/finalize_case.py --case-id "synthetic-demo-01" --graph work/graph/graph.json --queries work/query-compare.json --undetermined "Whether the two Alex Doe records represent the same person" --synthetic --output work/case_result.json
```

## 示意输出

`examples/output/` 保存一次实际运行产生的合成示例输出：

- `case_result.json`：统一的单案例结构化结果，`is_synthetic_example` 为 true；
- `graph.json`、`nodes.jsonl`、`edges.jsonl`、`evidence.jsonl`：图谱及证据；
- `alias_links.jsonl`：别名合并理由与证据；
- `rejected.jsonl`、`review.jsonl`、`conflicts.jsonl`：边界与人工复核项；
- `query-compare.json`、`query-conclusion.json`、`query-usage.json`：三类查询的子图和证据；
- `graph.graphml`：可导入图谱软件的文本 XML；
- `report.md`：人工可读证据报告，顶部标明合成示例。

本次自查输出为 9 个节点、7 条关系、18 条证据、1 次别名合并和 1 个同名待复核项。由于存在同名研究者待复核项，示例 `case_result.json` 的运行状态为 `partial`，用于演示不将不确定身份写成事实。
