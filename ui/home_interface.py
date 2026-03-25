# ui/home_interface.py
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QGraphicsOpacityEffect, QLabel, QFrame
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QPointF, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush, QFont
from qfluentwidgets import (PushButton, FluentIcon, TitleLabel, SubtitleLabel,
                            BodyLabel, CardWidget, StrongBodyLabel, PrimaryPushButton,
                            isDarkTheme, IconWidget)
import random
import math
import os

# ==================== 动效组件：悬浮卡片 ====================
class HoverCard(CardWidget):
    """
    带有悬浮动效的卡片
    鼠标悬停时：轻微上浮 + 阴影增强 + 边框高亮
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)

        # 调整：深色模式下稍微提亮卡片背景，增加层次感
        if isDarkTheme():
            self.default_style = """
                HoverCard {
                    background-color: rgba(45, 45, 48, 0.95);
                    border: 1px solid rgba(255, 255, 255, 0.08);
                    border-radius: 12px;
                }
            """
            self.hover_style = """
                HoverCard {
                    background-color: rgba(55, 55, 58, 1);
                    border: 1px solid rgba(255, 255, 255, 0.2);
                    border-radius: 12px;
                }
            """
        else:
            self.default_style = """
                HoverCard {
                    background-color: rgba(255, 255, 255, 0.6);
                    border: 1px solid rgba(0, 0, 0, 0.05);
                    border-radius: 12px;
                }
            """
            self.hover_style = """
                HoverCard {
                    background-color: rgba(255, 255, 255, 0.9);
                    border: 1px solid rgba(0, 0, 0, 0.1);
                    border-radius: 12px;
                }
            """

        self.setStyleSheet(self.default_style)

        # 动画：位移 (模拟上浮)
        # 注意：直接移动 Widget 会导致布局抖动，我们通过 GraphicsEffect 或者 Padding 来模拟，
        # 这里为了简单且高性能，我们只做背景色的渐变和边框变化，配合 paintEvent 的偏移绘制会比较复杂。
        # 既然是 Fluent 风格，我们用透明度动画做一个简单的 "光感" 增强。

    def enterEvent(self, event):
        self.setStyleSheet(self.hover_style)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setStyleSheet(self.default_style)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        super().leaveEvent(event)

# ==================== 视觉组件：装饰性标签 ====================
class DecoLabel(QLabel):
    """用于显示装饰性英文的小标签"""
    def __init__(self, text, parent=None, size=10, opacity=0.5, letter_spacing=1.5, bold=True):
        super().__init__(text, parent)
        # 使用 Monospace 字体或 Segoe UI，宽字间距，全大写
        font = QFont("Segoe UI", size)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, letter_spacing)
        font.setBold(bold)
        self.setFont(font)

        # 明确深浅模式的颜色
        # 深色模式用白色(255)，浅色模式用深灰(30)
        if isDarkTheme():
            base_color = "255, 255, 255"
        else:
            base_color = "30, 30, 30"
        self.setStyleSheet(f"color: rgba({base_color}, {opacity});")

# ==================== 视觉组件：粒子背景 ====================
class Particle:
    def __init__(self, w, h):
        self.x = random.uniform(0, w)
        self.y = random.uniform(0, h)
        # 极慢的速度，营造"静谧"感
        self.vx = random.uniform(-0.3, 0.3)
        self.vy = random.uniform(-0.3, 0.3)
        self.size = random.uniform(1.5, 3.5)
        # 初始透明度
        self.alpha = random.uniform(50, 150)

    def move(self, w, h):
        self.x += self.vx
        self.y += self.vy

        # 边界反弹
        if self.x < 0 or self.x > w: self.vx *= -1
        if self.y < 0 or self.y > h: self.vy *= -1

class HomeInterface(QWidget):
    """主页界面 - 欢迎页面和快速开始"""

    dataset_selected = pyqtSignal(list, str)  # file_list, dataset_path
    label_path_selected = pyqtSignal(str)  # label_path
    navigate_to_split = pyqtSignal()  # 跳转到分割标注页

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("homeInterface")

        # 临时数据
        self._temp_files = []
        self._temp_img_path = None
        self._temp_label_path = None

        # ===== 1. 背景粒子系统初始化 =====
        self.particles = []
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_particles)
        self.timer.start(30)  # 30ms 刷新率 (约30fps)

        # 延迟初始化粒子（等待窗口尺寸确定）
        QTimer.singleShot(100, self.init_particles)

        # ===== 2. UI 初始化 =====
        self._init_ui()

        # ===== 3. 入场动画 =====
        self._start_entrance_animation()

    def init_particles(self):
        """初始化粒子"""
        self.particles.clear()
        count = 60 # 粒子数量，太多会卡
        for _ in range(count):
            self.particles.append(Particle(self.width(), self.height()))

    def update_particles(self):
        """更新粒子位置并重绘"""
        w, h = self.width(), self.height()
        for p in self.particles:
            p.move(w, h)
        self.update()  # 触发 paintEvent

    def paintEvent(self, event):
        """绘制背景和粒子"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 1. 绘制极淡的渐变背景 (营造氛围)
        # 深色模式用深蓝灰，浅色模式用灰白
        is_dark = isDarkTheme()
        if is_dark:
            # 调整：背景提亮，不再是死黑 (20,20,24 -> 32,32,36)
            bg_color = QColor(32, 32, 36)
            particle_color = QColor(255, 255, 255)
            line_color = QColor(255, 255, 255)
        else:
            # 调整：浅色背景保持清爽
            bg_color = QColor(245, 245, 249)
            particle_color = QColor(60, 60, 60)
            line_color = QColor(100, 100, 100)

        painter.fillRect(self.rect(), bg_color)

        # 2. 绘制粒子
        for p in self.particles:
            # 绘制点
            color = QColor(particle_color)
            color.setAlpha(int(p.alpha * 0.3)) # 非常淡
            painter.setBrush(QBrush(color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(p.x, p.y), p.size, p.size)

            # 绘制连线 (当距离小于阈值时)
            for p2 in self.particles:
                if p == p2: continue
                dist = math.hypot(p.x - p2.x, p.y - p2.y)
                if dist < 120: # 连线阈值
                    # 距离越近线越明显，但整体要淡
                    alpha = int((1 - dist / 120) * 40) # 最大透明度40
                    l_color = QColor(line_color)
                    l_color.setAlpha(alpha)
                    pen = QPen(l_color, 1)
                    painter.setPen(pen)
                    painter.drawLine(QPointF(p.x, p.y), QPointF(p2.x, p2.y))

    def _init_ui(self):
        """初始化UI布局"""
        # 主布局
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        # 内容容器 (为了方便做整体动画)
        self.content_widget = QWidget(self)
        self.content_widget.setStyleSheet("background: transparent;") # 透明背景，让 paintEvent 显示出来

        # 增加顶部边距，让标题更透气
        content_layout = QVBoxLayout(self.content_widget)
        content_layout.setContentsMargins(120, 100, 120, 80)
        content_layout.setSpacing(50)

        # ===== 顶部：标题区域 =====
        title_container = QWidget()
        title_layout = QVBoxLayout(title_container)
        title_layout.setSpacing(15) # 标题和副标题的间距

        # 1.  主标题
        title = TitleLabel("SplitGrid", self)
        # 调整：字体稍微调大，增加一点权重
        title.setFont(QFont("Segoe UI", 56, QFont.Weight.Bold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # 3. 副标题
        subtitle_container = QWidget()
        subtitle_layout = QHBoxLayout(subtitle_container)
        subtitle_layout.setContentsMargins(0,0,0,0)
        subtitle_layout.setSpacing(10)

        # 中文
        sub_cn = BodyLabel("智能阵列视觉分割与标注系统", self)
        # 英文
        sub_en = BodyLabel("|  Intelligent Array Visual Splitting System", self)

        # 样式微调
        text_color = "rgba(255,255,255,0.9)" if isDarkTheme() else "rgba(0,0,0,0.8)"
        sub_style = f"font-size: 20px; font-weight: 400; color: {text_color};"
        sub_cn.setStyleSheet(sub_style)
        sub_en.setStyleSheet(f"font-size: 18px; font-weight: 300; color: rgba(255,255,255,0.5);" if isDarkTheme() else "font-size: 18px; font-weight: 300; color: rgba(0,0,0,0.5);")

        subtitle_layout.addStretch()
        subtitle_layout.addWidget(sub_cn)
        subtitle_layout.addWidget(sub_en)
        subtitle_layout.addStretch()

        title_layout.addWidget(title)
        title_layout.addWidget(subtitle_container)

        content_layout.addStretch(1)
        content_layout.addWidget(title_container)
        content_layout.addSpacing(30)

        # ===== 中间：功能卡片区域 (双卡并列) =====
        cards_layout = QHBoxLayout()
        cards_layout.setSpacing(40)

        # ----- 卡片 1: 快速开始 (Interactive HoverCard) -----
        self.start_card = HoverCard(self)
        start_layout = QVBoxLayout(self.start_card)
        start_layout.setContentsMargins(35, 30, 35, 30)
        start_layout.setSpacing(20)

        # 头部：图标 + 双语标题
        start_header = QHBoxLayout()
        # 使用 IconWidget 替代 PushButton，解决方框乱码问题
        icon_rocket = IconWidget(FluentIcon.AIRPLANE, self)
        icon_rocket.setFixedSize(32, 32) # 图标稍大

        header_text_layout = QVBoxLayout()
        header_text_layout.setSpacing(2)
        header_text_layout.addWidget(DecoLabel("QUICK ACCESS", self, 10, 0.5)) # 英文小标
        header_text_layout.addWidget(StrongBodyLabel("开始新的任务", self))     # 中文主标

        start_header.addWidget(icon_rocket)
        start_header.addSpacing(15)
        start_header.addLayout(header_text_layout)
        start_header.addStretch()
        start_layout.addLayout(start_header)

        # 分割线
        line1 = QFrame()
        line1.setFrameShape(QFrame.Shape.HLine)
        line1.setFixedHeight(1)
        line_color = "rgba(255,255,255,0.1)" if isDarkTheme() else "rgba(0,0,0,0.1)"
        line1.setStyleSheet(f"background-color: {line_color}; border: none;")
        start_layout.addWidget(line1)

        # 步骤列表 (带英文装饰)
        steps = [
            ("STEP 01", "导入数据集"),
            ("STEP 02", "自动检测 / 关联标注"),
            ("STEP 03", "进入工作区")
        ]

        for step_en, step_cn in steps:
            row = QHBoxLayout()
            lbl_en = DecoLabel(step_en, self, 10, 0.5, bold=True)
            lbl_en.setFixedWidth(60)
            lbl_cn = BodyLabel(step_cn, self)
            row.addWidget(lbl_en)
            row.addWidget(lbl_cn)
            row.addStretch()
            start_layout.addLayout(row)

        start_layout.addStretch() # 把按钮顶到底部

        # 按钮组
        btn_layout = QHBoxLayout()
        self.dataset_btn = PushButton(FluentIcon.FOLDER_ADD, "选择图像", self)
        self.dataset_btn.clicked.connect(self._select_dataset)

        self.label_btn = PushButton(FluentIcon.TAG, "关联标注", self)
        self.label_btn.setEnabled(False)
        self.label_btn.clicked.connect(self._select_label_path)

        btn_layout.addWidget(self.dataset_btn)
        btn_layout.addWidget(self.label_btn)
        start_layout.addLayout(btn_layout)

        self.status_label = BodyLabel("WAITING FOR DATA...", self)
        self.status_label.setStyleSheet("color: rgba(128,128,128,0.5); font-size: 10px; font-family: Consolas;")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        start_layout.addWidget(self.status_label)

        self.start_btn = PrimaryPushButton(FluentIcon.PLAY, "启动工作区", self)
        self.start_btn.setFixedHeight(42)
        self.start_btn.setEnabled(False)
        self.start_btn.clicked.connect(self._on_start_clicked)
        # 增加阴影效果
        # self.start_btn.setGraphicsEffect(...) # FluentWidgets 按钮自带效果，这里不画蛇添足
        start_layout.addWidget(self.start_btn)

        cards_layout.addWidget(self.start_card, 2) # 比例 2

        # ----- 卡片 2: 系统特性 (Interactive HoverCard) -----
        self.feature_card = HoverCard(self)
        feat_layout = QVBoxLayout(self.feature_card)
        feat_layout.setContentsMargins(35, 30, 35, 30)
        feat_layout.setSpacing(20)

        # 头部
        feat_header = QHBoxLayout()
        # 使用 IconWidget，TILES 图标更像阵列
        icon_grid = IconWidget(FluentIcon.TILES, self)
        icon_grid.setFixedSize(36, 36)

        feat_text_layout = QVBoxLayout()
        feat_text_layout.setSpacing(2)
        feat_text_layout.addWidget(DecoLabel("CAPABILITIES", self, 10, 0.5))
        feat_text_layout.addWidget(StrongBodyLabel("核心能力", self))

        feat_header.addWidget(icon_grid)
        feat_header.addSpacing(15)
        feat_header.addLayout(feat_text_layout)
        feat_header.addStretch()
        feat_layout.addLayout(feat_header)

        line2 = QFrame()
        line2.setFrameShape(QFrame.Shape.HLine)
        line2.setFixedHeight(1)
        line2.setStyleSheet(f"background-color: {line_color}; border: none;")
        feat_layout.addWidget(line2)

        # 特性列表 (中英混排)
        # 这样可以将特性分成两列，填满右侧空间
        grid_features = QGridLayout()
        grid_features.setHorizontalSpacing(30)
        grid_features.setVerticalSpacing(25)
        features = [
            ("SMART SPLIT", "智能波峰分割", "自适应算法，告别手动划线"),
            ("AUTO PARAMS", "自动参数推荐", "基于图像内容的最佳参数"),
            ("BATCH ENGINE", "批量处理引擎", "一键应用，智能投票修正"),
            ("REAL-TIME UI", "实时交互预览", "所见即所得的极速体验"),
            ("DEBUG MODE", "调试模式", "算法可视化，精准调优"),
            ("HISTORY LOG", "全栈撤销重做", "操作无忧，支持多级回滚")
        ]

        for i, (en_tag, cn_title, cn_desc) in enumerate(features):
            # 容器
            item_widget = QWidget()
            item_layout = QVBoxLayout(item_widget) # 垂直排列：上英文，下中文
            item_layout.setContentsMargins(0,0,0,0)
            item_layout.setSpacing(4)

            # 英文标签 (不再切断，稍微加宽或自适应)
            tag_label = DecoLabel(en_tag, self, 9, 0.4)
            # tag_label.setFixedWidth(100) # 取消固定宽度，让它自然显示

            # 中文标题
            t_color = "#e0e0e0" if isDarkTheme() else "#333333"
            t = BodyLabel(cn_title, self)
            t.setStyleSheet(f"font-weight: 600; font-size: 15px; color: {t_color};")

            # 描述
            d = BodyLabel(cn_desc, self)
            d.setStyleSheet("color: rgba(128,128,128,0.7); font-size: 11px;")

            item_layout.addWidget(tag_label) # 英文在最上
            item_layout.addWidget(t)
            item_layout.addWidget(d)
            item_layout.addStretch()

            # 计算行列 (2列)
            row = i // 2
            col = i % 2
            grid_features.addWidget(item_widget, row, col)

        feat_layout.addLayout(grid_features)
        feat_layout.addStretch() # 底部对齐

        cards_layout.addWidget(self.feature_card, 3) # 比例 3，让右边稍微宽一点

        content_layout.addLayout(cards_layout)
        content_layout.addStretch(2)

        # ===== 底部版权 =====
        footer = BodyLabel("Designed for High-Precision Array Annotation | v1.0.0 Release", self)
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer.setStyleSheet("color: rgba(128, 128, 128, 0.4); font-size: 11px; margin-bottom: 10px;")
        content_layout.addWidget(footer)

        main_layout.addWidget(self.content_widget)

    def _start_entrance_animation(self):
        """执行入场动画：内容整体上浮淡入"""
        # 1. 透明度动画
        self.opacity_effect = QGraphicsOpacityEffect(self.content_widget)
        self.content_widget.setGraphicsEffect(self.opacity_effect)

        self.fade_anim = QPropertyAnimation(self.opacity_effect, b"opacity")
        self.fade_anim.setDuration(1000)
        self.fade_anim.setStartValue(0.0)
        self.fade_anim.setEndValue(1.0)
        self.fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade_anim.start()

    def _select_dataset(self):
        """选择数据集目录"""
        from PyQt6.QtWidgets import QFileDialog
        directory = QFileDialog.getExistingDirectory(self, "选择图像目录", "")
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
                self.start_btn.setText(f"启动工作区 ({len(image_files)})")

                # 状态颜色深浅模式适配
                success_color = "#107C10" if not isDarkTheme() else "#4CC158"
                self.status_label.setText(f"[SUCCESS] {len(image_files)} IMAGES LOADED. READY TO PROCEED.")
                self.status_label.setStyleSheet(f"color: {success_color}; font-family: Consolas; font-size: 11px;")

                self._auto_detect_labels(directory)
            else:
                err_color = "#C42B1C" if not isDarkTheme() else "#FF6666"
                self.status_label.setText("[ERROR] NO VALID IMAGES FOUND IN DIRECTORY.")
                self.status_label.setStyleSheet(f"color: {err_color}; font-family: Consolas; font-size: 11px;")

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
            self.status_label.setText(self.status_label.text() + " [AUTO-LINK: LABELS FOUND]")

    def _select_label_path(self):
        """手动选择标注目录"""
        from PyQt6.QtWidgets import QFileDialog
        directory = QFileDialog.getExistingDirectory(self, "选择标注目录", self._temp_img_path or "")

        if directory:
            self._temp_label_path = directory
            self.status_label.setText(self.status_label.text() + " [MANUAL-LINK: LABELS SET]")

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
