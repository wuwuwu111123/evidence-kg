# EvidenceKG 提交说明

## 作品概述

EvidenceKG 是一个面向科研阅读和文献知识图谱构建的最小可运行 Skill。作品聚焦“论文方法—数据集/任务—指标—结论”的证据可回查图谱，不以预制答案代替实际运行。

提交版本：1.0.0。运行要求、可选依赖版本、安装方式、来源和路径条件见 `references/runtime.md`。完整调用说明见 `SKILL.md` 与 `references/api_reference.md`。

## 好任务

科研 Agent 能从论文中生成看似合理的答案，但常见风险包括：实体并非原文真实对象、共现被误当成关系、综述转述被误当成本文实验、比较缺少数据集和指标条件、别名被重复建点或同名对象被错误合并，以及结论无法回到原文复核。

本题解决的真实问题是：让科研阅读和图谱构建结果不仅“可用”，而且“可审计”。每个关键节点和关系都保留论文标识、页码、章节、段落和连续原文片段；无法判断、材料缺失、同名冲突和运行失败分别说明。该能力适用于文献综述、实验比较、研究结论溯源、论文问答和可复核知识结构化，值得作为科研 Agent 的基础能力。

## 好作品

### 适用条件与输入

- Python 3.9 或更高版本；核心功能仅使用标准库，无账号、API Key、网络服务或图数据库依赖。
- 支持 TXT、Markdown；PDF 需要环境中已有 PyMuPDF 或 pypdf，扫描件 OCR 不在最小版本范围内。
- 输入为科研材料、明确的任务要求，以及按 Schema 生成的候选 JSON。平台案例由 Agent 按 `SKILL.md` 流程现场解析和抽取，不使用本包合成数据替代。
- 所有真实输出写入独立工作目录，不依赖作者个人文件或手工复制隐藏资源。

### 关键流程

1. 识别翻译、问答、提取、核验或图谱构建任务边界。
2. 使用 `scripts/parse_document.py` 解析材料，保留页码、章节和段落定位。
3. 按 `schemas/candidates.schema.json` 和 `references/schema.md` 抽取候选实体、关系与别名链接。
4. 使用 `scripts/validate_graph.py` 校验连续原文引文、关系方向、证据强度、比较条件和数值方向，拒绝无证据或证据不匹配的候选。
5. 保守合并别名，保留合并理由；同名研究者不因姓名相同而自动合并。
6. 使用 `scripts/query_graph.py` 执行方法比较、结论溯源和方法使用查询，返回子图、证据和未确定项。
7. 使用 `scripts/finalize_case.py` 为每个案例生成 `case_result.json`，记录输入标识、主结果、证据、运行状态、不确定性、输出路径和人工接管位置。

### 输出

- 每案一份 `case_result.json`，结构由 `schemas/case_result.schema.json` 约束。
- 图谱案例输出 `nodes.jsonl`、`edges.jsonl`、`evidence.jsonl`、`alias_links.jsonl`、`graph.json`、`graph.graphml` 和 `report.md`。
- 边界信息输出 `rejected.jsonl`、`review.jsonl`、`conflicts.jsonl`，不得作为确定事实使用。
- 非图谱阅读任务通过 `finalize_case.py --result` 汇总答案、结构化字段或翻译，并保留证据和状态。

### 异常处理与自查

`success`、`partial`、`unresolved`、`refused`、`failed` 分别表示成功、部分完成、无法判断、拒答和运行失败。材料缺失、证据不足、解析失败、校验失败和运行异常通过 `issue_type` 分开记录；`handoff` 指出可人工接管的位置。

从提交目录根路径运行：

```bash
python -m unittest discover -s tests -p "test_*.py" -v
python scripts/run_demo.py --output-dir work/demo
```

最小输入、分步调用和示意输出见 `examples/README.md`。`examples/` 全部为合成示例，输出带有 `is_synthetic_example: true`，不冒充正式案例结果。

## 好效果

### 可复核自查结果

本提交版本在 Python 3.13.14 下完成 11 项自动化测试，全部通过。测试覆盖正常端到端构建、三类证据查询、结构化案例结果、错误引文拒绝、无证据关系拒绝、比较指标缺失拒绝、数值方向错误拒绝、背景提及不能生成事实边、同名研究者隔离，以及运行失败与证据不足的状态区分。

合成双论文演示实际生成 9 个节点、7 条关系、18 条证据、1 次有依据的别名合并和 1 个同名待复核项。方法比较、结论溯源和方法使用查询均返回结果子图与原文证据。示例因同名研究者身份未确定而标记为 `partial`，体现对不确定性的保守处理。

### 对比情况与边界

尚未使用组织方正式案例开展“基础 Agent 与加载 Skill Agent”的对照，也未获得平台白板或正式测评结果，因此不声称相对基础 Agent 提升了具体比例。上述结果仅为可独立重复的功能自查，不代表正式比赛成绩。

本版本优先保证证据准确、关系方向正确和结果可回查，不追求大规模实体数量。复杂 PDF 表格、扫描件 OCR、跨文档高级实体消歧和增量图数据库更新仍需后续扩展；遇到这些情况时应输出部分完成或失败状态，并明确人工接管位置。
