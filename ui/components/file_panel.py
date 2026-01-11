# ui/components/file_panel.py
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QListWidget
from PyQt6.QtCore import pyqtSignal
from qfluentwidgets import (PushButton, SubtitleLabel, CardWidget, BodyLabel,
                            TransparentToolButton, FluentIcon)
import os

# ==================== 可折叠卡片组件 (复用自 ControlPanel) ====================
class CollapsibleCard(CardWidget):
    """带有标题和折叠按钮的卡片"""
    def __init__(self, title: str, parent=None, start_expanded=True):
        super().__init__(parent)
        self.expanded = start_expanded

        # 主布局
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(16, 12, 16, 12)
        self.main_layout.setSpacing(10)

        # === 标题栏 ===
        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)

        # 标题
        self.title_label = SubtitleLabel(title)
        header_layout.addWidget(self.title_label)
        header_layout.addStretch(1)

        # 折叠按钮
        self.toggle_btn = TransparentToolButton(
            FluentIcon.CHEVRON_DOWN_MED if start_expanded else FluentIcon.CHEVRON_DOWN_MED,
            self
        )
        self.toggle_btn.clicked.connect(self.toggle)
        header_layout.addWidget(self.toggle_btn)

        self.main_layout.addWidget(header)

        # === 内容容器 ===
        self.content_widget = QWidget()
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(10)
        self.main_layout.addWidget(self.content_widget)

        # 初始化状态
        self.content_widget.setVisible(start_expanded)
        self._update_icon()

    def add_widget(self, widget):
        """向内容区域添加控件"""
        self.content_layout.addWidget(widget)

    def toggle(self):
        """切换折叠状态"""
        self.expanded = not self.expanded
        self._update_icon()
        self.content_widget.setVisible(self.expanded)

    def set_expanded(self, expanded: bool):
        """强制设置折叠状态"""
        if self.expanded != expanded:
            self.toggle()

    def _update_icon(self):
        self.toggle_btn.setIcon(FluentIcon.CARE_UP_SOLID if self.expanded else FluentIcon.CHEVRON_DOWN_MED)


