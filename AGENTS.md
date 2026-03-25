# SplitGrid 项目说明

## 项目用途

SplitGrid 是一个以 Windows 为主要运行环境的桌面标注工具，用于在已有 LabelMe 多边形标注的基础上，对阵列类目标进行网格化分割。应用基于 `PyQt6` 和 `PyQt6-Fluent-Widgets` 构建，负责加载图像目录与对应 JSON 标注、预览切分结果，并将更新后的标注写回磁盘。

## 技术栈

- Python `>=3.12`，以 [pyproject.toml](/C:/Users/ArtichoKaleyard/Documents/PyCharmProjects/SplitGrid/pyproject.toml) 为准
- 依赖管理默认使用原生 `uv`，同时保留 `pip` 兼容入口
- GUI：`PyQt6`、`pyqt6-fluent-widgets`、`pyqt6-frameless-window`
- 图像与算法：`opencv-python-headless`、`numpy`、`scipy`、`matplotlib`
- 打包：`PyInstaller`，配置文件为 [SplitGrid.spec](/C:/Users/ArtichoKaleyard/Documents/PyCharmProjects/SplitGrid/SplitGrid.spec)

## 常用命令

- 安装或同步依赖：`uv sync`
- `pip` 兼容安装：`pip install -r requirements.txt`
- 启动应用：`uv run python main.py`
- `pip` 环境启动：`python main.py`
- 构建 Windows 可执行文件：`build.bat`
- 直接调试打包流程：`uv run pyinstaller SplitGrid.spec --clean`

## 关键文件

- [main.py](/C:/Users/ArtichoKaleyard/Documents/PyCharmProjects/SplitGrid/main.py)：Qt 应用入口
- [ui/main_window.py](/C:/Users/ArtichoKaleyard/Documents/PyCharmProjects/SplitGrid/ui/main_window.py)：主窗口、导航、快捷键和主流程编排
- [data/app_state.py](/C:/Users/ArtichoKaleyard/Documents/PyCharmProjects/SplitGrid/data/app_state.py)：共享状态、选择状态、预览结果与撤销重做协调
- [core/wave_analyzer.py](/C:/Users/ArtichoKaleyard/Documents/PyCharmProjects/SplitGrid/core/wave_analyzer.py)：智能分割分析
- [core/polygon_splitter.py](/C:/Users/ArtichoKaleyard/Documents/PyCharmProjects/SplitGrid/core/polygon_splitter.py)：多边形切分逻辑
- [core/batch_splitter.py](/C:/Users/ArtichoKaleyard/Documents/PyCharmProjects/SplitGrid/core/batch_splitter.py)：批量分析与投票流程
- [docs/help.md](/C:/Users/ArtichoKaleyard/Documents/PyCharmProjects/SplitGrid/docs/help.md)：应用内帮助文档来源

## 工作约束

- 运行和工具调用默认优先使用 `uv run ...`，但 README 需要保留 `pip` 兼容安装说明，因为仓库现在补充了 [requirements.txt](/C:/Users/ArtichoKaleyard/Documents/PyCharmProjects/SplitGrid/requirements.txt)。
- 真实启动路径是 `main.py -> ui/main_window.py`；涉及界面行为时，优先从这条主链路核对，而不是只看局部组件。
- 标注读写链路主要围绕 `utils/file_manager.py` 与 `data/label_manager.py`，凡是改动数据集路径或 JSON 输出的实现，都应结合真实 LabelMe 文件验证。
- `build.bat` 已经负责在 `uv` 环境内检查并调用 `PyInstaller`；除非打包需求发生变化，否则优先复用这条构建路径。
- 版本治理以软著申报口径为准：`v1.0.0 Release` 是当前正式发布序列的起点。后续正式版本只沿语义化版本继续递增，如 `1.0.1`、`1.1.0`、`2.0.0`；预发布版本使用 `1.1.0-alpha.1`、`1.1.0-beta.1`、`1.1.0-rc.1` 这类写法。
- Git 历史中出现过的 `2.0`、`3.0-alpha` 等旧命名统一视为软著版本体系建立前的内部开发阶段标记，不参与当前正式发布序列的大小比较，也不要再回写进当前 UI、README 或包元数据。

## 已知风险

- 仓库当前没有测试或 lint 任务配置。涉及行为修改时，需要明确说明手动验证方式，以及哪些部分未验证。
- 当前 `git status` 能看到多个未跟踪的 `__pycache__` 目录，提交或审查变更时不要把它们混进去。
- 这是一个明显依赖 Windows 环境的桌面应用，包含 `pywin32`、Fluent UI 组件和 `build.bat` 打包流程。不要默认假设 Linux 上能直接运行或打包成功。
