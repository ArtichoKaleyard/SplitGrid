# ui/main_window.py
from PyQt6.QtWidgets import QWidget, QFrame, QMainWindow, QVBoxLayout, QSplitter, QStatusBar, QLabel, QHBoxLayout
from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QKeySequence, QShortcut, QAction
from qfluentwidgets import (FluentWindow, NavigationItemPosition, FluentIcon,
                            TransparentPushButton, setTheme, Theme, isDarkTheme, MessageBox,
                            TransparentToolButton, RoundMenu,  CommandBar, Action, ToolButton, ToggleToolButton)
import numpy as np
import cv2
from typing import Optional, List

from utils.file_manager import FileManager
from data.app_state import AppState
from data.label_manager import LabelManager
from core.wave_analyzer import WaveAnalyzer
from core.polygon_splitter import PolygonSplitter
from core.batch_splitter import BatchSplitter
from ui.components.canvas_view import CanvasView
from ui.components.control_panel import ControlPanel
from ui.components.file_panel import FilePanel
from ui.components.debug_panel import DebugPanel


class MainWindow(FluentWindow):
    """主窗口 - 现代化 Fluent Design"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("阵列分割标注工具 - Fluent Edition")
        self.resize(1600, 900)

        # ==================== 初始化核心组件 ====================
        self.state = AppState()
        self.label_manager = LabelManager()
        self.file_manager = FileManager()

        # 核心算法
        self.wave_analyzer = WaveAnalyzer()
        self.polygon_splitter = PolygonSplitter()
        self.batch_splitter = BatchSplitter(self.wave_analyzer, self.polygon_splitter)

        # 图像文件列表
        self.image_files: List[str] = []
        self.current_image_idx: int = 0

        # ==================== 初始化 UI 组件 ====================
        self._init_navigation()
        self._init_main_interface()
        self._init_debug_window()
        self._init_toolbar()
        self._init_status_bar()
        self._init_shortcuts()
        self._connect_signals()

        # 设置主题
        setTheme(Theme.AUTO)

    def _init_navigation(self):
        """初始化导航栏（左侧）"""
        # 主页
        self.homeInterface = QWidget()
        self.homeInterface.setObjectName("homeInterface")
        self.addSubInterface(
            self.homeInterface,
            FluentIcon.HOME,
            '主页',
            NavigationItemPosition.TOP
        )

        # 设置页
        self.settingInterface = QWidget()
        self.settingInterface.setObjectName("settingInterface")
        self.addSubInterface(
            self.settingInterface,
            FluentIcon.SETTING,
            '设置',
            NavigationItemPosition.BOTTOM
        )

    def _init_main_interface(self):
        """初始化主界面布局"""
        # 主容器（水平分割）
        main_splitter = QSplitter(Qt.Orientation.Horizontal)

        # ===== 左侧：文件面板 =====
        self.file_panel = FilePanel(self)
        main_splitter.addWidget(self.file_panel)

        # ===== 中央：画布视图 =====
        self.canvas_view = CanvasView(self)
        main_splitter.addWidget(self.canvas_view)

        # ===== 右侧：控制面板 =====
        self.control_panel = ControlPanel(self)
        main_splitter.addWidget(self.control_panel)

        # 设置分割比例 (1:4:2)
        main_splitter.setStretchFactor(0, 1)
        main_splitter.setStretchFactor(1, 4)
        main_splitter.setStretchFactor(2, 2)

        # 添加到主页
        layout = QVBoxLayout(self.homeInterface)
        layout.addWidget(main_splitter)
        layout.setContentsMargins(0, 0, 0, 0)

    def _init_debug_window(self):
        """初始化调试窗口（独立窗口）"""
        self.debug_panel = DebugPanel()
        self.debug_panel.setWindowTitle("波形分析调试")
        self.debug_panel.resize(1400, 900)
        self.debug_panel.hide()

        # 连接调试回调
        self.wave_analyzer.set_debug_mode(True, self.debug_panel.update_display)

    def _init_toolbar(self):
        """初始化工具栏（使用 Fluent 风格的菜单按钮）"""
        # 创建工具栏容器
        toolbar_container = QWidget()
        toolbar_container.setMaximumHeight(40)  # 限制最大高度
        toolbar_container.setStyleSheet("background-color: transparent;")

        toolbar_layout = QHBoxLayout(toolbar_container)
        toolbar_layout.setContentsMargins(10, 5, 10, 5)
        toolbar_layout.setSpacing(5)

        # ===== 左侧：常用菜单 =====

        # 文件
        file_btn = TransparentPushButton(FluentIcon.FOLDER, "文件", self)
        file_menu = RoundMenu(parent=self)
        file_menu.addAction(Action(FluentIcon.FOLDER_ADD, "选择图像目录", triggered=self.file_panel._select_dataset, shortcut="Ctrl+O"))
        file_menu.addAction(Action(FluentIcon.TAG, "选择标注目录", triggered=self.file_panel._select_label_path))
        file_menu.addSeparator()
        file_menu.addAction(Action(FluentIcon.SAVE, "保存标注", triggered=self.save_current_labels, shortcut="Ctrl+S"))
        file_btn.clicked.connect(lambda: file_menu.exec(file_btn.mapToGlobal(file_btn.rect().bottomLeft())))
        toolbar_layout.addWidget(file_btn)

        # 视图
        view_btn = TransparentPushButton(FluentIcon.VIEW, "视图", self)
        view_menu = RoundMenu(parent=self)
        view_menu.addAction(Action(FluentIcon.ZOOM, "重置缩放", triggered=self.canvas_view.resetTransform, shortcut="R"))
        view_menu.addAction(Action(FluentIcon.COMMAND_PROMPT, "快捷键列表", triggered=self._show_shortcuts_help))
        view_btn.clicked.connect(lambda: view_menu.exec(view_btn.mapToGlobal(view_btn.rect().bottomLeft())))
        toolbar_layout.addWidget(view_btn)

        # ===== 中间占位 =====
        toolbar_layout.addStretch(1)

        # ===== 右侧：高频功能区 =====

        # 1. 撤销
        self.undo_action_btn = TransparentToolButton(FluentIcon.ROTATE, self)
        self.undo_action_btn.setToolTip("撤销 (Ctrl+Z)")
        self.undo_action_btn.clicked.connect(self.undo_action)
        self.undo_action_btn.setEnabled(False) # 初始禁用
        toolbar_layout.addWidget(self.undo_action_btn)

        # 2. 重做
        self.redo_action_btn = TransparentToolButton(FluentIcon.SYNC, self)
        self.redo_action_btn.setToolTip("重做 (Ctrl+Y)")
        self.redo_action_btn.clicked.connect(self.redo_action)
        self.redo_action_btn.setEnabled(False) # 初始禁用
        toolbar_layout.addWidget(self.redo_action_btn)

        # 分隔线
        line = QFrame()
        line.setFrameShape(QFrame.Shape.VLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        line.setFixedHeight(16)
        line.setStyleSheet("color: #ccc;")
        toolbar_layout.addWidget(line)

        # 3. 调试模式开关
        self.debug_btn = ToggleToolButton(FluentIcon.CODE, self)
        self.debug_btn.setToolTip("显示调试窗口 (D)")
        self.debug_btn.clicked.connect(lambda: self.toggle_debug_window(self.debug_btn.isChecked()))
        toolbar_layout.addWidget(self.debug_btn)

        # 4. 关于
        help_btn = TransparentToolButton(FluentIcon.HELP, self)
        help_btn.setToolTip("关于")
        help_btn.clicked.connect(self._show_about)
        toolbar_layout.addWidget(help_btn)

        # 添加到布局
        main_layout = self.homeInterface.layout()
        if main_layout:
            main_layout.insertWidget(0, toolbar_container)

    def _init_status_bar(self):
        """初始化状态栏"""
        # FluentWindow 使用自定义状态栏，在主界面底部添加状态标签
        status_container = QWidget()
        status_container.setMaximumHeight(30)  # 限制最大高度
        status_layout = QHBoxLayout(status_container)
        status_layout.setContentsMargins(15, 3, 15, 3)  # 减小边距
        status_layout.setSpacing(20)

        # 状态标签
        self.status_label = QLabel("就绪")
        self.status_label.setStyleSheet("color: #606060; font-size: 12px;")

        # 参数信息
        self.params_label = QLabel("参数: 默认")
        self.params_label.setStyleSheet("color: #606060; font-size: 12px;")

        # 文件信息
        self.file_info_label = QLabel("未加载文件")
        self.file_info_label.setStyleSheet("color: #606060; font-size: 11px;")
        status_layout.addWidget(self.file_info_label)

        # 添加到主页底部
        main_layout = self.homeInterface.layout()
        if main_layout:
            main_layout.addWidget(status_container)

    def _init_shortcuts(self):
        """初始化快捷键"""
        # 导航快捷键
        QShortcut(QKeySequence(Qt.Key.Key_Left), self, lambda: self.file_panel.prev_image_requested.emit())
        QShortcut(QKeySequence(Qt.Key.Key_Right), self, lambda: self.file_panel.next_image_requested.emit())

        # 文件操作快捷键
        QShortcut(QKeySequence("Ctrl+O"), self, self.file_panel._select_dataset)
        QShortcut(QKeySequence("Ctrl+S"), self, self.save_current_labels)
        QShortcut(QKeySequence("Ctrl+Q"), self, self.close)

        # 编辑操作快捷键
        QShortcut(QKeySequence("Ctrl+Z"), self, self.undo_action)
        QShortcut(QKeySequence("Ctrl+Y"), self, self.redo_action)
        QShortcut(QKeySequence("Return"), self, self.apply_split)

        # 选择快捷键
        QShortcut(QKeySequence("Ctrl+A"), self, self.control_panel.select_all_requested.emit)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.control_panel.clear_selection_requested.emit)

        # 视图快捷键
        QShortcut(QKeySequence("R"), self, self.canvas_view.resetTransform)

        # 调试快捷键
        QShortcut(QKeySequence("D"), self, lambda: self.toggle_debug_window(not self.debug_panel.isVisible()))

    def _connect_signals(self):
        """连接所有信号槽"""
        # ===== 状态信号 =====
        self.state.image_changed.connect(self.on_image_changed)
        self.state.labels_changed.connect(self.on_labels_changed)
        self.state.parameters_changed.connect(self.on_parameters_changed)
        self.state.selection_changed.connect(self.on_selection_changed)
        self.state.history.history_changed.connect(self.on_history_changed)

        # ===== 文件面板信号 =====
        self.file_panel.file_selected.connect(self.load_image_by_index)
        self.file_panel.dataset_loaded.connect(self.on_dataset_loaded)
        self.file_panel.label_path_set.connect(self.on_label_path_set)
        self.file_panel.prev_image_requested.connect(self._prev_image)
        self.file_panel.next_image_requested.connect(self._next_image)

        # ===== 画布信号 =====
        self.canvas_view.polygon_clicked.connect(self.on_polygon_clicked)
        self.canvas_view.batch_selection_changed.connect(self.on_batch_selection_changed)

        # ===== 控制面板信号 =====
        self.control_panel.parameter_changed.connect(self.on_control_parameter_changed)
        self.control_panel.recommend_requested.connect(self.recommend_parameters)
        self.control_panel.apply_split_requested.connect(self.apply_split)
        self.control_panel.batch_analyze_requested.connect(self.batch_analyze)
        self.control_panel.batch_apply_requested.connect(self.apply_batch_split)
        self.control_panel.batch_cancel_requested.connect(self._cancel_batch_operation)
        self.control_panel.select_all_requested.connect(self._select_all_polygons)
        self.control_panel.clear_selection_requested.connect(self._clear_selection)

        # ===== 调试面板信号 =====
        self.debug_panel.threshold_clicked.connect(self.on_debug_threshold_set)

    # ==================== 槽函数：状态响应 ====================

    def on_image_changed(self, image: np.ndarray):
        """图像变化时更新画布"""
        self.canvas_view.set_image(image)

    def on_labels_changed(self, labels: dict):
        """标注变化时更新画布"""
        self.canvas_view.set_labels(labels)

    def on_parameters_changed(self, params):
        """参数变化时更新控制面板和预览"""
        self.control_panel.update_parameters(params)
        self.update_preview()
        self._update_status_bar()

    def on_selection_changed(self, idx: int):
        """选择变化时"""
        self.canvas_view.set_selected_polygon(idx)

        if idx != -1 and self.state.parameters.auto_recommend:
            self.recommend_parameters()
        else:
            self.update_preview()

    def on_history_changed(self, can_undo: bool, can_redo: bool):
        """历史状态变化时更新按钮"""
        # 现在直接更新 MainWindow 上的按钮，不再调用 ControlPanel
        self.undo_action_btn.setEnabled(can_undo)
        self.redo_action_btn.setEnabled(can_redo)

    # ==================== 槽函数：文件操作 ====================

    def on_dataset_loaded(self, file_list: List[str], dataset_path: str):
        """数据集加载完成"""
        self.image_files = file_list
        self.dataset_path = dataset_path
        self.file_manager.set_dataset_path(dataset_path)

        if self.image_files:
            self.current_image_idx = 0
            self.load_current_image()

    def on_label_path_set(self, label_path: str):
        """标注路径设置完成"""
        self.label_manager.set_label_path(label_path)

        if self.image_files:
            self.load_current_labels()

    def load_image_by_index(self, idx: int):
        """按索引加载图像"""
        if 0 <= idx < len(self.image_files):
            self.current_image_idx = idx
            self.load_current_image()

    def _prev_image(self):
        """上一张图像"""
        if self.current_image_idx > 0:
            self.current_image_idx -= 1
            self.load_current_image()

    def _next_image(self):
        """下一张图像"""
        if self.current_image_idx < len(self.image_files) - 1:
            self.current_image_idx += 1
            self.load_current_image()

    def load_current_image(self):
        """加载当前图像"""
        if not self.image_files:
            return

        filename = self.image_files[self.current_image_idx]
        image = self.file_manager.load_image(filename)

        if image is None:
            self.status_label.setText(f"无法加载图像: {filename}")
            return

        # 更新状态
        self.state.set_image(image)
        self.state.clear_selection()

        # 加载标注
        self.load_current_labels()

        # 更新文件面板高亮
        self.file_panel.set_current_index(self.current_image_idx)
        self.file_panel.update_navigation_buttons(self.current_image_idx, len(self.image_files))

        # 更新状态栏
        self._update_status_bar()

    def load_current_labels(self):
        """加载当前标注"""
        if not self.image_files:
            return

        filename = self.image_files[self.current_image_idx]
        labels = self.label_manager.load_labels(filename)

        if labels:
            self.state.set_labels(labels, save_original=True)
        else:
            self.status_label.setText(f"未找到标注文件: {filename}")

    def save_current_labels(self):
        """保存当前标注"""
        if not self.image_files or not self.state.current_labels:
            return

        filename = self.image_files[self.current_image_idx]
        success = self.label_manager.save_labels(filename, self.state.current_labels)

        if success:
            self.status_label.setText(f"标注已保存: {filename}")
        else:
            self.status_label.setText(f"保存失败: {filename}")

    # ==================== 槽函数：画布交互 ====================

    def on_polygon_clicked(self, idx: int):
        """多边形点击"""
        self.state.set_selected_polygon(idx)

    def on_batch_selection_changed(self, indices: List[int]):
        """批量选择变化"""
        self.state.set_batch_selection(indices)
        self._update_batch_status()

    def _select_all_polygons(self):
        """全选所有多边形"""
        if not self.state.current_labels:
            return

        indices = [i for i, shape in enumerate(self.state.current_labels["shapes"])
                   if shape["shape_type"] == "polygon"]
        self.state.set_batch_selection(indices)
        self.canvas_view.set_batch_selection(indices)
        self._update_batch_status()

    def _clear_selection(self):
        """清除选择"""
        self.state.clear_selection()
        self.canvas_view.set_selected_polygon(-1)
        self.canvas_view.set_batch_selection([])
        self._update_batch_status()

    def _update_batch_status(self):
        """更新批量状态显示"""
        count = len(self.state.selected_polygon_indices)
        if self.state.selected_polygon_idx != -1:
            self.control_panel.update_batch_status("单选模式")
        elif count == 0:
            self.control_panel.update_batch_status("未选择区块")
        else:
            self.control_panel.update_batch_status(f"批量: {count}个区块")

    # ==================== 槽函数：参数控制 ====================

    def on_control_parameter_changed(self, key: str, value):
        """控制面板参数变化"""
        self.state.update_parameters(**{key: value})

    def recommend_parameters(self):
        """推荐参数（智能分析）"""
        if self.state.selected_polygon_idx == -1 or self.state.current_image is None:
            return

        polygon = self.state.current_labels["shapes"][self.state.selected_polygon_idx]
        points = np.array(polygon["points"], dtype=np.int32)

        # 创建掩码
        mask = np.zeros(self.state.current_image.shape[:2], dtype=np.uint8)
        cv2.fillPoly(mask, [points], 255)

        # 提取图像
        masked_image = cv2.bitwise_and(self.state.current_image, self.state.current_image, mask=mask)
        gray = cv2.cvtColor(masked_image, cv2.COLOR_BGR2GRAY)

        # 分析
        params = self.state.parameters
        rows, cols, wave_data = self.wave_analyzer.analyze_with_perspective_correction(
            gray, points,
            contrast_factor=params.contrast_factor,
            min_blocks=params.min_block_count,
            max_blocks=params.max_block_count,
            sensitivity_h=params.sensitivity_h,
            sensitivity_v=params.sensitivity_v,
            border_margin=params.border_margin,
            split_mode=params.split_mode,
            enable_directional_enhancement=params.enable_directional_enhancement,
            use_equal_spacing_prior=params.enable_equal_spacing_prior,
            force_invert=params.force_invert
        )

        # 更新状态
        self.state.update_parameters(rows=rows, cols=cols)
        self.state.set_wave_data(wave_data)

        # 更新预览
        self.update_preview()

    def update_preview(self):
        """更新预览"""
        if self.state.selected_polygon_idx == -1:
            return

        polygon = self.state.current_labels["shapes"][self.state.selected_polygon_idx]
        params = self.state.parameters

        # 执行分割
        wave_data = self.state.current_wave_data if params.split_mode == "wave_based" else None

        preview_polygons = self.polygon_splitter.split_polygon(
            polygon,
            params.rows,
            params.cols,
            params.gap_percent / 100.0,
            params.split_mode,
            wave_data
        )

        self.state.set_preview_polygons(preview_polygons)
        self.canvas_view.set_preview_polygons(preview_polygons)

    def apply_split(self):
        """应用分割"""
        if not self.state.preview_polygons:
            return

        # 记录历史
        self.state.push_history()

        # 移除原多边形
        idx = self.state.selected_polygon_idx
        self.state.current_labels["shapes"].pop(idx)

        # 添加新多边形
        self.state.current_labels["shapes"].extend(self.state.preview_polygons)

        # 保存
        self.save_current_labels()

        # 重置状态
        self.state.clear_selection()
        self.state.set_labels(self.state.current_labels)

    # ==================== 槽函数：批量操作 ====================

    def batch_analyze(self):
        """批量分析"""
        if not self.state.selected_polygon_indices:
            MessageBox("提示", "请至少选择1个区块", self).exec()
            return

        # 获取选中的多边形
        selected_polygons = [
            self.state.current_labels["shapes"][i]
            for i in self.state.selected_polygon_indices
        ]

        params = self.state.parameters

        # 并行分析
        voted_params, analysis_results = self.batch_splitter.parallel_analyze(
            self.state.current_image,
            selected_polygons,
            contrast_factor=params.contrast_factor,
            min_blocks=params.min_block_count,
            max_blocks=params.max_block_count,
            sensitivity_h=params.sensitivity_h,
            sensitivity_v=params.sensitivity_v,
            border_margin=params.border_margin,
            split_mode=params.split_mode,
            enable_directional_enhancement=params.enable_directional_enhancement,
            use_equal_spacing_prior=params.enable_equal_spacing_prior,
            force_invert=params.force_invert,
            max_workers=self.control_panel.max_workers_spin.value()
        )

        # 更新参数
        self.state.update_parameters(rows=voted_params['rows'], cols=voted_params['cols'])

        # 生成批量预览
        batch_results = self.batch_splitter.batch_split_with_uniform_params(
            selected_polygons,
            rows=voted_params['rows'],
            cols=voted_params['cols'],
            gap=params.gap_percent / 100.0,
            split_mode=params.split_mode
        )

        self.state.set_batch_preview(batch_results)
        self.canvas_view.set_batch_preview(batch_results, self.state.selected_polygon_indices)

    def apply_batch_split(self):
        """应用批量分割"""
        if not self.state.batch_preview_results:
            return

        # 记录历史
        self.state.push_history()

        # 排除的索引
        excluded = self.state.excluded_indices

        # 收集新多边形
        all_new_polygons = []
        for i, idx in enumerate(self.state.selected_polygon_indices):
            if idx not in excluded:
                all_new_polygons.extend(self.state.batch_preview_results[i])

        # 删除旧多边形（倒序）
        for idx in sorted(self.state.selected_polygon_indices, reverse=True):
            if idx not in excluded:
                self.state.current_labels["shapes"].pop(idx)

        # 添加新多边形
        self.state.current_labels["shapes"].extend(all_new_polygons)

        # 保存
        self.save_current_labels()

        # 重置
        self.state.clear_selection()
        self.state.set_labels(self.state.current_labels)

    def _cancel_batch_operation(self):
        """取消批量操作"""
        self.state.clear_selection()
        self.canvas_view.set_batch_preview([], [])
        self.status_label.setText("已取消批量操作")

    # ==================== 槽函数：历史操作 ====================

    def undo_action(self):
        """撤销"""
        if self.state.undo():
            self.save_current_labels()

    def redo_action(self):
        """重做"""
        if self.state.redo():
            self.save_current_labels()

    # ==================== 槽函数：调试 ====================

    def toggle_debug_window(self, show: bool):
        """切换调试窗口"""
        if show:
            self.debug_panel.show()
        else:
            self.debug_panel.hide()

    def on_debug_threshold_set(self, direction: str, sensitivity: float):
        """调试面板阈值设置"""
        if direction == 'horizontal':
            self.state.update_parameters(sensitivity_h=sensitivity)
        else:
            self.state.update_parameters(sensitivity_v=sensitivity)

        # 重新分析
        self.recommend_parameters()

        # 获取焦点
        self.activateWindow()

    # ==================== 辅助方法 ====================

    def _update_status_bar(self):
        """更新状态栏"""
        if self.image_files:
            total = len(self.image_files)
            current = self.current_image_idx + 1
            filename = self.image_files[self.current_image_idx]
            self.file_info_label.setText(f"{current}/{total} - {filename}")
        else:
            self.file_info_label.setText("未加载文件")

        # 更新参数信息
        params = self.state.parameters
        mode = "智能" if params.split_mode == "wave_based" else "均匀"
        self.params_label.setText(
            f"{params.rows}×{params.cols} | {mode} | 灵敏度H:{params.sensitivity_h:.2f}/V:{params.sensitivity_v:.2f}"
        )

    def _show_shortcuts_help(self):
        """显示快捷键帮助"""
        help_text = """
快捷键说明：

文件操作：
• Ctrl+O - 选择图像目录
• Ctrl+S - 保存标注
• Ctrl+Q - 退出程序

图像导航：
• ← / → - 上一张/下一张图像
• R - 重置缩放

编辑操作：
• Enter - 应用分割
• Ctrl+Z - 撤销
• Ctrl+Y - 重做

批量操作：
• Shift+点击 - 多选区块
• Ctrl+A - 全选
• Esc - 清除选择

鼠标操作：
• 左键 - 选择区域
• 滚轮 - 缩放图像
• 右键拖拽 - 平移图像
        """
        MessageBox("快捷键帮助", help_text.strip(), self).exec()

    def _show_about(self):
        """显示关于信息"""
        about_text = """
阵列分割标注工具 - Fluent Edition

版本: 3.0
基于: PyQt6 + PyQt-Fluent-Widgets

主要特性：
• 均匀分割和智能波峰分割
• 自动参数推荐
• 批量处理（智能投票）
• 实时预览
• 步骤级撤回/重做
• 调试模式支持

开发团队版权所有
        """
        MessageBox("关于", about_text.strip(), self).exec()
