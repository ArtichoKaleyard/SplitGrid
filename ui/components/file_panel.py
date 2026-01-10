# ui/components/file_panel.py
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QListWidget
from PyQt6.QtCore import pyqtSignal
from qfluentwidgets import PushButton, SubtitleLabel, CardWidget, BodyLabel
from typing import List
import os


class FilePanel(CardWidget):
    """左侧文件面板"""

    file_selected = pyqtSignal(int)
    dataset_loaded = pyqtSignal(list, str)
    label_path_set = pyqtSignal(str)
    prev_image_requested = pyqtSignal()
    next_image_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(280)
        self.setMaximumWidth(320)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # ===== 标题 =====
        layout.addWidget(SubtitleLabel("文件导航"))

        # ===== 路径选择按钮 =====
        btn_frame = QWidget()
        btn_layout = QVBoxLayout(btn_frame)
        btn_layout.setSpacing(5)

        load_btn = PushButton("📂 选择图像目录")
        load_btn.clicked.connect(self._select_dataset)
        btn_layout.addWidget(load_btn)

        label_btn = PushButton("📁 选择标注目录")
        label_btn.clicked.connect(self._select_label_path)
        btn_layout.addWidget(label_btn)

        layout.addWidget(btn_frame)

        # ===== 导航按钮 =====
        nav_frame = QWidget()
        nav_layout = QHBoxLayout(nav_frame)
        nav_layout.setSpacing(5)

        self.prev_btn = PushButton("◀ 上一张")
        self.prev_btn.clicked.connect(self.prev_image_requested.emit)
        self.prev_btn.setEnabled(False)
        nav_layout.addWidget(self.prev_btn)

        self.next_btn = PushButton("下一张 ▶")
        self.next_btn.clicked.connect(self.next_image_requested.emit)
        self.next_btn.setEnabled(False)
        nav_layout.addWidget(self.next_btn)

        layout.addWidget(nav_frame)

        # ===== 文件列表 =====
        layout.addWidget(BodyLabel("图像列表:"))

        self.file_list = QListWidget()
        self.file_list.currentRowChanged.connect(self._on_selection_changed)
        layout.addWidget(self.file_list)

        # ===== 状态信息 =====
        self.status_label = BodyLabel("未加载文件")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

    def _select_dataset(self):
        """选择数据集"""
        from PyQt6.QtWidgets import QFileDialog

        path = QFileDialog.getExistingDirectory(self, "选择图像目录")
        if path:
            files = sorted([f for f in os.listdir(path)
                            if f.lower().endswith(('.png', '.jpg', '.jpeg'))])

            self.file_list.clear()
            self.file_list.addItems(files)

            self.prev_btn.setEnabled(len(files) > 0)
            self.next_btn.setEnabled(len(files) > 0)

            self.status_label.setText(f"已加载 {len(files)} 张图像")
            self.dataset_loaded.emit(files, path)

    def _select_label_path(self):
        """选择标注目录"""
        from PyQt6.QtWidgets import QFileDialog

        path = QFileDialog.getExistingDirectory(self, "选择标注目录")
        if path:
            self.label_path_set.emit(path)
            self.status_label.setText(f"标注目录: {os.path.basename(path)}")

    def _on_selection_changed(self, row: int):
        """列表选择变化"""
        if row >= 0:
            self.file_selected.emit(row)
            total = self.file_list.count()
            self.status_label.setText(f"当前: {row + 1}/{total}")

    def set_current_index(self, idx: int):
        """设置当前选中项"""
        self.file_list.setCurrentRow(idx)

    def update_navigation_buttons(self, idx: int, total: int):
        """更新导航按钮状态"""
        self.prev_btn.setEnabled(idx > 0)
        self.next_btn.setEnabled(idx < total - 1)
