# 最小合成调用示例

> 本目录全部输入和示意输出均为人工合成，仅说明接口；不是组织方正式测试案例、白板、科学结论或测评结果。

## 输入

- `synthetic_measurements.csv`：12 个合成样本，两组浓度—响应测量。
- `figure_spec.json`：散点图、颜色/形状分组、线性拟合、单位、清洗和导出设置。

## 调用

在 Skill 根目录运行：

```bash
python scripts/inspect_data.py --input examples/synthetic_measurements.csv --output-dir work/demo_profile
python scripts/plot_figure.py --spec examples/figure_spec.json --output-dir work/demo_figure
python scripts/run_demo.py --output-dir work/demo
```

最后一条命令完成端到端演示并生成 `result.json` 和 `validation.json`。正式案例中应把输入路径和契约替换为 `/input` 的实际内容，输出写入 `/app/output`。

## 示意输出

`expected_result.json` 是标有 `is_synthetic_example: true` 的结构示意。实际运行还会生成 PNG、SVG、PDF、绘图数据、统计、图注和清单；这些运行时二进制图件不放入 Skill 提交包。

成功标准：返回 `validation.status=pass`，绘图源行可回溯到 12 条合成记录，PNG 具有至少 300 dpi 元数据，图注明确合成性质、样本量、拟合和清洗规则。
