# ui/home_interface.py
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from qfluentwidgets import (PushButton, FluentIcon, TitleLabel, SubtitleLabel,
                            BodyLabel, CardWidget, StrongBodyLabel, PrimaryPushButton)
import os

class HomeInterface(QWidget):
    """主页界面 - 欢迎页面和快速开始"""

    dataset_selected = pyqtSignal(list, str)  # file_list, dataset_path
    label_path_selected = pyqtSignal(str)  # label_path
    navigate_to_split = pyqtSignal()  # 跳转到分割标注页

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("homeInterface")
        self._init_ui()

        # 临时存储路径，用于确认时发射
        self._temp_files = []
        self._temp_img_path = None
        self._temp_label_path = None

    def _init_ui(self):
        """初始化UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(60, 40, 60, 40)
        layout.setSpacing(30)

        # ===== 顶部标题区域 =====
        title_layout = QVBoxLayout()
        title_layout.setSpacing(10)

        # 1. 主标题：使用项目名 SplitGrid - 阵列分割标注工具
        title = TitleLabel("SplitGrid - 阵列分割标注工具", self)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # 2. 副标题：具体功能描述
        subtitle = SubtitleLabel("Intelligent Array Splitting & Annotation Tool", self)
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setStyleSheet("color: #606060;")

        title_layout.addWidget(title)
        title_layout.addWidget(subtitle)

        layout.addLayout(title_layout)
        layout.addSpacing(20)

        # ===== 中间卡片区域 - 左右布局 =====
        # 创建一个水平布局容器，包含左右两个卡片
        cards_layout = QHBoxLayout()
        cards_layout.setSpacing(30)

        # ----- 左侧：快速开始卡片 -----
        quick_start_card = CardWidget(self)
        quick_start_layout = QVBoxLayout(quick_start_card)
        quick_start_layout.setContentsMargins(30, 25, 30, 25)
        quick_start_layout.setSpacing(15)

        # 卡片标题
        card_title = StrongBodyLabel("🚀 快速开始", self)
        card_title.setFont(QFont("Microsoft YaHei", 14, QFont.Weight.Bold))
        quick_start_layout.addWidget(card_title)

        # 说明文字
        self.step_labels = [
            BodyLabel("1. 选择包含图像文件的数据集目录", self),
            BodyLabel("2. 确认或选择标注文件目录", self),
            BodyLabel("3. 点击进入工作区开始标注", self)
        ]
        for step in self.step_labels:
            step.setStyleSheet("color: #505050; font-size: 13px; padding: 3px 0;")
            quick_start_layout.addWidget(step)

        quick_start_layout.addSpacing(10)

        # 按钮区域
        btn_layout = QHBoxLayout()

        self.dataset_btn = PushButton(FluentIcon.FOLDER_ADD, "选择图像目录", self)
        self.dataset_btn.clicked.connect(self._select_dataset)
        btn_layout.addWidget(self.dataset_btn)

        self.label_btn = PushButton(FluentIcon.TAG, "选择标注目录", self)
        self.label_btn.setEnabled(False)
        self.label_btn.clicked.connect(self._select_label_path)
        btn_layout.addWidget(self.label_btn)

        quick_start_layout.addLayout(btn_layout)

        # 状态和进入按钮
        self.status_label = BodyLabel("", self)
        self.status_label.setStyleSheet("color: #0078D4; font-size: 12px;")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        quick_start_layout.addWidget(self.status_label)

        # 进入工作区按钮 (高亮主按钮)
        self.start_btn = PrimaryPushButton(FluentIcon.PLAY, "进入工作区", self)
        self.start_btn.setEnabled(False) # 默认禁用
        self.start_btn.setMinimumHeight(40)
        self.start_btn.clicked.connect(self._on_start_clicked)
        quick_start_layout.addWidget(self.start_btn)

        # 将左侧卡片加入水平布局
        cards_layout.addWidget(quick_start_card)  # <<< 左边卡片

        # ----- 右侧：功能特性卡片 -----
        features_card = CardWidget(self)
        features_layout = QVBoxLayout(features_card)
        features_layout.setContentsMargins(30, 25, 30, 25)
        features_layout.setSpacing(12)

        features_title = StrongBodyLabel("✨ 主要特性", self)
        features_title.setFont(QFont("Microsoft YaHei", 14, QFont.Weight.Bold))
        features_layout.addWidget(features_title)

        features = [
            "• 均匀分割和智能波峰分割",
            "• 自动参数推荐",
            "• 批量处理（智能投票）",
            "• 实时预览",
            "• 步骤级撤回/重做",
            "• 调试模式支持"
        ]

        for feature in features:
            label = BodyLabel(feature, self)
            label.setStyleSheet("color: #505050; font-size: 13px; padding: 2px 0;")
            features_layout.addWidget(label)

        # 将右侧卡片加入水平布局
        cards_layout.addWidget(features_card)  # <<< 右边卡片

        # 将水平布局（包含两个卡片）加入到主垂直布局中
        layout.addLayout(cards_layout)

        # 底部弹簧
        layout.addStretch(1)

        # ===== 版本信息 =====
        version_label = BodyLabel("SplitGrid v3.0-alpha | Powered by PyQt6 + PyQt-Fluent-Widgets", self)
        version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        version_label.setStyleSheet("color: #909090; font-size: 11px;")
        layout.addWidget(version_label)

    def _select_dataset(self):
        """选择数据集目录"""
        from PyQt6.QtWidgets import QFileDialog

        directory = QFileDialog.getExistingDirectory(
            self,
            "选择图像目录",
            "",
            QFileDialog.Option.ShowDirsOnly
        )

        if directory:
            # 扫描图像
            image_extensions = ('.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif')
            image_files = sorted([f for f in os.listdir(directory) if f.lower().endswith(image_extensions)])

            if image_files:
                self._temp_files = image_files
                self._temp_img_path = directory

                # 启用下一步
                self.label_btn.setEnabled(True)
                self.start_btn.setEnabled(True)
                self.start_btn.setText("进入工作区 (仅图像)")

                self.status_label.setText(f"✓ 已检测 {len(image_files)} 张图像")
                self.status_label.setStyleSheet("color: #107C10;")

                # === 自动检测标注目录 ===
                self._auto_detect_labels(directory)
            else:
                self.status_label.setText("✗ 目录中未找到图像文件")
                self.status_label.setStyleSheet("color: #C42B1C;")

    def _auto_detect_labels(self, img_dir):
        """尝试自动检测标注目录"""
        # 策略1: 检查是否存在 'labels' 子目录
        sub_labels = os.path.join(img_dir, 'labels')
        # 策略2: 检查是否存在 'json' 子目录
        sub_json = os.path.join(img_dir, 'json')
        # 策略3: 检查当前目录下是否有 json 文件
        has_json_in_root = any(f.endswith('.json') for f in os.listdir(img_dir))

        detected_path = None

        if os.path.exists(sub_labels) and os.path.isdir(sub_labels):
            detected_path = sub_labels
        elif os.path.exists(sub_json) and os.path.isdir(sub_json):
            detected_path = sub_json
        elif has_json_in_root:
            detected_path = img_dir

        if detected_path:
            self._temp_label_path = detected_path
            self.status_label.setText(f"✓ 图像加载完毕\n✓ 已自动检测到标注文件")
            self.start_btn.setText("进入工作区 (图像+标注)")

    def _select_label_path(self):
        """手动选择标注目录"""
        from PyQt6.QtWidgets import QFileDialog
        directory = QFileDialog.getExistingDirectory(self, "选择标注目录", self._temp_img_path or "")

        if directory:
            self._temp_label_path = directory
            self.status_label.setText(f"✓ 标注目录已手动设置")
            self.start_btn.setText("进入工作区 (图像+标注)")

    def _on_start_clicked(self):
        """点击开始按钮，正式发射信号并跳转"""
        if self._temp_files and self._temp_img_path:
            # 1. 发送图像信号
            self.dataset_selected.emit(self._temp_files, self._temp_img_path)

            # 2. 如果有标注路径，发送标注信号
            if self._temp_label_path:
                self.label_path_selected.emit(self._temp_label_path)

            # 3. 跳转
            self.navigate_to_split.emit()