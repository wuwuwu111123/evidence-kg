# EvidenceKG 证据图谱报告

> 合成最小调用示例，仅用于说明接口与自查，不是正式测试案例结果。

主题：Evidence-bound comparison of citation classification methods

节点 9 个；关系 7 条；证据 18 条；拒绝候选 0 条；待复核 1 条；冲突 0 条。

## 节点

| ID | 类型 | 名称 | 别名 | 证据 |
|---|---|---|---|---|
| paper-e093065b9461 | Paper | Evidence Graphs for Scientific Comparison |  | 1 条 |
| paper-9a1033c3f5bf | Paper | Replication of Method B |  | 1 条 |
| method-a8fd06deb12a | Method | Method A | MA | 1 条 |
| method-6fdb3ac414c2 | Method | Method B | MB | 2 条 |
| dataset-3345c476285b | Dataset | Dataset D |  | 1 条 |
| metric-2c441f3dc6ac | Metric | F1 |  | 1 条 |
| conclusion-50f279d39ea0 | Conclusion | Conclusion C: attention improves citation classification |  | 1 条 |
| researcher-77ec21919064 | Researcher | Alex Doe |  | 1 条 |
| researcher-d97661b11d12 | Researcher | Alex Doe |  | 1 条 |

## 别名合并依据

- method-6fdb3ac414c2：The paper explicitly defines MB as the abbreviation of Method B
  - paper-02 第 1 页：Method B (MB)

## 关系与证据

### paper-e093065b9461 —USES→ method-a8fd06deb12a

- 条件：`{}`
- 陈述类型：author_result；证据强度：direct
- 证据：paper-01，第 1 页，1 Introduction，paper-01:p0001:para003
  > We propose Method A (MA) for citation classification.

### paper-e093065b9461 —USES→ method-6fdb3ac414c2

- 条件：`{}`
- 陈述类型：author_result；证据强度：direct
- 证据：paper-01，第 2 页，2 Experiments，paper-01:p0002:para002
  > We used Method B on Dataset D.

### paper-9a1033c3f5bf —USES→ method-6fdb3ac414c2

- 条件：`{}`
- 陈述类型：author_result；证据强度：direct
- 证据：paper-02，第 1 页，1 Methods，paper-02:p0001:para003
  > We used Method B (MB) for the replication experiment.

### method-6fdb3ac414c2 —EVALUATES_ON→ dataset-3345c476285b

- 条件：`{"doc_id": "paper-02"}`
- 陈述类型：author_result；证据强度：direct
- 证据：paper-02，第 1 页，1 Methods，paper-02:p0001:para003
  > We evaluated Method B (MB) on Dataset D using F1.

### method-6fdb3ac414c2 —MEASURED_BY→ metric-2c441f3dc6ac

- 条件：`{"doc_id": "paper-02", "dataset": "Dataset D"}`
- 陈述类型：author_result；证据强度：direct
- 证据：paper-02，第 1 页，1 Methods，paper-02:p0001:para003
  > We evaluated Method B (MB) on Dataset D using F1.

### method-6fdb3ac414c2 —OUTPERFORMS→ method-a8fd06deb12a

- 条件：`{"dataset": "Dataset D", "metric": "F1", "setting": "identical fine-tuning conditions", "basis": "numeric_values", "subject_value": 0.88, "object_value": 0.85, "higher_is_better": true}`
- 陈述类型：author_result；证据强度：direct
- 证据：paper-01，第 2 页，2 Experiments，paper-01:p0002:para002
  > On Dataset D, Method B achieved F1 0.88 compared with Method A 0.85 under identical fine-tuning conditions.

### paper-e093065b9461 —SUPPORTS→ conclusion-50f279d39ea0

- 条件：`{}`
- 陈述类型：author_result；证据强度：direct
- 证据：paper-01，第 2 页，2 Experiments，paper-01:p0002:para003
  > This experiment supports Conclusion C: attention improves citation classification.

## 被拒绝候选

无。

## 待复核同名对象

- Researchers with the same name were not merged without identity evidence：researcher-77ec21919064, researcher-d97661b11d12

## 冲突

无。

## 未确定项处理

被拒绝候选、待复核对象和冲突均不得作为确定事实回答。材料未报告的信息应标记为“未报告”。
