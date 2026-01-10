# ui/components/control_panel.py
from PyQt6.QtWidgets import QWidget, QVBoxLayout
from PyQt6.QtCore import pyqtSignal, Qt
from qfluentwidgets import (ScrollArea, CardWidget, PrimaryPushButton, PushButton,
                            SpinBox, DoubleSpinBox, Slider, SwitchButton, ComboBox,
                            SubtitleLabel, BodyLabel, InfoBar, InfoBarPosition)


class ControlPanel(ScrollArea):
    """右侧控制面板"""

    parameter_changed = pyqtSignal(str, object)
    recommend_requested = pyqtSignal()
    apply_split_requested = pyqtSignal()
    batch_analyze_requested = pyqtSignal()
    batch_apply_requested = pyqtSignal()
    undo_requested = pyqtSignal()
    redo_requested = pyqtSignal()
    debug_toggled = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setMinimumWidth(350)

        # 容器
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(15)

        # ===== 基础参数卡片 =====
        basic_card = self._create_basic_card()
        layout.addWidget(basic_card)

        # ===== 智能分析卡片 =====
        smart_card = self._create_smart_card()
        layout.addWidget(smart_card)

        # ===== 批量操作卡片 =====
        batch_card = self._create_batch_card()
        layout.addWidget(batch_card)

        # ===== 操作按钮 =====
        action_card = self._create_action_card()
        layout.addWidget(action_card)

        layout.addStretch()

        self.setWidget(container)

    def _create_basic_card(self) -> CardWidget:
        """基础参数卡片"""
        card = CardWidget()
        layout = QVBoxLayout(card)

        SubtitleLabel("基础分割参数", card).setParent(card)
        layout.addWidget(SubtitleLabel("基础分割参数"))

        # 行数
        self.rows_spin = SpinBox()
        self.rows_spin.setRange(1, 50)
        self.rows_spin.setValue(5)
        self.rows_spin.valueChanged.connect(lambda v: self.parameter_changed.emit('rows', v))
        layout.addWidget(BodyLabel("行数:"))
        layout.addWidget(self.rows_spin)

        # 列数
        self.cols_spin = SpinBox()
        self.cols_spin.setRange(1, 50)
        self.cols_spin.setValue(5)
        self.cols_spin.valueChanged.connect(lambda v: self.parameter_changed.emit('cols', v))
        layout.addWidget(BodyLabel("列数:"))
        layout.addWidget(self.cols_spin)

        # 间隙
        self.gap_spin = DoubleSpinBox()
        self.gap_spin.setRange(0, 20)
        self.gap_spin.setValue(5.0)
        self.gap_spin.setSingleStep(0.5)
        self.gap_spin.valueChanged.connect(lambda v: self.parameter_changed.emit('gap_percent', v))
        layout.addWidget(BodyLabel("间隙 (%):"))
        layout.addWidget(self.gap_spin)

        return card

    def _create_smart_card(self) -> CardWidget:
        """智能分析卡片"""
        card = CardWidget()
        layout = QVBoxLayout(card)

        layout.addWidget(SubtitleLabel("智能分析参数"))

        # 自动推荐开关
        self.auto_recommend_switch = SwitchButton()
        self.auto_recommend_switch.checkedChanged.connect(
            lambda checked: self.parameter_changed.emit('auto_recommend', checked)
        )
        layout.addWidget(BodyLabel("自动推荐参数:"))
        layout.addWidget(self.auto_recommend_switch)

        # 立即推荐按钮
        recommend_btn = PushButton("立即推荐")
        recommend_btn.clicked.connect(self.recommend_requested.emit)
        layout.addWidget(recommend_btn)

        # 分割模式
        self.mode_combo = ComboBox()
        self.mode_combo.addItems(["均匀分割", "智能分割"])
        self.mode_combo.currentTextChanged.connect(self._on_mode_changed)
        layout.addWidget(BodyLabel("分割模式:"))
        layout.addWidget(self.mode_combo)

        # 灵敏度（水平）
        layout.addWidget(BodyLabel("水平灵敏度:"))
        self.sensitivity_h_slider = Slider()
        self.sensitivity_h_slider.setOrientation(Qt.Orientation.Horizontal)
        self.sensitivity_h_slider.setRange(1, 100)
        self.sensitivity_h_slider.setValue(50)
        self.sensitivity_h_slider.valueChanged.connect(
            lambda v: self.parameter_changed.emit('sensitivity_h', v / 100)
        )
        layout.addWidget(self.sensitivity_h_slider)

        # 灵敏度（垂直）
        layout.addWidget(BodyLabel("垂直灵敏度:"))
        self.sensitivity_v_slider = Slider()
        self.sensitivity_v_slider.setOrientation(Qt.Orientation.Horizontal)
        self.sensitivity_v_slider.setRange(1, 100)
        self.sensitivity_v_slider.setValue(50)
        self.sensitivity_v_slider.valueChanged.connect(
            lambda v: self.parameter_changed.emit('sensitivity_v', v / 100)
        )
        layout.addWidget(self.sensitivity_v_slider)

        # 方向增强
        self.directional_switch = SwitchButton()
        self.directional_switch.checkedChanged.connect(
            lambda checked: self.parameter_changed.emit('enable_directional_enhancement', checked)
        )
        layout.addWidget(BodyLabel("启用方向增强:"))
        layout.addWidget(self.directional_switch)

        # 强制翻转
        self.invert_switch = SwitchButton()
        self.invert_switch.checkedChanged.connect(
            lambda checked: self.parameter_changed.emit('force_invert', checked)
        )
        layout.addWidget(BodyLabel("强制波形翻转:"))
        layout.addWidget(self.invert_switch)

        return card

    def _create_batch_card(self) -> CardWidget:
        """批量操作卡片"""
        card = CardWidget()
        layout = QVBoxLayout(card)

        layout.addWidget(SubtitleLabel("批量操作"))

        # 批量分析
        analyze_btn = PushButton("📊 批量分析")
        analyze_btn.clicked.connect(self.batch_analyze_requested.emit)
        layout.addWidget(analyze_btn)

        # 批量应用
        apply_btn = PushButton("✓ 确认应用")
        apply_btn.clicked.connect(self.batch_apply_requested.emit)
        layout.addWidget(apply_btn)

        return card

    def _create_action_card(self) -> CardWidget:
        """操作按钮卡片"""
        card = CardWidget()
        layout = QVBoxLayout(card)

        # 应用分割
        apply_btn = PrimaryPushButton("应用分割")
        apply_btn.clicked.connect(self.apply_split_requested.emit)
        layout.addWidget(apply_btn)

        # 撤销/重做
        self.undo_btn = PushButton("撤销 (Ctrl+Z)")
        self.undo_btn.clicked.connect(self.undo_requested.emit)
        self.undo_btn.setEnabled(False)
        layout.addWidget(self.undo_btn)

        self.redo_btn = PushButton("重做 (Ctrl+Y)")
        self.redo_btn.clicked.connect(self.redo_requested.emit)
        self.redo_btn.setEnabled(False)
        layout.addWidget(self.redo_btn)

        # 调试窗口
        self.debug_btn = PushButton("调试窗口")
        self.debug_btn.setCheckable(True)
        self.debug_btn.clicked.connect(lambda: self.debug_toggled.emit(self.debug_btn.isChecked()))
        layout.addWidget(self.debug_btn)

        return card

    def _on_mode_changed(self, text: str):
        """模式切换"""
        mode = "wave_based" if text == "智能分割" else "uniform"
        self.parameter_changed.emit('split_mode', mode)

    def update_parameters(self, params):
        """更新参数显示"""
        self.rows_spin.setValue(params.rows)
        self.cols_spin.setValue(params.cols)
        self.gap_spin.setValue(params.gap_percent)
        self.sensitivity_h_slider.setValue(int(params.sensitivity_h * 100))
        self.sensitivity_v_slider.setValue(int(params.sensitivity_v * 100))

    def set_undo_redo_enabled(self, undo: bool, redo: bool):
        """设置撤销/重做按钮状态"""
        self.undo_btn.setEnabled(undo)
        self.redo_btn.setEnabled(redo)
