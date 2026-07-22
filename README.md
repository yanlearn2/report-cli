# Report-CLI

报表图片标题裁剪 + OCR 重命名工具。

从表格图片中自动裁剪标题区域，通过 OCR 识别标题文字，并以此重命名图片文件。

## 安装

### 从源码安装

```bash
git clone <repo-url>
cd report-cli
pip install -e .
```

### 系统依赖

需要安装 Tesseract OCR 引擎：

- **Ubuntu/Debian**: `sudo apt install tesseract-ocr tesseract-ocr-chi-sim`
- **macOS**: `brew install tesseract tesseract-lang`
- **Windows**: 从 [UB-Mannheim Tesseract](https://github.com/UB-Mannheim/tesseract/wiki) 下载安装，并使用 `--tesseract-path` 指定路径

## 使用方法

### rename - 完整流程（推荐）

裁剪标题 + OCR 识别 + 重命名，一步完成：

```bash
# 处理目录中的所有图片（移动模式，原文件会被删除）
report-cli rename ./reports/ -o ./output/

# 复制模式（保留原文件）
report-cli rename ./reports/ -o ./output/ --copy

# 预览模式（不实际执行）
report-cli rename ./reports/ --preview

# 递归扫描子目录
report-cli rename ./reports/ -r -o ./output/

# 排除已处理的标题图
report-cli rename ./reports/ --exclude "*_标题.png" -o ./output/

# 指定冲突处理策略
report-cli rename ./reports/ --on-conflict skip
```

### cut - 只裁剪标题

```bash
report-cli cut ./reports/ -o ./titles/
```

### ocr - 只做 OCR 识别

```bash
# 输出到终端
report-cli ocr ./titles/*.png

# 输出到文件
report-cli ocr ./titles/ -o result.txt
```

### batch - 批量处理（多线程）

```bash
# 默认4线程，支持复制模式
report-cli batch ./reports/ --workers 8 -o ./output/ --copy

# 递归扫描子目录
report-cli batch ./reports/ -r --workers 4 -o ./output/
```

### preview - 预览裁剪效果

```bash
report-cli preview ./reports/ -o ./preview/
```

## 参数说明

### 通用参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-o/--output-dir` | 输出目录 | `./output` |
| `-r/--recursive` | 递归扫描子目录 | 否 |
| `--exclude` | 排除文件模式（可多次指定） | 无 |
| `-v/--verbose` | 详细输出 | 否 |
| `--tesseract-path` | Tesseract 可执行文件路径 | PATH 中查找 |

### OCR 参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--lang` | Tesseract 语言 | `chi_sim+eng` |
| `--psm` | 页面分割模式 | `7`（单行文本） |
| `--scale` | 图片放大倍数 | `4` |

### 裁剪参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--dark-ratio` | 分隔线深色像素占比阈值 | `0.5` |
| `--search-range` | 搜索分隔线的像素范围 | `500` |

### 操作模式

| 参数 | 说明 |
|------|------|
| `--copy` | 复制模式，保留原文件（另存为） |
| `--move`（默认） | 移动模式，删除原文件（重命名） |

### 冲突处理

| 策略 | 行为 |
|------|------|
| `rename`（默认） | 重复时加 `_1`、`_2` 后缀 |
| `skip` | 跳过已存在文件 |
| `overwrite` | 直接覆盖 |

## 打包

### Windows exe

```bash
pip install pyinstaller
pyinstaller --onefile --name report-cli src/report_cli/cli.py
```

### PyPI 发布

```bash
pip install build twine
python -m build
twine upload dist/*
```

## 退出码

| 退出码 | 含义 |
|--------|------|
| `0` | 全部成功 |
| `1` | 未找到图片 |
| `2` | 全部失败 |
| `3` | 部分失败 |
