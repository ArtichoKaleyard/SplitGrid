# ui/help_interface.py
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QTextBrowser, QHBoxLayout, QFileDialog
from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QFont
from qfluentwidgets import (
    CardWidget, TitleLabel, CaptionLabel,
    PushButton, FluentIcon, InfoBar, InfoBarPosition,
    isDarkTheme
)
import markdown
import os
from pathlib import Path


class HelpInterface(QWidget):
    """帮助页面 - 渲染Markdown文档"""

    def __init__(self, parent=None):
        super().__init__(parent=parent)
        self.setObjectName("helpInterface")

        # 默认帮助文档路径
        self.help_file_path = self._get_default_help_path()

        self._init_ui()
        self._load_help_content()

    def _get_default_help_path(self) -> str:
        """获取默认帮助文档路径"""
        # 尝试多个可能的路径
        possible_paths = [
            "docs/help.md",
            "help.md",
            "README.md",
            "../docs/help.md",
            "../help.md"
        ]

        for path in possible_paths:
            if os.path.exists(path):
                return path

        # 如果都不存在，返回第一个作为默认
        return possible_paths[0]

    def _init_ui(self):
        """初始化UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(20)

        # 标题卡片
        title_card = CardWidget(self)
        title_layout = QVBoxLayout(title_card)
        title_layout.setContentsMargins(20, 20, 20, 20)

        title_label = TitleLabel("使用帮助", self)
        title_layout.addWidget(title_label)

        caption = CaptionLabel("查看工具的详细使用说明和功能介绍", self)
        caption.setTextColor(Qt.GlobalColor.gray, Qt.GlobalColor.lightGray)
        title_layout.addWidget(caption)

        # 按钮行
        button_layout = QHBoxLayout()
        button_layout.setSpacing(10)

        self.refresh_btn = PushButton(FluentIcon.SYNC, "刷新", self)
        self.refresh_btn.clicked.connect(self._load_help_content)
        button_layout.addWidget(self.refresh_btn)

        self.open_file_btn = PushButton(FluentIcon.FOLDER, "打开其他文档", self)
        self.open_file_btn.clicked.connect(self._open_custom_file)
        button_layout.addWidget(self.open_file_btn)

        button_layout.addStretch(1)

        self.file_path_label = CaptionLabel(f"当前文档: {self.help_file_path}", self)
        self.file_path_label.setTextColor(Qt.GlobalColor.gray, Qt.GlobalColor.lightGray)
        button_layout.addWidget(self.file_path_label)

        title_layout.addLayout(button_layout)
        layout.addWidget(title_card)

        # 内容卡片
        content_card = CardWidget(self)
        content_layout = QVBoxLayout(content_card)
        content_layout.setContentsMargins(0, 0, 0, 0)

        # Markdown渲染器
        self.text_browser = QTextBrowser(self)
        self.text_browser.setOpenExternalLinks(True)
        self.text_browser.setFont(QFont("Segoe UI", 10))

        # 设置样式
        self._update_browser_style()

        content_layout.addWidget(self.text_browser)
        layout.addWidget(content_card, 1)  # 占据剩余空间

    def _update_browser_style(self):
        """根据主题更新浏览器样式"""
        is_dark = isDarkTheme()

        if is_dark:
            bg_color = "#2b2b2b"
            text_color = "#e0e0e0"
            link_color = "#4da6ff"
            code_bg = "#1e1e1e"
            border_color = "#404040"
        else:
            bg_color = "#ffffff"
            text_color = "#1f1f1f"
            link_color = "#0066cc"
            code_bg = "#f5f5f5"
            border_color = "#e0e0e0"

        style = f"""
        QTextBrowser {{
            background-color: {bg_color};
            color: {text_color};
            border: none;
            padding: 20px;
            font-size: 14px;
            line-height: 1.6;
        }}
        """
        self.text_browser.setStyleSheet(style)

    def _load_help_content(self):
        """加载并渲染Markdown内容"""
        try:
            if not os.path.exists(self.help_file_path):
                self._show_default_content()
                InfoBar.warning(
                    title="文件未找到",
                    content=f"帮助文档不存在: {self.help_file_path}",
                    orient=Qt.Orientation.Horizontal,
                    isClosable=True,
                    position=InfoBarPosition.TOP,
                    duration=3000,
                    parent=self
                )
                return

            # 读取Markdown文件
            with open(self.help_file_path, 'r', encoding='utf-8') as f:
                md_content = f.read()

            # 转换为HTML
            html_content = self._markdown_to_html(md_content)

            # 设置内容
            self.text_browser.setHtml(html_content)

            # 更新文件路径显示
            self.file_path_label.setText(f"当前文档: {self.help_file_path}")

        except Exception as e:
            self._show_error_content(str(e))
            InfoBar.error(
                title="加载失败",
                content=f"无法加载帮助文档: {str(e)}",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                position=InfoBarPosition.TOP,
                duration=3000,
                parent=self
            )

    def _markdown_to_html(self, md_content: str) -> str:
        """将Markdown转换为HTML"""
        # 使用markdown库进行转换，支持扩展
        html_body = markdown.markdown(
            md_content,
            extensions=[
                'extra',  # 支持表格、代码块等
                'codehilite',  # 代码高亮
                'toc',  # 目录
                'nl2br',  # 换行转<br>
                'sane_lists'  # 更好的列表支持
            ]
        )

        # 包装完整的HTML文档
        is_dark = isDarkTheme()

        if is_dark:
            bg_color = "#2b2b2b"
            text_color = "#e0e0e0"
            link_color = "#4da6ff"
            code_bg = "#1e1e1e"
            border_color = "#404040"
            heading_color = "#ffffff"
        else:
            bg_color = "#ffffff"
            text_color = "#1f1f1f"
            link_color = "#0066cc"
            code_bg = "#f5f5f5"
            border_color = "#e0e0e0"
            heading_color = "#000000"

        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <style>
                body {{
                    font-family: 'Segoe UI', 'Microsoft YaHei', sans-serif;
                    line-height: 1.8;
                    color: {text_color};
                    background-color: {bg_color};
                    padding: 20px;
                    max-width: 900px;
                    margin: 0 auto;
                }}
                h1, h2, h3, h4, h5, h6 {{
                    color: {heading_color};
                    margin-top: 24px;
                    margin-bottom: 16px;
                    font-weight: 600;
                    line-height: 1.25;
                }}
                h1 {{
                    font-size: 2em;
                    border-bottom: 2px solid {border_color};
                    padding-bottom: 8px;
                }}
                h2 {{
                    font-size: 1.5em;
                    border-bottom: 1px solid {border_color};
                    padding-bottom: 6px;
                }}
                h3 {{ font-size: 1.25em; }}
                h4 {{ font-size: 1.1em; }}

                p {{
                    margin-bottom: 16px;
                }}

                a {{
                    color: {link_color};
                    text-decoration: none;
                }}
                a:hover {{
                    text-decoration: underline;
                }}

                code {{
                    background-color: {code_bg};
                    padding: 2px 6px;
                    border-radius: 3px;
                    font-family: 'Consolas', 'Monaco', monospace;
                    font-size: 0.9em;
                }}

                pre {{
                    background-color: {code_bg};
                    padding: 16px;
                    border-radius: 6px;
                    overflow-x: auto;
                    border: 1px solid {border_color};
                }}

                pre code {{
                    background-color: transparent;
                    padding: 0;
                }}

                blockquote {{
                    border-left: 4px solid {link_color};
                    padding-left: 16px;
                    margin-left: 0;
                    color: {text_color};
                    opacity: 0.8;
                }}

                ul, ol {{
                    padding-left: 2em;
                    margin-bottom: 16px;
                }}

                li {{
                    margin-bottom: 8px;
                }}

                table {{
                    border-collapse: collapse;
                    width: 100%;
                    margin-bottom: 16px;
                }}

                th, td {{
                    border: 1px solid {border_color};
                    padding: 8px 12px;
                    text-align: left;
                }}

                th {{
                    background-color: {code_bg};
                    font-weight: 600;
                }}

                tr:nth-child(even) {{
                    background-color: {code_bg};
                }}

                hr {{
                    border: none;
                    border-top: 1px solid {border_color};
                    margin: 24px 0;
                }}

                img {{
                    max-width: 100%;
                    height: auto;
                    border-radius: 4px;
                }}

                kbd {{
                    background-color: {code_bg};
                    border: 1px solid {border_color};
                    border-radius: 3px;
                    padding: 2px 6px;
                    font-family: 'Consolas', 'Monaco', monospace;
                    font-size: 0.9em;
                }}
            </style>
        </head>
        <body>
            {html_body}
        </body>
        </html>
        """

        return html

    def _show_default_content(self):
        """显示默认帮助内容"""
        default_content = """
# 阵列分割标注工具 - 使用帮助

## 欢迎使用

阵列分割标注工具是一个专业的图像标注辅助工具，支持智能识别和分割规则排列的对象。

## 快速开始

### 1. 加载数据集

1. 点击 **文件 → 选择图像目录**，或使用快捷键 `Ctrl+O`
2. 选择包含图像的文件夹
3. 点击 **文件 → 选择标注目录**，选择存储标注文件的位置

### 2. 基本操作

- **上一张/下一张**: 使用左右方向键 `←` `→` 导航
- **选择区域**: 左键点击多边形
- **缩放**: 鼠标滚轮
- **平移**: 右键拖拽
- **重置视图**: 按 `R` 键

### 3. 分割功能

#### 均匀分割
适用于等间距排列的对象，只需设置行列数即可。

#### 智能分割（波峰检测）
适用于不规则排列的对象，工具会自动检测对象边界。

- **自动推荐**: 启用后自动分析最佳参数
- **灵敏度调节**: 调整检测的敏感程度
- **实时预览**: 查看分割效果

### 4. 批量处理

1. 按住 `Shift` 键点击多个区域
2. 或使用 `Ctrl+A` 全选
3. 点击 **批量分析** 进行智能处理
4. 在弹出窗口中调整参数
5. 点击 **批量应用** 完成处理

## 快捷键列表

### 文件操作
- `Ctrl+O` - 打开图像目录
- `Ctrl+S` - 保存标注
- `Ctrl+Q` - 退出程序

### 导航
- `←` / `→` - 上一张/下一张图像
- `R` - 重置缩放

### 编辑
- `Enter` - 应用分割
- `Ctrl+Z` - 撤销
- `Ctrl+Y` - 重做
- `Ctrl+A` - 全选
- `Esc` - 清除选择

### 鼠标
- **左键** - 选择区域
- **滚轮** - 缩放图像
- **右键拖拽** - 平移图像
- **Shift+左键** - 多选区域

## 高级功能

### 调试模式
按 `D` 键打开调试窗口，查看波形分析的详细信息。

### 参数说明

- **行数/列数**: 分割的网格大小
- **间隙百分比**: 子区域之间的间距
- **灵敏度**: 波峰检测的敏感程度（数值越大越敏感）
- **边缘留白**: 忽略边缘的像素范围
- **对比度增强**: 提高图像对比度以改善检测

## 技巧与建议

1. **首次使用**: 建议先在几张图像上测试参数
2. **批量处理**: 参数调整完成后再进行批量处理
3. **定期保存**: 使用 `Ctrl+S` 定期保存工作
4. **调试帮助**: 遇到问题时开启调试模式查看详情

## 常见问题

**Q: 为什么智能分割效果不好？**  
A: 尝试调整灵敏度参数，或增加对比度增强。

**Q: 如何撤销错误操作？**  
A: 使用 `Ctrl+Z` 撤销，支持多级撤销。

**Q: 批量处理后如何调整个别图像？**  
A: 导航到该图像，重新选择区域并单独处理。

## 联系我们

如需更多帮助，请访问项目主页或联系开发团队。

---

*提示: 此帮助文档可以通过修改 `docs/help.md` 文件进行自定义。*
        """

        html = self._markdown_to_html(default_content)
        self.text_browser.setHtml(html)

    def _show_error_content(self, error_msg: str):
        """显示错误内容"""
        error_content = f"""
# 加载错误

无法加载帮助文档。

## 错误信息

```
{error_msg}
```

## 解决方案

1. 确保帮助文档文件存在
2. 检查文件路径是否正确
3. 确认文件编码为 UTF-8
4. 点击"打开其他文档"按钮选择正确的文件

当前尝试加载的文件路径:
```
{self.help_file_path}
```
        """

        html = self._markdown_to_html(error_content)
        self.text_browser.setHtml(html)

    def _open_custom_file(self):
        """打开自定义Markdown文件"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择帮助文档",
            "",
            "Markdown文件 (*.md);;所有文件 (*.*)"
        )

        if file_path:
            self.help_file_path = file_path
            self._load_help_content()