# ui/components/control_panel.py
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QFrame
from PyQt6.QtCore import pyqtSignal, Qt, QPropertyAnimation, QEasingCurve
from qfluentwidgets import (ScrollArea, CardWidget, PrimaryPushButton, PushButton,
                            SpinBox, DoubleSpinBox, Slider, SwitchButton, ComboBox,
                            SubtitleLabel, BodyLabel, CaptionLabel, FluentIcon,
                            TransparentToolButton)

# ==================== 1. 防误触输入框 ====================
class SafeSpinBox(SpinBox):
    """只有在获得焦点时才响应滚轮的 SpinBox"""
    def wheelEvent(self, e):
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore() # 忽略事件，让它传递给父容器（滚动条）

class SafeDoubleSpinBox(DoubleSpinBox):
    """只有在获得焦点时才响应滚轮的 DoubleSpinBox"""
    def wheelEvent(self, e):
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore()

# ==================== 2. 可折叠卡片组件 ====================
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

    def add_widget(self, widget):
        """向内容区域添加控件"""
        self.content_layout.addWidget(widget)

    def add_layout(self, layout):
        """向内容区域添加布局"""
        self.content_layout.addLayout(layout)

    def toggle(self):
        """切换折叠状态"""
        self.expanded = not self.expanded
        self.toggle_btn.setIcon(FluentIcon.CARE_UP_SOLID if self.expanded else FluentIcon.CHEVRON_DOWN_MED)

        # 简单显隐（如果需要动画可以使用 QPropertyAnimation 控制 maximumHeight）
        self.content_widget.setVisible(self.expanded)

# ==================== 3. 主控制面板 ====================

