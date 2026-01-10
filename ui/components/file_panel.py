# ui/components/file_panel.py
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QListWidget
from PyQt6.QtCore import pyqtSignal
from qfluentwidgets import PushButton, SubtitleLabel, CardWidget
from typing import List
import os


class FilePanel(CardWidget):
    """左侧文件面板"""

    file_selected = pyqtSignal(int)
    dataset_loaded = pyqtSignal(list, str)
    label_path_set = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(250)

        layout = QVBoxLayout(self)

        # 标题
        layout.addWidget(SubtitleLabel("文件列表"))

        # 按钮组
        load_btn = PushButton("选择图像目录")
        load_btn.clicked.connect(self._select_dataset)
        layout.addWidget(load_btn)

        label_btn = PushButton("选择标注目录")
        label_btn.clicked.connect(self._select_label_path)
        layout.addWidget(label_btn)

        # 文件列表
        self.file_list = QListWidget()
        self.file_list.currentRowChanged.connect(self.file_selected.emit)
        layout.addWidget(self.file_list)

    def _select_dataset(self):
        """选择数据集"""
        from PyQt6.QtWidgets import QFileDialog

        path = QFileDialog.getExistingDirectory(self, "选择图像目录")
        if path:
            files = sorted([f for f in os.listdir(path)
                            if f.lower().endswith(('.png', '.jpg', '.jpeg'))])

            self.file_list.clear()
            self.file_list.addItems(files)

            self.dataset_loaded.emit(files, path)

    def _select_label_path(self):
        """选择标注目录"""
        from PyQt6.QtWidgets import QFileDialog

        path = QFileDialog.getExistingDirectory(self, "选择标注目录")
        if path:
            self.label_path_set.emit(path)

    def set_current_index(self, idx: int):
        """设置当前选中项"""
        self.file_list.setCurrentRow(idx)
