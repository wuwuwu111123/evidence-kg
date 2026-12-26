# EvidenceKG 数据与抽取规范

## 1. 实体类型

仅使用 `Paper`、`Researcher`、`Method`、`Task`、`Dataset`、`Metric`、`Conclusion`。实体名称必须来自原文，不得用常识补充论文未出现的对象。

## 2. 关系类型与方向

| 关系 | 推荐方向 | 必要条件 |
|---|---|---|
| `USES` | Paper → Method | 原文明确说明使用、采用或提出并实验 |
| `EVALUATES_ON` | Method → Dataset | 原文明确说明评估对象；多篇论文时在 conditions 写入 doc_id |
| `MEASURED_BY` | Method → Metric | 原文明确说明指标；多篇论文时写入 doc_id 和 dataset |
| `OUTPERFORMS` | 优势 Method → 劣势 Method | conditions 必须含 dataset、metric、basis |
| `SUPPORTS` | Paper → Conclusion | 原文明确说明结果支持结论 |
| `CONTRADICTS` | Paper/Conclusion → Conclusion | 必须有直接冲突证据，不得因数值不同自动推断 |

`OUTPERFORMS` 的 `basis` 只能为：

- `explicit_text`：原文明确写出优劣关系；
- `numeric_values`：同时提供 subject_value、object_value、higher_is_better，并由校验程序检查方向。

实验设置不同时，在 `setting` 中如实记录。条件不一致时不得生成无条件“优于”结论。

## 3. 证据对象

每个节点、关系和别名链接至少绑定一条证据：

```json
{
  "doc_id": "paper-01",
  "paragraph_id": "paper-01:p0002:para003",
  "quote": "从该段落逐字复制的连续原文片段"
}
```

页码和章节由源文档自动补全。若额外提供 page，必须与源段落一致。引文经 Unicode NFKC 和空白归一后，必须仍是对应段落的连续子串。

## 4. 陈述类型与证据强度

`assertion_type`：

- `author_result`：作者自己的实验或分析结果；
- `cited_result`：对他人结果的转述；
- `background_mention`：背景提及；
- `hypothesis`：假设或推测；
- `uncertain`：无法确定。

`evidence_strength`：`direct`、`indirect`、`uncertain`。

背景提及、假设和不确定陈述不得写入正式事实边。`OUTPERFORMS`、`SUPPORTS`、`CONTRADICTS` 只接受 direct 证据。引用转述可保留为 cited_result，但查询和报告必须明确它不是作者复现结果。

## 5. 别名与同名冲突

- 同类型的非 Researcher 节点仅在大小写、空白、连字符等安全归一后相同才自动合并。
- 缩写、全称和其他别名必须通过顶层 `alias_links` 显式连接，并附合并理由和原文证据。
- Researcher 不因同名自动合并；同名不同人保留不同节点，并进入 review.jsonl。
- 不确定合并时保留两个节点，不强行对齐。

别名链接示例：

```json
{
  "source": "n-mb",
  "target": "n-method-b",
  "reason": "原文定义 Method B 的缩写为 MB",
  "evidence": [{"doc_id": "paper-02", "paragraph_id": "paper-02:p0001:para003", "quote": "Method B (MB)"}]
}
```

## 6. 拒绝与复核

以下候选进入 rejected.jsonl，不进入正式图谱：证据为空、引文不匹配、页码冲突、端点缺失、关系条件不全、数值方向不一致、非直接证据支撑强结论。

疑似同名、相反比较关系和其他冲突进入 review.jsonl 或 conflicts.jsonl。未报告和无法判断应保留在最终答复中，不得自动补全。
