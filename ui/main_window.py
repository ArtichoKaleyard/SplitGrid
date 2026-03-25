# ui/main_window.py
from PyQt6.QtWidgets import QWidget, QFrame, QMainWindow, QVBoxLayout, QSplitter, QStatusBar, QLabel, QHBoxLayout
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer, QEvent
from PyQt6.QtGui import QKeySequence, QShortcut, QAction, QColor
from qfluentwidgets import (FluentWindow, NavigationItemPosition, FluentIcon,
                            TransparentPushButton, setTheme, Theme, isDarkTheme, MessageBox,
                            TransparentToolButton, RoundMenu,  StateToolTip, Action, ToolTipFilter, ToolTipPosition,
                            ToggleToolButton, InfoBar, InfoBarPosition)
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
from ui.dialogs.batch_manager import BatchManager
from ui.home_interface import HomeInterface
from ui.split_interface import SplitInterface
from ui.help_interface import HelpInterface


class MainWindow(FluentWindow):
    """主窗口 - 现代化 Fluent Design"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("SplitGrid智能阵列视觉分割与标注系统")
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
        self.dataset_path: Optional[str] = None
        self.current_image_idx: int = 0

        # ==================== 初始化工作区组件 ====================
        # 这些组件被 HomeInterface 和 SplitInterface 共享
        self.file_panel = FilePanel(self)
        self.canvas_view = CanvasView(self)
        self.control_panel = ControlPanel(self)

        # ==================== 初始化导航和界面 ====================
        self._init_navigation()
        self._init_debug_window()
        self._init_toolbar()
        self._init_status_bar()
        self._init_shortcuts()

        # =================== 初始化批量管理器 ===================
        # 必须在 _connect_signals 之前初始化
        self.batch_manager = BatchManager(self)

        self._connect_signals()

        # 设置主题
        # setTheme(Theme.AUTO)  # 已经在 main.py 中设置过，这里不需要重复设置

        # =================== 启动时同步参数状态 ===================
        # 强制将 parameters.py 的默认值应用到 UI 组件（控制面板、工具栏等）
        # 否则 UI 会显示控件默认状态（通常是 False/Uniform），导致配置无效
        self._update_ui_from_state()


    def _init_navigation(self):
        """初始化导航栏（左侧）"""
        # 主页
        self.homeInterface = HomeInterface(self)
        self.addSubInterface(
            self.homeInterface,
            FluentIcon.HOME,
            '主页',
            NavigationItemPosition.TOP
        )

        # 分割标注页
        self.splitInterface = SplitInterface(self)
        self.addSubInterface(
            self.splitInterface,
            FluentIcon.CUT,
            '分割标注',
            NavigationItemPosition.TOP
        )

        # 帮助页
        self.helpInterface = HelpInterface(self)
        self.addSubInterface(
            self.helpInterface,
            FluentIcon.HELP,     # 使用问号图标
            '使用帮助',           # 侧边栏显示的文字
            NavigationItemPosition.BOTTOM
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

        # 连接主页信号
        self.homeInterface.dataset_selected.connect(self.on_dataset_loaded)
        self.homeInterface.label_path_selected.connect(self.on_label_path_set)
        self.homeInterface.navigate_to_split.connect(self._navigate_to_split)

    def _navigate_to_split(self):
        """导航到分割标注页"""
        self.switchTo(self.splitInterface)

        # 界面切换会导致 CanvasView 大小发生变化
        # 如果在界面未显示时加载了图片，fitInView 会失效
        # 这里使用延时 100ms 等待布局刷新，然后强制适应窗口
        QTimer.singleShot(100, self.canvas_view.fit_to_window)

    def _navigate_to_help(self):
        """跳转到帮助页面"""
        self.switchTo(self.helpInterface)

    def _init_debug_window(self):
        """初始化调试窗口（独立窗口）"""
        self.debug_panel = DebugPanel()
        self.debug_panel.setWindowTitle("波形分析调试")
        self.debug_panel.resize(1400, 900)
        self.debug_panel.hide()

        # 安装事件过滤器以监听关闭/隐藏事件
        self.debug_panel.installEventFilter(self)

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

        # 定义一个辅助函数，用于快速添加优雅的 Fluent ToolTip
        def add_fluent_tooltip(widget, text):
            widget.setToolTip(text)
            # installEventFilter 是实现原生 Fluent 风格提示的关键
            # 300 是显示延迟(ms)，BOTTOM 表示在按钮下方显示
            widget.installEventFilter(ToolTipFilter(widget, showDelay=300, position=ToolTipPosition.BOTTOM))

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
        view_menu.addAction(Action(FluentIcon.ZOOM, "重置缩放", triggered=self.canvas_view.fit_to_window, shortcut="R"))
        view_menu.addAction(Action(FluentIcon.COMMAND_PROMPT, "快捷键列表", triggered=self._show_shortcuts_help))
        view_btn.clicked.connect(lambda: view_menu.exec(view_btn.mapToGlobal(view_btn.rect().bottomLeft())))
        toolbar_layout.addWidget(view_btn)

        # ===== 中间占位 =====
        toolbar_layout.addStretch(1)

        # ===== 右侧：高频功能区 =====

        # 新增：强制波形翻转
        # 使用 MARKET 图标代替，表示波动的翻转，或者使用 SYNC
        self.invert_btn = ToggleToolButton(FluentIcon.MARKET, self)
        self.invert_btn.clicked.connect(lambda c: self.state.update_parameters(force_invert=c))
        add_fluent_tooltip(self.invert_btn, "强制波形翻转 (反色)") # 使用辅助函数
        toolbar_layout.addWidget(self.invert_btn)

        # 分隔线
        line1 = QFrame()
        line1.setFrameShape(QFrame.Shape.VLine)
        line1.setFrameShadow(QFrame.Shadow.Sunken)
        line1.setFixedHeight(16)
        line1.setStyleSheet("color: #ccc;") # 这里的线条颜色如果想更原生，也可以用 Theme.color()，但暂时这样足够
        toolbar_layout.addWidget(line1)

        # 1. 撤销
        self.undo_action_btn = TransparentToolButton(FluentIcon.ROTATE, self)
        self.undo_action_btn.clicked.connect(self.undo_action)
        self.undo_action_btn.setEnabled(False)
        add_fluent_tooltip(self.undo_action_btn, "撤销 (Ctrl+Z)")
        toolbar_layout.addWidget(self.undo_action_btn)

        # 2. 重做
        self.redo_action_btn = TransparentToolButton(FluentIcon.SYNC, self)
        self.redo_action_btn.clicked.connect(self.redo_action)
        self.redo_action_btn.setEnabled(False)
        add_fluent_tooltip(self.redo_action_btn, "重做 (Ctrl+Y)")
        toolbar_layout.addWidget(self.redo_action_btn)

        # 分隔线
        line2 = QFrame()
        line2.setFrameShape(QFrame.Shape.VLine)
        line2.setFrameShadow(QFrame.Shadow.Sunken)
        line2.setFixedHeight(16)
        line2.setStyleSheet("color: #ccc;")
        toolbar_layout.addWidget(line2)

        # 3. 调试模式开关
        self.debug_btn = ToggleToolButton(FluentIcon.CODE, self)
        self.debug_btn.clicked.connect(lambda: self.toggle_debug_window(self.debug_btn.isChecked()))
        add_fluent_tooltip(self.debug_btn, "显示调试窗口 (D)")
        toolbar_layout.addWidget(self.debug_btn)

        # 4. 关于
        help_btn = TransparentToolButton(FluentIcon.HELP, self)
        help_btn.clicked.connect(self._show_about)
        add_fluent_tooltip(help_btn, "关于")
        toolbar_layout.addWidget(help_btn)

        # 添加到分割标注页面顶部
        split_layout = self.splitInterface.layout()
        if split_layout:
            split_layout.insertWidget(0, toolbar_container)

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

        # 调整模式指示器 (初始隐藏)
        self.adjust_mode_label = QLabel("正在批量调整模式")
        self.adjust_mode_label.setStyleSheet("color: #C42B1C; font-weight: bold; font-size: 12px;")
        self.adjust_mode_label.hide()

        # 参数信息
        self.params_label = QLabel("参数: 默认")
        self.params_label.setStyleSheet("color: #606060; font-size: 12px;")

        # 文件信息
        self.file_info_label = QLabel("未加载文件")
        self.file_info_label.setStyleSheet("color: #606060; font-size: 11px;")

        status_layout.addWidget(self.adjust_mode_label) # 放在最前最显眼
        status_layout.addWidget(self.file_info_label)
        status_layout.addStretch(1) # 弹簧
        status_layout.addWidget(self.status_label)
        status_layout.addWidget(self.params_label)

        # 添加到分割标注页面底部
        split_layout = self.splitInterface.layout()
        if split_layout:
            split_layout.addWidget(status_container)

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
        # 将回车键逻辑修改为兼容普通分割和批量应用
        QShortcut(QKeySequence("Return"), self, self._on_enter_pressed)

        # 选择快捷键
        QShortcut(QKeySequence("Ctrl+A"), self, self.control_panel.select_all_requested.emit)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.control_panel.clear_selection_requested.emit)

        # 视图快捷键
        QShortcut(QKeySequence("R"), self, self.canvas_view.fit_to_window)
        QShortcut(QKeySequence("D"), self, lambda: self.debug_btn.click())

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
        # 接收并显示全局消息
        self.file_panel.show_message_signal.connect(self.show_global_message)

        # ===== 画布信号 =====
        self.canvas_view.polygon_clicked.connect(self.on_polygon_clicked)
        self.canvas_view.batch_selection_changed.connect(self.on_batch_selection_changed)

        # ===== 控制面板信号 =====
        self.control_panel.parameter_changed.connect(self.on_control_parameter_changed)
        self.control_panel.recommend_requested.connect(self.recommend_parameters)

        # 关键路由逻辑：根据当前是否为调整模式，将信号发往不同目标
        self.control_panel.apply_split_requested.connect(self._handle_apply_request)
        self.control_panel.batch_analyze_requested.connect(self.batch_manager.show_dialog)
        self.control_panel.batch_apply_requested.connect(self.batch_manager.apply_adjusted_selection)
        self.control_panel.batch_cancel_requested.connect(self.batch_manager.exit_adjust_mode)

        self.control_panel.select_all_requested.connect(self._select_all_polygons)
        self.control_panel.clear_selection_requested.connect(self._clear_selection)

        # ===== 调试面板信号 =====
        self.debug_panel.threshold_clicked.connect(self.on_debug_threshold_set)

    def _update_ui_from_state(self):
        """启动时根据 State 初始化 UI 控件状态"""
        # 1. 同步控制面板 (模式、灵敏度、自动推荐等)
        self.control_panel.update_parameters(self.state.parameters)

        # 2. 同步工具栏按钮 (例如强制翻转)
        if hasattr(self, 'invert_btn'):
            self.invert_btn.setChecked(self.state.parameters.force_invert)

        # 3. 更新状态栏文本
        self._update_status_bar()

    def _handle_apply_request(self):
        """处理通用的'应用'请求 (来自Enter键或面板按钮)"""
        if self.batch_manager.adjust_mode:
            self.batch_manager.apply_adjusted_selection()
        else:
            self.apply_split()

    def _on_enter_pressed(self):
        """回车键处理"""
        if self.batch_manager.adjust_mode:
            self.batch_manager.apply_adjusted_selection()
        else:
            self.apply_split()

    # ==================== 视觉状态管理 ====================
    def set_adjustment_mode_visuals(self, active: bool):
        """设置调整模式的视觉状态"""
        if active:
            # 给画布视图添加明显的红色边框，提示正在编辑中
            self.canvas_view.setStyleSheet("""
                QGraphicsView {
                    border: 3px solid #C42B1C;
                    border-radius: 4px;
                }
            """)
            self.adjust_mode_label.show()
            self.status_label.setText("提示：点击 '批量分析' 按钮可找回调整窗口")

            # 禁用部分不兼容的控件
            self.file_panel.setEnabled(False)
        else:
            # 恢复默认样式
            self.canvas_view.setStyleSheet("QGraphicsView { border: none; }")
            self.adjust_mode_label.hide()
            self.status_label.setText("就绪")

            self.file_panel.setEnabled(True)

    # ==================== 事件过滤器 (监听子窗口事件) ====================
    def eventFilter(self, obj, event):
        """处理子窗口事件"""
        if hasattr(self, 'debug_panel') and obj == self.debug_panel:
            # 监听隐藏或关闭事件
            if event.type() in (QEvent.Type.Hide, QEvent.Type.Close):
                # 只有当按钮是选中状态时才取消选中，避免递归信号
                if hasattr(self, 'debug_btn') and self.debug_btn.isChecked():
                    self.debug_btn.setChecked(False)

        return super().eventFilter(obj, event)

    # ==================== 槽函数：全局消息 ====================
    def show_global_message(self, type_str: str, title: str, content: str):
        """显示全局通知 (右上角弹窗)"""
        if type_str == 'success':
            InfoBar.success(
                title=title,
                content=content,
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                position=InfoBarPosition.TOP_RIGHT,
                duration=2000,
                parent=self
            )
        elif type_str == 'warning':
            InfoBar.warning(
                title=title,
                content=content,
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                position=InfoBarPosition.TOP_RIGHT,
                duration=2500,
                parent=self
            )
        elif type_str == 'error':
            InfoBar.error(
                title=title,
                content=content,
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                position=InfoBarPosition.TOP_RIGHT,
                duration=3000,
                parent=self
            )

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

        # 同步顶部工具栏按钮状态
        if hasattr(params, 'force_invert'):
            if self.invert_btn.isChecked() != params.force_invert:
                self.invert_btn.setChecked(params.force_invert)

        # 调整模式下的参数变化由 batch_manager 独立处理
        if not self.batch_manager.adjust_mode:
            self.update_preview()

        self._update_status_bar()

    def on_selection_changed(self, idx: int):
        """选择变化时"""
        self.canvas_view.set_selected_polygon(idx)

        # 如果处于批量调整模式，委托给 batch_manager 处理
        if self.batch_manager.adjust_mode:
            self.batch_manager.update_adjust_preview()
            return

        if idx != -1 and self.state.parameters.auto_recommend:
            self.recommend_parameters()
        else:
            self.update_preview()

    def on_batch_selection_changed(self, indices: List[int]):
        """批量选择变化"""
        self.state.set_batch_selection(indices)
        self._update_batch_status()

        # 批量调整模式下，选择改变需要实时刷新预览
        if self.batch_manager.adjust_mode:
            self.batch_manager.update_adjust_preview()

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

        # 同步数据到 FilePanel UI，让其显示列表并更新状态
        self.file_panel.update_file_list(file_list, dataset_path)

        if self.image_files:
            self.current_image_idx = 0
            self.load_current_image()

    def on_label_path_set(self, label_path: str):
        """标注路径设置完成"""
        self.label_manager.set_label_path(label_path)

        # 同步状态到 FilePanel UI (触发可能的折叠)
        self.file_panel.update_label_status(label_path)

        if self.image_files:
            self.load_current_labels()

    def load_image_by_index(self, idx: int):
        """按索引加载图像"""
        if 0 <= idx < len(self.image_files):
            # 如果在调整模式，强制退出，避免数据不一致
            if self.batch_manager.adjust_mode:
                self.batch_manager.exit_adjust_mode()

            self.current_image_idx = idx
            self.load_current_image()

    def _prev_image(self):
        """上一张图像"""
        if self.current_image_idx > 0:
            self.load_image_by_index(self.current_image_idx - 1)

    def _next_image(self):
        """下一张图像"""
        if self.current_image_idx < len(self.image_files) - 1:
            self.load_image_by_index(self.current_image_idx + 1)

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
            # 使用全局通知代替状态栏文本
            self.show_global_message('success', '保存成功', f"已保存至: {filename}")
        else:
            self.show_global_message('error', '保存失败', f"无法保存文件: {filename}")

    # ==================== 槽函数：画布交互 ====================

    def on_polygon_clicked(self, idx: int):
        """多边形点击"""
        self.state.set_selected_polygon(idx)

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
        # 如果在调整模式，Esc键也是一种退出方式
        if self.batch_manager.adjust_mode:
            self.batch_manager.exit_adjust_mode()
            return

        self.state.clear_selection()
        self.canvas_view.set_selected_polygon(-1)
        self.canvas_view.set_batch_selection([])

        # 显式清除预览
        self.canvas_view.set_preview_polygons([])
        self.canvas_view.set_batch_preview([], [])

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
        # 如果没有选中项，必须清除预览
        if self.state.selected_polygon_idx == -1:
            self.state.set_preview_polygons([])
            self.canvas_view.set_preview_polygons([])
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
        """应用单次分割"""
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
            self.debug_panel.activateWindow() # 确保窗口在最前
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
        # 创建弹窗但不立即执行
        w = MessageBox("快捷键快速预览", help_text.strip(), self)

        # 修改按钮文本
        w.yesButton.setText("确定")
        w.cancelButton.setText("查看完整文档")

        # 连接跳转信号
        # 点击"查看完整文档"时，先关闭弹窗(MessageBox默认行为)，然后执行跳转
        w.cancelButton.clicked.connect(self._navigate_to_help)

        w.exec()

    def _show_about(self):
        """显示关于信息"""
        about_text = """
SplitGrid智能阵列视觉分割与标注系统

版本: 1.0.0 Release
基于: PyQt6 + PyQt-Fluent-Widgets

主要特性：
• 均匀分割和智能波峰分割
• 自动参数推荐
• 批量处理（智能投票）
• 实时预览
• 步骤级撤回/重做
• 调试模式支持

ArtichoKaleyard版权所有
        """
        w = MessageBox("关于", about_text.strip(), self)

        # 修改按钮文本
        w.yesButton.setText("关闭")
        w.cancelButton.setText("更多帮助")

        # 连接跳转信号
        w.cancelButton.clicked.connect(self._navigate_to_help)

        w.exec()
