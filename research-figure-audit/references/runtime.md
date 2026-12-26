# 运行环境与维护

## 版本与来源

- Skill：research-figure-audit 1.0.0，源码为本作品随附文本资源。
- Python：建议 3.10 或更高版本。
- 核心依赖：`requirements.txt` 中的 pandas、NumPy、Matplotlib、Pillow，均来自 PyPI 官方项目包。
- Excel 读取另需与 pandas 兼容的 `openpyxl`（xlsx）或 `xlrd`（旧 xls）；仅在读取相应格式时安装。
- SQLite 使用 Python 标准库 `sqlite3`，以只读 URI 打开数据库。

安装：

```bash
python -m venv .venv
# Linux/macOS: .venv/bin/python -m pip install -r requirements.txt
# Windows: .venv\Scripts\python -m pip install -r requirements.txt
```

平台已提供 Scientific Python 时直接使用平台环境，不重复安装。所有脚本使用相对导入，无个人绝对路径、网络服务或 API Key。

## 字体

默认 DejaVu Sans。中文标签需要 Noto Sans CJK SC、Source Han Sans SC、Microsoft YaHei、SimHei 或 WenQuanYi Zen Hei 之一；检测不到时脚本会明确失败，避免中文方框。PDF 设置 TrueType 字体类型，SVG 默认文字转路径。

## 输出规格

默认 85×65 mm、600 dpi PNG，同时输出 SVG/PDF。导出采用紧边界，最终像素尺寸可在清单中查看。分辨率、物理尺寸和最小字号须按案例期刊要求调整。

## 适用边界

通用脚本支持 CSV、TSV、JSON、Excel、SQLite，以及散点、折线、柱、直方、箱线、相关热图。复杂多面板、专业统计模型、领域专用图型、超大表和复杂连接查询应由 Agent 编写案例脚本，并沿用同样的证据与导出标准。

脚本不会自动判断实验设计、异常是否真实、统计检验是否适用或图是否美观。自动验证只检查契约字段、文件存在、哈希和 PNG DPI；不能替代科学语义审查。

## 自查与维护

```bash
python -m unittest discover -s tests -p "test_*.py" -v
python scripts/run_demo.py --output-dir ../work/demo
```

新增图型或清洗规则时，先增加合成测试，覆盖正常输入、缺失、重复、非数值、类别过多、导出失败和哈希篡改。不得使用正式隐藏案例作为随包示例。
