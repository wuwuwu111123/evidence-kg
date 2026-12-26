# 命令与 Figure Spec 参考

以下命令默认在 Skill 根目录执行，正式运行时把 `scripts/` 替换为 `/skills/weekly-skill/scripts/`。

## 1. 数据检查

```bash
python scripts/inspect_data.py --input DATA.csv --output-dir work/profile
python scripts/inspect_data.py --input DATA.sqlite --output-dir work/db_schema
python scripts/inspect_data.py --input DATA.sqlite --table measurements --output-dir work/table
python scripts/inspect_data.py --input DATA.sqlite --query "SELECT * FROM measurements WHERE value IS NOT NULL" --output-dir work/query
```

输出 `profile.json`；选择具体表/查询时另输出 `source_snapshot.csv` 和 `source_query.txt`。SQLite 无表名/查询时只返回所有表、字段和行数。

## 2. 绘图

```bash
python scripts/plot_figure.py --spec examples/figure_spec.json --output-dir work/figure
```

通用字段：

| 字段 | 含义 |
|---|---|
| `name` | 输出文件前缀，仅字母数字、下划线、连字符 |
| `source.path` | 输入路径；支持 CSV/TSV/JSON/Excel/SQLite |
| `source.table/query` | SQLite 表或只读 SELECT/WITH，二选一 |
| `chart` | scatter/line/bar/hist/box/correlation |
| `x`, `y`, `hue` | 位置与分组映射；必须为真实列名 |
| `columns` | correlation 的数值列清单 |
| `units` | 列名到单位的映射，自动进入轴标目 |
| `x_label/y_label/title` | 显式标注，优先于自动标目 |
| `cleaning.drop_duplicates` | 是否按声明规则去重 |
| `cleaning.duplicate_subset` | 去重列子集 |
| `cleaning.dropna` | 必须完整的字段清单 |
| `cleaning.filters` | `{column, operator, value}`；支持 ==、!=、>、>=、<、<=、in、not_in、contains |
| `agg` | 柱/折线聚合：mean/median/min/max/sum/count |
| `error` | 柱图误差：sd/se/ci95；必须同时提供 `error_definition` |
| `identity_line` | 散点添加 y=x，并将 y 视为预测、x 视为观测计算误差 |
| `trendline` | 散点添加最小二乘直线并记录斜率/截距 |
| `method` | 相关方法：pearson/spearman/kendall |
| `log_x/log_y/log_note` | 对数轴与必需说明；零/负值会拒绝 |
| `width_mm/height_mm/dpi` | 物理尺寸与位图分辨率，DPI 最低 300 |
| `caption/statistical_note` | 图注补充与统计说明 |

示例：分组均值与标准误：

```json
{
  "name": "group_mean",
  "source": {"path": "/input/data.csv"},
  "chart": "bar",
  "x": "group",
  "y": "response",
  "agg": "mean",
  "error": "se",
  "error_definition": "Sample standard error of the mean, SD/sqrt(n)",
  "units": {"response": "mV"},
  "width_mm": 85,
  "height_mm": 65,
  "dpi": 600
}
```

预测值与观测值：

```json
{
  "name": "predicted_vs_observed",
  "source": {"path": "/app/work/predictions.csv"},
  "chart": "scatter",
  "x": "observed_strength_MPa",
  "y": "predicted_strength_MPa",
  "identity_line": true,
  "units": {"observed_strength_MPa": "MPa", "predicted_strength_MPa": "MPa"},
  "statistical_note": "Dashed line is y=x. MAE, RMSE, R squared and bias use prediction minus observation."
}
```

## 3. 绘图输出

以 `name=figure01` 为例：

- `figure01.png/svg/pdf`：600 dpi 位图与两种矢量图；
- `figure01_plot_data.csv`：实际绘图源行或聚合统计；
- `figure01_stats.json`：相关、拟合、预测误差或组统计；
- `figure01_spec.json`：实际运行的完整绘图规格；
- `figure01_caption.md`：独立图注；
- `figure01_figure_manifest.json`：原始哈希、profile、清洗、编码、环境、DPI、文件哈希与警告。

警告不会自动变成失败，但必须由 Agent 审查。缺列、非数值、无剩余行、类别过多、对数轴非正值、误差线无定义和 CJK 字体缺失会明确失败，并生成 `figure_failure.json`。

## 4. 结构化结果校验

```bash
python scripts/validate_result.py --output-dir /app/output --case /input/case.json --require-figure
```

检查 `case_id/status/sources/uncertainty/change_records`、原始契约 required/fields、图件存在与哈希、PNG DPI。输出 `validation.json`，失败退出码为 2。校验不能替代图中数值与科学语义复核。

## 5. 合成演示与测试

```bash
python scripts/run_demo.py --output-dir work/demo
python -m unittest discover -s tests -p "test_*.py" -v
```

演示数据完全为合成接口样例，不是组织方正式案例、白板或测评结果。
