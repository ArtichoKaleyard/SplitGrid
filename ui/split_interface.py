# ui/split_interface.py
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QSplitter
from PyQt6.QtCore import Qt


class SplitInterface(QWidget):
    """分割标注界面 - 主要工作区域"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("splitInterface")
        self.main_window = parent
        self._init_ui()

    def _init_ui(self):
        """初始化UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # 主分割器（水平分割）
        main_splitter = QSplitter(Qt.Orientation.Horizontal)

        # ===== 左侧：文件面板 =====
        # 从 main_window 获取已创建的 file_panel
        if hasattr(self.main_window, 'file_panel'):
            main_splitter.addWidget(self.main_window.file_panel)

        # ===== 中央：画布视图 =====
        if hasattr(self.main_window, 'canvas_view'):
            main_splitter.addWidget(self.main_window.canvas_view)

        # ===== 右侧：控制面板 =====
        if hasattr(self.main_window, 'control_panel'):
            main_splitter.addWidget(self.main_window.control_panel)

        # 设置分割比例 (1:4:2)
        main_splitter.setStretchFactor(0, 1)
        main_splitter.setStretchFactor(1, 4)
        main_splitter.setStretchFactor(2, 2)

        layout.addWidget(main_splitter)