# ==================== 文件面板 ====================
class FilePanel(CardWidget):
    """左侧文件面板"""

    file_selected = pyqtSignal(int)
    dataset_loaded = pyqtSignal(list, str)
    label_path_set = pyqtSignal(str)
    prev_image_requested = pyqtSignal()
    next_image_requested = pyqtSignal()

    # 新增信号：type (success/warning/error), title, content
    show_message_signal = pyqtSignal(str, str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(100)
        self.setMaximumWidth(300)

        # 状态标志：用于自动折叠
        self._has_images = False
        self._has_labels = False

        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        # 适当减小外层边距，因为内部有卡片
        layout.setContentsMargins(10, 10, 10, 10)

        # ===== 1. 导入区域 (可折叠) =====
        self.import_card = CollapsibleCard("数据导入", self, start_expanded=True)

        load_btn = PushButton("📂 选择图像目录")
        load_btn.clicked.connect(self._select_dataset)
        self.import_card.add_widget(load_btn)

        label_btn = PushButton("📁 选择标注目录")
        label_btn.clicked.connect(self._select_label_path)
        self.import_card.add_widget(label_btn)

        layout.addWidget(self.import_card)

        # ===== 2. 文件列表标题与导航 =====
        # 将导航放在列表上方，稍微紧凑一些
        nav_header = QWidget()
        nav_layout = QHBoxLayout(nav_header)
        nav_layout.setContentsMargins(0, 5, 0, 0)

        list_label = SubtitleLabel("文件列表")
        nav_layout.addWidget(list_label)
        nav_layout.addStretch()

        layout.addWidget(nav_header)

        # 导航按钮组
        nav_frame = QWidget()
        btn_layout = QHBoxLayout(nav_frame)
        btn_layout.setContentsMargins(0, 0, 0, 0)
        btn_layout.setSpacing(5)

        self.prev_btn = PushButton("◀")
        self.prev_btn.setToolTip("上一张 (A)")
        self.prev_btn.clicked.connect(self.prev_image_requested.emit)
        self.prev_btn.setEnabled(False)
        self.prev_btn.setFixedWidth(40) # 缩小宽度
        btn_layout.addWidget(self.prev_btn)

        self.next_btn = PushButton("▶")
        self.next_btn.setToolTip("下一张 (D)")
        self.next_btn.clicked.connect(self.next_image_requested.emit)
        self.next_btn.setEnabled(False)
        self.next_btn.setFixedWidth(40)
        btn_layout.addWidget(self.next_btn)

        nav_layout.addWidget(nav_frame)

        # ===== 3. 文件列表 =====
        self.file_list = QListWidget()
        self.file_list.currentRowChanged.connect(self._on_selection_changed)
        layout.addWidget(self.file_list)

        # ===== 4. 状态信息 =====
        self.status_label = BodyLabel("请先导入数据")
        self.status_label.setStyleSheet("color: #666;")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

    def update_file_list(self, files: list, path: str):
        """
        [新增] 外部更新文件列表 (供 HomeInterface 跳转时调用)
        """
        self.file_list.clear()
        self.file_list.addItems(files)

        self.prev_btn.setEnabled(len(files) > 0)
        self.next_btn.setEnabled(len(files) > 0)

        self.status_label.setText(f"已加载 {len(files)} 张图像")

        # 标记状态并检查折叠
        self._has_images = True
        self._check_auto_collapse()

    def update_label_status(self, path: str):
        """
        [新增] 外部更新标注状态 (供 HomeInterface 跳转时调用)
        """
        current_text = self.status_label.text()
        dir_name = os.path.basename(path)

        # 避免重复显示
        if f"标注: {dir_name}" not in current_text:
            if "已加载" in current_text:
                self.status_label.setText(f"{current_text}\n标注: {dir_name}")
            else:
                self.status_label.setText(f"标注目录: {dir_name}")

        # 标记状态并检查折叠
        self._has_labels = True
        self._check_auto_collapse()

    def _check_auto_collapse(self):
        """如果图片和标注都已加载，自动折叠导入面板"""
        if self._has_images and self._has_labels:
            if self.import_card.expanded:
                self.import_card.set_expanded(False)

    def _select_dataset(self):
        """选择数据集"""
        from PyQt6.QtWidgets import QFileDialog

        path = QFileDialog.getExistingDirectory(self, "选择图像目录")
        if path:
            files = sorted([f for f in os.listdir(path)
                            if f.lower().endswith(('.png', '.jpg', '.jpeg'))])

            # 如果目录为空，弹出警告
            if not files:
                # 发送警告信号
                self.show_message_signal.emit(
                    'warning',
                    '未找到图像',
                    '该目录下没有支持的图像文件 (.png, .jpg)'
                )
                return

            # 通知 MainWindow 加载数据
            self.dataset_loaded.emit(files, path)
            self.show_message_signal.emit('success', '图像导入成功', f"已加载 {len(files)} 张图像")

            # 同时更新自己的 UI (虽然 MainWindow 可能会回调 update_file_list，但自己触发的可以直接更新)
            self.update_file_list(files, path)

    def _select_label_path(self):
        """选择标注目录"""
        from PyQt6.QtWidgets import QFileDialog

        path = QFileDialog.getExistingDirectory(self, "选择标注目录")
        if path:
            self.label_path_set.emit(path)
            self.show_message_signal.emit('success', '标注路径设置成功', f"目录: {os.path.basename(path)}")

            # 更新自己的 UI
            self.update_label_status(path)

    def _on_selection_changed(self, row: int):
        """列表选择变化"""
        if row >= 0:
            self.file_selected.emit(row)

    def set_current_index(self, idx: int):
        """设置当前选中项"""
        self.file_list.setCurrentRow(idx)

    def update_navigation_buttons(self, idx: int, total: int):
        """更新导航按钮状态"""
        self.prev_btn.setEnabled(idx > 0)
        self.next_btn.setEnabled(idx < total - 1)
