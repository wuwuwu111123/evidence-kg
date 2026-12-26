# 运行环境、安装与资源来源

## 必需环境

- Python 3.9 或更高版本；本提交版本使用 Python 3.13.14 完成自查。
- 仅使用 Python 标准库：`argparse`、`json`、`re`、`unicodedata`、`hashlib`、`collections`、`pathlib`、`xml.etree.ElementTree`、`unittest`。
- 无 API Key、账号凭证、网络服务、图数据库或外部模型服务依赖。
- `requirements.txt` 不含必需第三方包，无需执行 pip 安装即可处理 TXT/Markdown 和运行图谱功能。

## 可选 PDF 依赖

仅在输入为 PDF 时需要以下任一解析库，来源均为 PyPI：

- PyMuPDF，导入名 `fitz`，项目来源：https://pypi.org/project/PyMuPDF/
- pypdf，导入名 `pypdf`，项目来源：https://pypi.org/project/pypdf/

在获得环境安装许可后，可执行：

```bash
python -m pip install -r requirements-pdf.txt
```

两个库都已列入可选依赖文件，但运行时只需其中一个。PDF 文本提取效果取决于原始排版；扫描件 OCR、复杂表格结构恢复和公式语义解析不在本最小版本承诺范围内。无法可靠解析时，使用 `partial` 或 `failed` 状态并指出页码和人工接管位置，不得猜测内容。

## 路径与调用条件

- 所有脚本位于 `scripts/`，同目录模块通过 Python 脚本目录自动导入，不需要配置 PYTHONPATH。
- 示例输入位于 `examples/`，结构定义位于 `schemas/`，方法说明位于 `references/`。
- 真实运行输出必须写入用户指定的独立工作目录，不依赖作者电脑上的绝对路径。
- 从 Skill 根目录执行文档中的相对命令；从其他目录执行时使用脚本绝对路径。
- `examples/output/` 是合成示例输出，不是正式案例答案，也不是运行时的输入依赖。

## 资源来源

本包的脚本、Schema、提示规则、合成论文和候选数据均随 Skill 提供。合成论文仅用于最小调用示例与单元测试，未复制组织方案例、白板或正式答案。