class ControlPanel(ScrollArea):
    """右侧控制面板"""

    parameter_changed = pyqtSignal(str, object)
    recommend_requested = pyqtSignal()
    apply_split_requested = pyqtSignal()
    batch_analyze_requested = pyqtSignal()
    batch_apply_requested = pyqtSignal()
    batch_cancel_requested = pyqtSignal()
    # Undo/Redo/Debug 信号移除了，因为我们将它们移动到了主窗口顶部工具栏
    select_all_requested = pyqtSignal()
    clear_selection_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setMinimumWidth(100)
        self.setMaximumWidth(300)

        # 容器
        container = QWidget()
        container.setMinimumWidth(280)
        container.setMaximumWidth(300)
        layout = QVBoxLayout(container)
        layout.setSpacing(10) # 卡片间距

        # ===== 批量操作 (默认展开) =====
        layout.addWidget(self._create_batch_card())

        # ===== 分割模式 (默认展开) =====
        layout.addWidget(self._create_mode_card())

        # ===== 智能分析 (默认展开) =====
        layout.addWidget(self._create_smart_card())

        # ===== 基础参数 (默认展开) =====
        layout.addWidget(self._create_basic_card())

        # ===== 高级参数 (默认折叠) =====
        layout.addWidget(self._create_advanced_card())

        # ===== 底部操作按钮 (固定显示) =====
        layout.addWidget(self._create_action_area())

        layout.addStretch()

        self.setWidget(container)

    def _create_batch_card(self) -> CollapsibleCard:
        """批量操作卡片"""
        card = CollapsibleCard("批量操作", start_expanded=True)

        # 状态显示
        self.batch_status_label = BodyLabel("未选择区块")
        self.batch_status_label.setStyleSheet("color: #0078D4; font-weight: bold;")
        card.add_widget(self.batch_status_label)

        # 选择按钮组
        select_layout = QHBoxLayout()
        select_all_btn = PushButton("全选")
        select_all_btn.clicked.connect(self.select_all_requested.emit)
        select_layout.addWidget(select_all_btn)

        clear_btn = PushButton("清除")
        clear_btn.clicked.connect(self.clear_selection_requested.emit)
        select_layout.addWidget(clear_btn)
        card.add_layout(select_layout)

        # 模式与线程
        row_layout = QHBoxLayout()
        self.batch_mode_combo = ComboBox()
        self.batch_mode_combo.addItems(["智能投票", "统一参数"])
        row_layout.addWidget(self.batch_mode_combo, 2)

        self.max_workers_spin = SafeSpinBox()
        self.max_workers_spin.setRange(1, 16)
        self.max_workers_spin.setValue(4)
        self.max_workers_spin.setToolTip("并行线程数")
        row_layout.addWidget(self.max_workers_spin, 1)
        card.add_layout(row_layout)

        # 操作按钮
        btn_layout = QHBoxLayout()
        analyze_btn = PushButton(FluentIcon.PIE_SINGLE, "分析") # 使用图标简化文字
        analyze_btn.clicked.connect(self.batch_analyze_requested.emit)
        btn_layout.addWidget(analyze_btn)

        apply_btn = PushButton(FluentIcon.ACCEPT, "应用")
        apply_btn.clicked.connect(self.batch_apply_requested.emit)
        btn_layout.addWidget(apply_btn)

        cancel_btn = PushButton(FluentIcon.CLOSE, "取消")
        cancel_btn.clicked.connect(self.batch_cancel_requested.emit)
        btn_layout.addWidget(cancel_btn)
        card.add_layout(btn_layout)

        return card

    def _create_mode_card(self) -> CollapsibleCard:
        """分割模式卡片"""
        card = CollapsibleCard("分割配置", start_expanded=True)

        # 模式选择
        self.mode_combo = ComboBox()
        self.mode_combo.addItems(["均匀分割", "智能分割"])
        self.mode_combo.currentTextChanged.connect(self._on_mode_changed)
        card.add_widget(self.mode_combo)

        # 立即推荐按钮
        recommend_btn = PushButton("🔍 立即推荐参数")
        recommend_btn.clicked.connect(self.recommend_requested.emit)
        card.add_widget(recommend_btn)

        # 自动推荐开关
        auto_layout = QHBoxLayout()
        auto_layout.addWidget(BodyLabel("选择时自动推荐"))
        auto_layout.addStretch()
        self.auto_recommend_switch = SwitchButton()
        self.auto_recommend_switch.checkedChanged.connect(
            lambda c: self.parameter_changed.emit('auto_recommend', c)
        )
        auto_layout.addWidget(self.auto_recommend_switch)
        card.add_layout(auto_layout)

        return card

    def _create_basic_card(self) -> CollapsibleCard:
        """基础参数卡片"""
        card = CollapsibleCard("基础参数", start_expanded=True)

        # 行列 (一行显示节省空间)
        grid_layout = QHBoxLayout()

        row_item = QVBoxLayout()
        row_item.addWidget(CaptionLabel("行数"))
        self.rows_spin = SafeSpinBox()
        self.rows_spin.setRange(1, 50)
        self.rows_spin.setValue(5)
        self.rows_spin.valueChanged.connect(lambda v: self.parameter_changed.emit('rows', v))
        row_item.addWidget(self.rows_spin)
        grid_layout.addLayout(row_item)

        col_item = QVBoxLayout()
        col_item.addWidget(CaptionLabel("列数"))
        self.cols_spin = SafeSpinBox()
        self.cols_spin.setRange(1, 50)
        self.cols_spin.setValue(5)
        self.cols_spin.valueChanged.connect(lambda v: self.parameter_changed.emit('cols', v))
        col_item.addWidget(self.cols_spin)
        grid_layout.addLayout(col_item)

        card.add_layout(grid_layout)

        # 间隙
        layout_gap = QHBoxLayout()
        layout_gap.addWidget(BodyLabel("间隙 (%)"))
        self.gap_spin = SafeDoubleSpinBox()
        self.gap_spin.setRange(0, 20)
        self.gap_spin.setValue(5.0)
        self.gap_spin.setSingleStep(0.5)
        self.gap_spin.valueChanged.connect(lambda v: self.parameter_changed.emit('gap_percent', v))
        layout_gap.addWidget(self.gap_spin)
        card.add_layout(layout_gap)

        return card

    def _create_smart_card(self) -> CollapsibleCard:
        """智能分析卡片"""
        card = CollapsibleCard("智能识别微调", start_expanded=True)

        # 对比度
        contrast_layout = QHBoxLayout()
        contrast_layout.addWidget(BodyLabel("对比度增强"))
        self.contrast_spin = SafeDoubleSpinBox()
        self.contrast_spin.setRange(0.1, 3.0)
        self.contrast_spin.setValue(1.0)
        self.contrast_spin.setSingleStep(0.1)
        self.contrast_spin.valueChanged.connect(lambda v: self.parameter_changed.emit('contrast_factor', v))
        contrast_layout.addWidget(self.contrast_spin)
        card.add_layout(contrast_layout)

        # 灵敏度滑块
        card.add_widget(CaptionLabel("水平灵敏度"))
        h_layout = QHBoxLayout()
        self.sensitivity_h_slider = Slider(Qt.Orientation.Horizontal)
        self.sensitivity_h_slider.setRange(1, 100)
        self.sensitivity_h_slider.setValue(50)
        self.sensitivity_h_slider.valueChanged.connect(
            lambda v: self.parameter_changed.emit('sensitivity_h', v / 100)
        )
        h_layout.addWidget(self.sensitivity_h_slider)
        self.h_sens_label = CaptionLabel("0.50")
        self.h_sens_label.setFixedWidth(30)
        h_layout.addWidget(self.h_sens_label)
        self.sensitivity_h_slider.valueChanged.connect(lambda v: self.h_sens_label.setText(f"{v/100:.2f}"))
        card.add_layout(h_layout)

        card.add_widget(CaptionLabel("垂直灵敏度"))
        v_layout = QHBoxLayout()
        self.sensitivity_v_slider = Slider(Qt.Orientation.Horizontal)
        self.sensitivity_v_slider.setRange(1, 100)
        self.sensitivity_v_slider.setValue(50)
        self.sensitivity_v_slider.valueChanged.connect(
            lambda v: self.parameter_changed.emit('sensitivity_v', v / 100)
        )
        v_layout.addWidget(self.sensitivity_v_slider)
        self.v_sens_label = CaptionLabel("0.50")
        self.v_sens_label.setFixedWidth(30)
        v_layout.addWidget(self.v_sens_label)
        self.sensitivity_v_slider.valueChanged.connect(lambda v: self.v_sens_label.setText(f"{v/100:.2f}"))
        card.add_layout(v_layout)

        return card

    def _create_advanced_card(self) -> CollapsibleCard:
        # 默认折叠
        card = CollapsibleCard("高级参数", start_expanded=False)

        # 边界边距
        margin_layout = QHBoxLayout()
        margin_layout.addWidget(BodyLabel("边界边距 (px)"))
        self.border_margin_spin = SafeSpinBox()
        self.border_margin_spin.setRange(0, 100)
        self.border_margin_spin.setValue(10)
        self.border_margin_spin.valueChanged.connect(lambda v: self.parameter_changed.emit('border_margin', v))
        margin_layout.addWidget(self.border_margin_spin)
        card.add_layout(margin_layout)

        # 区块数量限制
        blocks_layout = QHBoxLayout()

        min_layout = QVBoxLayout()
        min_layout.addWidget(CaptionLabel("最少区块"))
        self.min_blocks_spin = SafeSpinBox()
        self.min_blocks_spin.setRange(1, 50)
        self.min_blocks_spin.setValue(2)
        self.min_blocks_spin.valueChanged.connect(lambda v: self.parameter_changed.emit('min_block_count', v))
        min_layout.addWidget(self.min_blocks_spin)
        blocks_layout.addLayout(min_layout)

        max_layout = QVBoxLayout()
        max_layout.addWidget(CaptionLabel("最多区块"))
        self.max_blocks_spin = SafeSpinBox()
        self.max_blocks_spin.setRange(2, 300)
        self.max_blocks_spin.setValue(100)
        self.max_blocks_spin.valueChanged.connect(lambda v: self.parameter_changed.emit('max_block_count', v))
        max_layout.addWidget(self.max_blocks_spin)
        blocks_layout.addLayout(max_layout)

        card.add_layout(blocks_layout)

        # 开关选项
        def add_switch(text, key, default=False):
            layout = QHBoxLayout()
            layout.addWidget(BodyLabel(text))
            layout.addStretch()
            sw = SwitchButton()
            sw.setChecked(default)
            sw.checkedChanged.connect(lambda c: self.parameter_changed.emit(key, c))
            layout.addWidget(sw)
            card.add_layout(layout)
            return sw

        self.directional_switch = add_switch("方向增强", 'enable_directional_enhancement')
        self.spacing_switch = add_switch("等间距先验", 'enable_equal_spacing_prior', True)
        self.invert_switch = add_switch("强制波形翻转", 'force_invert')

        # 线条粗细
        line_layout = QHBoxLayout()
        line_layout.addWidget(BodyLabel("线条粗细"))
        self.line_thickness_spin = SafeSpinBox()
        self.line_thickness_spin.setRange(1, 10)
        self.line_thickness_spin.setValue(2)
        self.line_thickness_spin.valueChanged.connect(lambda v: self.parameter_changed.emit('line_thickness', v))
        line_layout.addWidget(self.line_thickness_spin)
        card.add_layout(line_layout)

        return card

    def _create_action_area(self) -> QWidget:
        """操作按钮卡片"""
        container = QWidget()
        layout = QVBoxLayout(container)

        # 应用分割按钮 (大)
        apply_btn = PrimaryPushButton(FluentIcon.ACCEPT, "确认应用分割 (Enter)")
        apply_btn.clicked.connect(self.apply_split_requested.emit)
        apply_btn.setFixedHeight(40) # 加高一点
        layout.addWidget(apply_btn)

        return container

    def _on_mode_changed(self, text: str):
        """模式切换"""
        mode = "wave_based" if text == "智能分割" else "uniform"
        self.parameter_changed.emit('split_mode', mode)

    def update_parameters(self, params):
            """更新参数显示 (同步所有控件状态)"""
            # 批量屏蔽信号，防止在更新 UI 时触发不必要的逻辑回调
            widgets = [
                self.rows_spin, self.cols_spin, self.gap_spin,
                self.mode_combo, self.auto_recommend_switch,
                self.contrast_spin, self.sensitivity_h_slider, self.sensitivity_v_slider,
                self.border_margin_spin, self.min_blocks_spin, self.max_blocks_spin,
                self.directional_switch, self.spacing_switch, self.invert_switch,
                self.line_thickness_spin
            ]

            for w in widgets:
                w.blockSignals(True)

            try:
                # === 1. 基础参数 ===
                self.rows_spin.setValue(params.rows)
                self.cols_spin.setValue(params.cols)
                self.gap_spin.setValue(params.gap_percent)

                # === 2. 模式选择 (修正面板显示不对的问题) ===
                # 将内部的英文 key 转换为 ComboBox 的中文显示
                target_mode_text = "智能分割" if params.split_mode == "wave_based" else "均匀分割"
                self.mode_combo.setCurrentText(target_mode_text)

                self.auto_recommend_switch.setChecked(params.auto_recommend)

                # === 3. 智能分析参数 ===
                self.contrast_spin.setValue(params.contrast_factor)
                self.sensitivity_h_slider.setValue(int(params.sensitivity_h * 100))
                self.sensitivity_v_slider.setValue(int(params.sensitivity_v * 100))
                # 同时更新滑块旁边的数字标签
                self.h_sens_label.setText(f"{params.sensitivity_h:.2f}")
                self.v_sens_label.setText(f"{params.sensitivity_v:.2f}")

                # === 4. 高级参数 ===
                self.border_margin_spin.setValue(params.border_margin)
                self.min_blocks_spin.setValue(params.min_block_count)
                self.max_blocks_spin.setValue(params.max_block_count)

                self.directional_switch.setChecked(params.enable_directional_enhancement)
                self.spacing_switch.setChecked(params.enable_equal_spacing_prior)
                self.invert_switch.setChecked(params.force_invert)

                self.line_thickness_spin.setValue(params.line_thickness)

            finally:
                # 恢复信号连接
                for w in widgets:
                    w.blockSignals(False)

    def update_batch_status(self, text: str):
        """更新批量状态显示"""
        self.batch_status_label.setText(text)
