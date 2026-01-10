# ui/main_window.py
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import numpy as np
from PIL import Image, ImageTk
import cv2
import json
import copy  # 新增：用于深拷贝历史记录
from typing import Optional, List, Dict, Any

from config.settings import AppSettings, SplitSettings
from utils.file_manager import FileManager
from utils.coordinate_converter import CoordinateConverter
from core.wave_analyzer import WaveAnalyzer
from core.polygon_splitter import PolygonSplitter
from core.batch_splitter import BatchSplitter
from ui.debug_window import DebugWindow


class MainWindow:
    """主窗口类 - 优化布局版本"""

    def __init__(self, root: tk.Tk, debug_mode: bool = False):
        self.root = root
        self.settings = AppSettings()
        self.split_settings = SplitSettings()

        # 初始化组件
        self.file_manager = FileManager()
        self.coordinate_converter = CoordinateConverter()
        self.wave_analyzer = WaveAnalyzer()
        self.polygon_splitter = PolygonSplitter()

        # 初始化批量分割器
        self.batch_splitter = BatchSplitter(self.wave_analyzer, self.polygon_splitter)

        # 批量选择相关
        self.selected_polygon_indices: List[int] = []  # 多选列表
        self.is_shift_pressed = False
        self.selection_rect_start: Optional[Tuple[int, int]] = None
        self.selection_rect_end: Optional[Tuple[int, int]] = None
        self.selection_rect_id: Optional[int] = None

        # 批量预览
        self.batch_preview_results: List[List[Dict[str, Any]]] = []  # 每个区块的分割结果
        self.batch_analysis_results: List[Dict[str, Any]] = []  # 分析结果
        self.excluded_indices: set = set()  # 排除的区块索引

        # 设置调试模式
        self.debug_mode = debug_mode
        self.debug_window = DebugWindow(root) if debug_mode else None
        if self.debug_window:
            self.wave_analyzer.set_debug_mode(True, self._debug_callback)
            # 设置调试窗口的阈值点击回调
            self.debug_window.set_threshold_click_callback(self._on_threshold_click_from_debug)

        # 界面设置
        self._setup_window()
        self._create_variables()
        self._setup_ui()
        self._setup_shortcuts()

        # 数据存储
        self.image_files: List[str] = []
        self.current_image_idx: int = 0
        self.current_image: Optional[np.ndarray] = None
        self.current_labels: Optional[Dict[str, Any]] = None
        self.selected_polygon_idx: int = -1
        self.preview_polygons: List[Dict[str, Any]] = []
        self.original_config: Dict[str, Any] = {}

        # === 改进4：新增历史记录栈 ===
        self.history_stack: List[Dict[str, Any]] = []  # 存储 (labels, selected_idx)
        self.redo_stack: List[Dict[str, Any]] = []

        # 显示相关
        self.tk_image: Optional[ImageTk.PhotoImage] = None
        self.zoom_factor: float = 1.0
        self.pan_offset_x: int = 0
        self.pan_offset_y: int = 0
        self.is_panning: bool = False
        self.pan_start_x: int = 0
        self.pan_start_y: int = 0

        # 网格绘制相关
        self.grid_canvas_items: List[int] = []  # 存储网格canvas项目ID

    def _setup_window(self) -> None:
        """设置主窗口"""
        self.root.title("阵列分割标注工具")
        self.root.geometry("1600x900")
        self.root.minsize(1400, 700)

    def _create_variables(self) -> None:
        """创建Tkinter变量"""
        # 分割参数
        self.rows_var = tk.IntVar(value=self.settings.default_rows)
        self.cols_var = tk.IntVar(value=self.settings.default_cols)
        self.gap_percent_var = tk.DoubleVar(value=self.settings.default_gap_percent)
        self.line_thickness_var = tk.IntVar(value=self.settings.default_line_thickness)

        # 自动推荐参数
        self.contrast_var = tk.DoubleVar(value=self.settings.default_contrast)
        self.min_block_count_var = tk.IntVar(value=self.settings.default_min_block_count)
        self.max_block_count_var = tk.IntVar(value=self.settings.default_max_block_count)

        # 修改：支持行列方向分别设置灵敏度
        self.sensitivity_h_var = tk.DoubleVar(value=self.settings.default_sensitivity)  # 水平方向灵敏度
        self.sensitivity_v_var = tk.DoubleVar(value=self.settings.default_sensitivity)  # 垂直方向灵敏度
        self.sensitivity_linked_var = tk.BooleanVar(value=True)  # 是否联动

        self.border_margin_var = tk.IntVar(value=self.settings.default_border_margin)

        # 功能开关
        self.auto_recommend_var = tk.BooleanVar(value=self.split_settings.use_auto_recommend)
        self.split_mode_var = tk.StringVar(value=self.split_settings.mode)
        self.directional_enhancement_var = tk.BooleanVar(value=self.split_settings.enable_directional_enhancement)
        self.equal_spacing_prior_var = tk.BooleanVar(value=True)  # 新增：等间距先验开关

        # === 新增：强制波形翻转变量 ===
        self.force_invert_var = tk.BooleanVar(value=False)

        # 状态信息
        self.status_var = tk.StringVar(value="就绪")
        self.file_info_var = tk.StringVar(value="未加载文件")
        self.params_info_var = tk.StringVar(value="参数: 默认")

        # 存储手动设置的参数
        self.manual_params: Dict[str, Any] = {
            'rows': self.settings.default_rows,
            'cols': self.settings.default_cols,
            'gap': self.settings.default_gap_percent
        }

    def _setup_ui(self) -> None:
        """设置用户界面"""
        # 创建顶部菜单栏/状态栏
        self._create_top_bar()

        # 创建主框架
        self.main_frame = tk.Frame(self.root)
        self.main_frame.pack(fill=tk.BOTH, expand=True)

        # 左侧基础控制面板
        self._create_basic_control_panel()

        # 中间图像显示区域
        self._create_image_panel()

        # 右侧参数设置面板
        self._create_parameter_panel()

    def _create_top_bar(self) -> None:
        """创建顶部菜单栏/状态栏组合"""
        # 主菜单栏
        self.menubar = tk.Menu(self.root)
        self.root.config(menu=self.menubar)

        # 文件菜单
        file_menu = tk.Menu(self.menubar, tearoff=0)
        self.menubar.add_cascade(label="文件", menu=file_menu)
        file_menu.add_command(label="选择图像目录", command=self._select_dataset, accelerator="Ctrl+O")
        file_menu.add_command(label="选择标注目录", command=self._select_label_path)
        file_menu.add_separator()
        file_menu.add_command(label="保存标注", command=self._save_labels, accelerator="Ctrl+S")
        file_menu.add_separator()
        file_menu.add_command(label="退出", command=self.root.quit, accelerator="Ctrl+Q")

        # 编辑菜单 - 修改菜单项
        edit_menu = tk.Menu(self.menubar, tearoff=0)
        self.menubar.add_cascade(label="编辑", menu=edit_menu)
        edit_menu.add_command(label="撤回", command=self._undo_action, accelerator="Ctrl+Z")
        edit_menu.add_command(label="重做", command=self._redo_action, accelerator="Ctrl+Y")
        edit_menu.add_separator()
        edit_menu.add_command(label="还原初始状态", command=self._restore_config)
        edit_menu.add_command(label="应用分割", command=self._apply_split, accelerator="Enter")

        # 视图菜单
        view_menu = tk.Menu(self.menubar, tearoff=0)
        self.menubar.add_cascade(label="视图", menu=view_menu)
        view_menu.add_command(label="重置缩放", command=self._reset_zoom, accelerator="R")
        view_menu.add_command(label="上一张图像", command=self._prev_image, accelerator="←")
        view_menu.add_command(label="下一张图像", command=self._next_image, accelerator="→")

        # 工具菜单 (简化)
        tools_menu = tk.Menu(self.menubar, tearoff=0)
        self.menubar.add_cascade(label="工具", menu=tools_menu)

        if self.debug_mode:
            tools_menu.add_command(label="调试窗口", command=self._toggle_debug_window, accelerator="D")

        # 帮助菜单
        help_menu = tk.Menu(self.menubar, tearoff=0)
        self.menubar.add_cascade(label="帮助", menu=help_menu)
        help_menu.add_command(label="快捷键", command=self._show_shortcuts_help)
        help_menu.add_command(label="关于", command=self._show_about)

        # 状态栏
        self.status_frame = tk.Frame(self.root, relief=tk.SUNKEN, bd=1)
        self.status_frame.pack(side=tk.BOTTOM, fill=tk.X)

        # 状态栏内容
        self.status_label = tk.Label(self.status_frame, textvariable=self.status_var,
                                     anchor=tk.W, padx=5, font=("Arial", 9))
        self.status_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # 文件信息
        self.file_info_label = tk.Label(self.status_frame, textvariable=self.file_info_var,
                                        anchor=tk.E, padx=5, font=("Arial", 9))
        self.file_info_label.pack(side=tk.RIGHT)

        # 参数信息
        self.params_info_label = tk.Label(self.status_frame, textvariable=self.params_info_var,
                                          anchor=tk.CENTER, padx=10, font=("Arial", 9))
        self.params_info_label.pack(side=tk.RIGHT)

    def _create_basic_control_panel(self) -> None:
        """创建左侧基础控制面板"""
        self.basic_control_frame = tk.Frame(self.main_frame, width=280, bg="#f0f0f0")
        self.basic_control_frame.pack(side=tk.LEFT, fill=tk.Y, padx=5, pady=5)
        self.basic_control_frame.pack_propagate(False)

        # 文件导航区域
        self._create_navigation_section()

        # 文件列表
        self._create_file_list_section()

        # 基本操作按钮
        self._create_basic_action_buttons()

    def _create_parameter_panel(self) -> None:
        """创建右侧参数设置面板"""
        self.parameter_frame = tk.Frame(self.main_frame, width=320, bg="#f8f8f8")
        self.parameter_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=5, pady=5)
        self.parameter_frame.pack_propagate(False)

        # 使用滚动框架
        self._create_scrollable_parameter_panel()

    # === 改进1：优化右侧参数面板滚动和控件 ===
    def _create_scrollable_parameter_panel(self) -> None:
        """创建可滚动的参数面板 - 优化滚轮体验"""
        canvas = tk.Canvas(self.parameter_frame, bg="#f8f8f8", highlightthickness=0)
        scrollbar = tk.Scrollbar(self.parameter_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg="#f8f8f8")

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        # 确保内容宽度跟随父容器
        def _configure_canvas(event):
            canvas.itemconfig(canvas_frame_id, width=event.width)

        canvas.bind('<Configure>', _configure_canvas)
        canvas_frame_id = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # 在滚动框架中添加所有参数控件
        self._create_all_parameters(scrollable_frame)

        # === 优化滚轮绑定：全局绑定防止焦点丢失导致无法滚动 ===
        def _on_mousewheel(event):
            # 只有当鼠标在参数面板区域内时才响应
            x, y = self.root.winfo_pointerxy()
            widget = self.root.winfo_containing(x, y)
            if widget and str(widget).startswith(str(self.parameter_frame)):
                canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        # 绑定到主窗口，但在回调中判断位置
        self.root.bind_all("<MouseWheel>", _on_mousewheel)

    def _create_all_parameters(self, parent: tk.Widget) -> None:
        """在右侧面板创建所有参数设置"""
        # 批量操作区域
        self._create_batch_control_section(parent)

        # 分割模式设置
        self._create_split_mode_section_right(parent)

        # 基础分割参数
        self._create_basic_split_params_section(parent)

        # 智能分析参数
        self._create_smart_analysis_params_section(parent)

        # 高级参数
        self._create_advanced_params_section(parent)

        # 主要操作按钮
        self._create_main_action_buttons(parent)

    # === 改进1：自定义大按钮的数值调节器 ===
    def _create_large_stepper(self, parent, variable, min_val, max_val, increment, is_float=False, command=None):
        """创建带大按钮的数值调节器"""
        frame = tk.Frame(parent, bg="#f8f8f8")
        frame.pack(fill=tk.X, expand=True)

        def decrease():
            current = variable.get()
            new_val = current - increment
            if new_val >= min_val:
                variable.set(round(new_val, 2) if is_float else int(new_val))
                if command: command()

        def increase():
            current = variable.get()
            new_val = current + increment
            if new_val <= max_val:
                variable.set(round(new_val, 2) if is_float else int(new_val))
                if command: command()

        # 减号大按钮
        tk.Button(frame, text="-", font=("Arial", 12, "bold"), width=3, height=1,
                  command=decrease, bg="#e0e0e0").pack(side=tk.LEFT)

        # 输入框
        entry = tk.Entry(frame, textvariable=variable, font=("Arial", 11), width=6, justify="center")
        entry.pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)

        # 绑定手动输入
        entry.bind('<Return>', lambda e: command() if command else None)
        entry.bind('<FocusOut>', lambda e: command() if command else None)

        # 加号大按钮
        tk.Button(frame, text="+", font=("Arial", 12, "bold"), width=3, height=1,
                  command=increase, bg="#e0e0e0").pack(side=tk.LEFT)

    def _create_param_row_right(self, parent: tk.Widget, label: str, variable: tk.Variable,
                                min_val: float, max_val: float, increment: float, is_float: bool = False) -> None:
        """重写参数行创建方法，使用大按钮调节器"""
        row_frame = tk.Frame(parent, bg="#f8f8f8")
        row_frame.pack(fill=tk.X, pady=6)  # 增加垂直间距

        # 标签和数值显示
        label_frame = tk.Frame(row_frame, bg="#f8f8f8")
        label_frame.pack(fill=tk.X, pady=(0, 2))

        tk.Label(label_frame, text=label, font=("Arial", 10), anchor=tk.W,
                 bg="#f8f8f8").pack(side=tk.LEFT)

        # 使用自定义的大按钮调节器
        callback = self._on_row_col_change if variable in [self.rows_var, self.cols_var] else self._on_parameter_change
        self._create_large_stepper(row_frame, variable, min_val, max_val, increment, is_float, callback)

    def _create_split_mode_section_right(self, parent: tk.Widget) -> None:
        """创建分割模式区域 (右侧)"""
        mode_frame = tk.LabelFrame(parent, text="分割模式", padx=8, pady=8,
                                   font=("Arial", 11, "bold"), bg="#f8f8f8")
        mode_frame.pack(fill=tk.X, pady=(0, 10))

        # 模式选择
        mode_buttons_frame = tk.Frame(mode_frame, bg="#f8f8f8")
        mode_buttons_frame.pack(fill=tk.X, pady=(0, 8))

        tk.Radiobutton(mode_buttons_frame, text="均匀分割", variable=self.split_mode_var,
                       value=self.settings.SPLIT_MODE_UNIFORM, font=("Arial", 10),
                       command=self._on_split_mode_change, bg="#f8f8f8").pack(anchor=tk.W)

        tk.Radiobutton(mode_buttons_frame, text="智能分割", variable=self.split_mode_var,
                       value=self.settings.SPLIT_MODE_WAVE_BASED, font=("Arial", 10),
                       command=self._on_split_mode_change, bg="#f8f8f8").pack(anchor=tk.W, pady=(5, 0))

        # 功能开关
        options_frame = tk.Frame(mode_frame, bg="#f8f8f8")
        options_frame.pack(fill=tk.X, pady=(8, 0))

        # 自动推荐
        auto_frame = tk.Frame(options_frame, bg="#f8f8f8")
        auto_frame.pack(fill=tk.X, pady=(0, 5))

        tk.Checkbutton(auto_frame, text="自动推荐参数", variable=self.auto_recommend_var,
                       font=("Arial", 10), command=self._toggle_auto_recommend,
                       bg="#f8f8f8").pack(side=tk.LEFT)

        tk.Button(auto_frame, text="立即推荐", command=self._recommend_params,
                  font=("Arial", 9), width=10, height=1).pack(side=tk.RIGHT)

        # 方向增强开关
        enhancement_frame = tk.Frame(options_frame, bg="#f8f8f8")
        enhancement_frame.pack(fill=tk.X, pady=(0, 5))

        tk.Checkbutton(enhancement_frame, text="启用方向增强",
                       variable=self.directional_enhancement_var,
                       font=("Arial", 10),
                       command=self._toggle_directional_enhancement,
                       bg="#f8f8f8").pack(side=tk.LEFT)

        tk.Button(enhancement_frame, text="?", command=self._show_enhancement_help,
                  font=("Arial", 8), width=3, height=1).pack(side=tk.RIGHT)

        # 等间距先验开关
        spacing_frame = tk.Frame(options_frame, bg="#f8f8f8")
        spacing_frame.pack(fill=tk.X)

        tk.Checkbutton(spacing_frame, text="启用等间距先验",
                       variable=self.equal_spacing_prior_var,
                       font=("Arial", 10),
                       command=self._toggle_equal_spacing_prior,
                       bg="#f8f8f8").pack(side=tk.LEFT)

        tk.Button(spacing_frame, text="?", command=self._show_spacing_help,
                  font=("Arial", 8), width=3, height=1).pack(side=tk.RIGHT)

    def _create_basic_split_params_section(self, parent: tk.Widget) -> None:
        """创建基础分割参数区域"""
        params_frame = tk.LabelFrame(parent, text="基础分割参数", padx=8, pady=8,
                                     font=("Arial", 11, "bold"), bg="#f8f8f8")
        params_frame.pack(fill=tk.X, pady=(0, 10))

        # 行数
        self._create_param_row_right(params_frame, "行数:", self.rows_var, 1, 50, 1)

        # 列数
        self._create_param_row_right(params_frame, "列数:", self.cols_var, 1, 50, 1)

        # 间隙
        self._create_param_row_right(params_frame, "间隙 (%):", self.gap_percent_var, 0, 20, 0.5, is_float=True)

        # 线条粗细
        self._create_param_row_right(params_frame, "线条粗细:", self.line_thickness_var, 1, 5, 1)

    # === 改进2：优化"强制波形翻转"按钮 ===
    def _create_smart_analysis_params_section(self, parent: tk.Widget) -> None:
        """创建智能分析参数区域 - 优化翻转按钮"""
        smart_frame = tk.LabelFrame(parent, text="智能分析参数", padx=8, pady=8,
                                    font=("Arial", 11, "bold"), bg="#f8f8f8")
        smart_frame.pack(fill=tk.X, pady=(0, 10))

        # 对比度
        self._create_param_row_right(smart_frame, "对比度:", self.contrast_var, 0.1, 3.0, 0.1, is_float=True)

        # === 修改：将复选框改为醒目的切换按钮 ===
        invert_frame = tk.Frame(smart_frame, bg="#f8f8f8", pady=5)
        invert_frame.pack(fill=tk.X)

        self.btn_invert = tk.Button(invert_frame, text="强制波形翻转: 关闭",
                                   command=self._toggle_force_invert,
                                   bg="#f0f0f0", height=2, width=20)
        self.btn_invert.pack(fill=tk.X)
        self._update_invert_button_style()  # 初始化样式

        # 灵敏度部分 - 修改：支持行列分别调整
        self._create_sensitivity_section(smart_frame)

        # 边界边距
        self._create_param_row_right(smart_frame, "边界边距:", self.border_margin_var, 0, 50, 1)

    def _create_batch_control_section(self, parent: tk.Widget) -> None:
        """创建批量操作控制区域"""
        batch_frame = tk.LabelFrame(parent, text="批量分割操作", padx=8, pady=8,
                                    font=("Arial", 11, "bold"), bg="#f8f8f8")
        batch_frame.pack(fill=tk.X, pady=(0, 10))

        # 选择状态显示
        self.batch_status_var = tk.StringVar(value="未选择区块")
        tk.Label(batch_frame, textvariable=self.batch_status_var,
                 font=("Arial", 10), bg="#f8f8f8", fg="blue").pack(fill=tk.X, pady=(0, 5))

        # 选择按钮组
        select_frame = tk.Frame(batch_frame, bg="#f8f8f8")
        select_frame.pack(fill=tk.X, pady=(0, 8))

        tk.Button(select_frame, text="全选", command=self._select_all_polygons,
                  font=("Arial", 9), width=10).pack(side=tk.LEFT, padx=(0, 4))
        tk.Button(select_frame, text="清除选择", command=self._clear_selection,
                  font=("Arial", 9), width=10).pack(side=tk.LEFT, padx=(4, 0))

        # 批量分析选项
        analysis_frame = tk.LabelFrame(batch_frame, text="批量分析选项",
                                       font=("Arial", 9, "bold"), bg="#f8f8f8")
        analysis_frame.pack(fill=tk.X, pady=(8, 0))

        # 分析模式
        mode_frame = tk.Frame(analysis_frame, bg="#f8f8f8")
        mode_frame.pack(fill=tk.X, pady=5)

        self.batch_mode_var = tk.StringVar(value="vote")
        tk.Radiobutton(mode_frame, text="智能投票", variable=self.batch_mode_var,
                       value="vote", font=("Arial", 9), bg="#f8f8f8").pack(side=tk.LEFT)
        tk.Radiobutton(mode_frame, text="统一参数", variable=self.batch_mode_var,
                       value="uniform", font=("Arial", 9), bg="#f8f8f8").pack(side=tk.LEFT, padx=(10, 0))

        # 并行设置
        parallel_frame = tk.Frame(analysis_frame, bg="#f8f8f8")
        parallel_frame.pack(fill=tk.X, pady=5)

        tk.Label(parallel_frame, text="并行线程数:", font=("Arial", 9),
                 bg="#f8f8f8").pack(side=tk.LEFT)
        self.max_workers_var = tk.IntVar(value=4)
        tk.Spinbox(parallel_frame, from_=1, to=8, textvariable=self.max_workers_var,
                   width=5, font=("Arial", 9)).pack(side=tk.LEFT, padx=(5, 0))

        # 主要操作按钮
        action_frame = tk.Frame(batch_frame, bg="#f8f8f8")
        action_frame.pack(fill=tk.X, pady=(10, 0))

        tk.Button(action_frame, text="📊 批量分析", command=self._batch_analyze,
                  font=("Arial", 11, "bold"), bg="#2196F3", fg="white",
                  height=2).pack(fill=tk.X, pady=(0, 4))

        tk.Button(action_frame, text="✓ 确认应用", command=self._apply_batch_split,
                  font=("Arial", 11, "bold"), bg="#4CAF50", fg="white",
                  height=2).pack(fill=tk.X, pady=(0, 4))

        tk.Button(action_frame, text="✗ 放弃结果", command=self._cancel_batch_operation,
                  font=("Arial", 10), bg="#f44336", fg="white").pack(fill=tk.X)

    def _toggle_force_invert(self):
        """切换波形翻转状态"""
        new_state = not self.force_invert_var.get()
        self.force_invert_var.set(new_state)
        self._update_invert_button_style()
        self._on_force_invert_change()

    def _update_invert_button_style(self):
        """更新翻转按钮样式"""
        if self.force_invert_var.get():
            self.btn_invert.config(text="强制波形翻转: 开启", bg="#ffcccb", relief=tk.SUNKEN)  # 浅红色背景提示开启
        else:
            self.btn_invert.config(text="强制波形翻转: 关闭", bg="#f0f0f0", relief=tk.RAISED)

    def _on_force_invert_change(self) -> None:
        """当强制翻转选项改变时"""
        if self.selected_polygon_idx != -1:
            self._recommend_params()
        status = "启用" if self.force_invert_var.get() else "禁用"
        self.status_var.set(f"波形翻转已{status} (当前区域有效)")

    def _create_sensitivity_section(self, parent: tk.Widget) -> None:
        """创建灵敏度调节部分（支持行列分别调整）"""
        # 灵敏度标题和联动开关
        sensitivity_header = tk.Frame(parent, bg="#f8f8f8")
        sensitivity_header.pack(fill=tk.X, pady=(5, 0))

        tk.Label(sensitivity_header, text="灵敏度调节:", font=("Arial", 10, "bold"),
                bg="#f8f8f8").pack(side=tk.LEFT)

        tk.Checkbutton(sensitivity_header, text="行列联动",
                      variable=self.sensitivity_linked_var,
                      font=("Arial", 9),
                      command=self._on_sensitivity_link_change,
                      bg="#f8f8f8").pack(side=tk.RIGHT)

        # 水平方向灵敏度（行）
        h_frame = tk.Frame(parent, bg="#f8f8f8")
        h_frame.pack(fill=tk.X, pady=5)

        h_label_frame = tk.Frame(h_frame, bg="#f8f8f8")
        h_label_frame.pack(fill=tk.X)

        tk.Label(h_label_frame, text="水平(行):", font=("Arial", 10), anchor=tk.W,
                bg="#f8f8f8").pack(side=tk.LEFT)

        self.sensitivity_h_value_label = tk.Label(h_label_frame,
                                                  text=f"{self.sensitivity_h_var.get():.2f}",
                                                  font=("Arial", 10, "bold"), fg="#2196F3",
                                                  bg="#f8f8f8")
        self.sensitivity_h_value_label.pack(side=tk.RIGHT)

        h_control_frame = tk.Frame(h_frame, bg="#f8f8f8")
        h_control_frame.pack(fill=tk.X, pady=(5, 0))

        self.sensitivity_h_scale = tk.Scale(h_control_frame, from_=0.01, to=1.0,
                                           resolution=0.01, orient=tk.HORIZONTAL,
                                           variable=self.sensitivity_h_var, showvalue=0,
                                           length=200, bg="#f8f8f8",
                                           highlightthickness=0,
                                           command=self._on_sensitivity_h_change)
        self.sensitivity_h_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.sensitivity_h_spinbox = tk.Spinbox(h_control_frame, from_=0.01, to=1.0,
                                               increment=0.01, textvariable=self.sensitivity_h_var,
                                               width=8, format="%.2f", font=("Arial", 10))
        self.sensitivity_h_spinbox.pack(side=tk.RIGHT, padx=(5, 0))
        self.sensitivity_h_spinbox.bind("<KeyRelease>", lambda e: self._on_sensitivity_h_change())
        self.sensitivity_h_spinbox.bind("<FocusOut>", lambda e: self._on_sensitivity_h_change())

        # 垂直方向灵敏度（列）
        v_frame = tk.Frame(parent, bg="#f8f8f8")
        v_frame.pack(fill=tk.X, pady=5)

        v_label_frame = tk.Frame(v_frame, bg="#f8f8f8")
        v_label_frame.pack(fill=tk.X)

        tk.Label(v_label_frame, text="垂直(列):", font=("Arial", 10), anchor=tk.W,
                bg="#f8f8f8").pack(side=tk.LEFT)

        self.sensitivity_v_value_label = tk.Label(v_label_frame,
                                                  text=f"{self.sensitivity_v_var.get():.2f}",
                                                  font=("Arial", 10, "bold"), fg="#2196F3",
                                                  bg="#f8f8f8")
        self.sensitivity_v_value_label.pack(side=tk.RIGHT)

        v_control_frame = tk.Frame(v_frame, bg="#f8f8f8")
        v_control_frame.pack(fill=tk.X, pady=(5, 0))

        self.sensitivity_v_scale = tk.Scale(v_control_frame, from_=0.01, to=1.0,
                                           resolution=0.01, orient=tk.HORIZONTAL,
                                           variable=self.sensitivity_v_var, showvalue=0,
                                           length=200, bg="#f8f8f8",
                                           highlightthickness=0,
                                           command=self._on_sensitivity_v_change)
        self.sensitivity_v_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.sensitivity_v_spinbox = tk.Spinbox(v_control_frame, from_=0.01, to=1.0,
                                               increment=0.01, textvariable=self.sensitivity_v_var,
                                               width=8, format="%.2f", font=("Arial", 10))
        self.sensitivity_v_spinbox.pack(side=tk.RIGHT, padx=(5, 0))
        self.sensitivity_v_spinbox.bind("<KeyRelease>", lambda e: self._on_sensitivity_v_change())
        self.sensitivity_v_spinbox.bind("<FocusOut>", lambda e: self._on_sensitivity_v_change())

    def _on_sensitivity_link_change(self) -> None:
        """灵敏度联动开关改变"""
        if self.sensitivity_linked_var.get():
            # 联动时，将垂直方向同步到水平方向的值
            self.sensitivity_v_var.set(self.sensitivity_h_var.get())
            self._update_sensitivity_display()
            self.status_var.set("灵敏度已联动")
        else:
            self.status_var.set("灵敏度独立调节")

    def _on_sensitivity_h_change(self, *args) -> None:
        """水平方向灵敏度改变"""
        self.sensitivity_h_value_label.config(text=f"{self.sensitivity_h_var.get():.2f}")

        # 如果联动，同步到垂直方向
        if self.sensitivity_linked_var.get():
            self.sensitivity_v_var.set(self.sensitivity_h_var.get())
            self.sensitivity_v_value_label.config(text=f"{self.sensitivity_v_var.get():.2f}")

        # === 关键修改：灵敏度改变本质上需要重新进行波形分析来计算新的行/列 ===
        # 使用防抖动调用推荐，避免滑动过程中计算过于频繁卡顿
        if hasattr(self, '_recommend_timer'):
            self.root.after_cancel(self._recommend_timer)
        self._recommend_timer = self.root.after(100, self._recommend_params)

        self._on_parameter_change()

    def _on_sensitivity_v_change(self, *args) -> None:
        """垂直方向灵敏度改变"""
        self.sensitivity_v_value_label.config(text=f"{self.sensitivity_v_var.get():.2f}")

        # 如果联动，同步到水平方向
        if self.sensitivity_linked_var.get():
            self.sensitivity_h_var.set(self.sensitivity_v_var.get())
            self.sensitivity_h_value_label.config(text=f"{self.sensitivity_h_var.get():.2f}")

        # === 关键修改：同上 ===
        if hasattr(self, '_recommend_timer'):
            self.root.after_cancel(self._recommend_timer)
        self._recommend_timer = self.root.after(100, self._recommend_params)

        self._on_parameter_change()

    def _update_sensitivity_display(self) -> None:
        """更新灵敏度显示"""
        self.sensitivity_h_value_label.config(text=f"{self.sensitivity_h_var.get():.2f}")
        self.sensitivity_v_value_label.config(text=f"{self.sensitivity_v_var.get():.2f}")

    # === 改进3：调试窗口点击后自动获取焦点 ===
    def _on_threshold_click_from_debug(self, direction: str, sensitivity_value: float) -> None:
        """从调试窗口接收阈值点击回调"""
        sensitivity = round(sensitivity_value, 2)

        if direction == 'horizontal':
            self.sensitivity_h_var.set(sensitivity)
            # 更新滑块旁边的数值显示
            self.sensitivity_h_value_label.config(text=f"{sensitivity:.2f}")
            self.status_var.set(f"已设置水平灵敏度为 {sensitivity:.2f}")
        elif direction == 'vertical':
            self.sensitivity_v_var.set(sensitivity)
            # 更新滑块旁边的数值显示
            self.sensitivity_v_value_label.config(text=f"{sensitivity:.2f}")
            self.status_var.set(f"已设置垂直灵敏度为 {sensitivity:.2f}")

        # === 关键修复：立即触发参数更新和重绘 ===
        # 1. 强制重新执行参数推荐/波形分析
        self._recommend_params()
        self._update_preview_immediate()

        # === 核心修改：强制主窗口获取焦点，这样用户可以直接按 Enter 应用 ===
        self.root.focus_force()
        self.status_var.set(f"已应用调试阈值 (Enter确认, Ctrl+Z撤回)")


    def _create_advanced_params_section(self, parent: tk.Widget) -> None:
        """创建高级参数区域"""
        advanced_frame = tk.LabelFrame(parent, text="高级参数", padx=8, pady=8,
                                       font=("Arial", 11, "bold"), bg="#f8f8f8")
        advanced_frame.pack(fill=tk.X, pady=(0, 10))

        # 区块数限制
        limits_frame = tk.Frame(advanced_frame, bg="#f8f8f8")
        limits_frame.pack(fill=tk.X, pady=(0, 5))

        tk.Label(limits_frame, text="区块数限制:", font=("Arial", 10, "bold"),
                 bg="#f8f8f8").pack(anchor=tk.W)

        # 最小区块数
        self._create_param_row_right(advanced_frame, "最小区块数:", self.min_block_count_var, 1, 50, 1)

        # 最大区块数
        self._create_param_row_right(advanced_frame, "最大区块数:", self.max_block_count_var, 2, 200, 1)

    def _create_main_action_buttons(self, parent: tk.Widget) -> None:
        """创建主要操作按钮区域"""
        action_frame = tk.LabelFrame(parent, text="操作", padx=8, pady=8,
                                     font=("Arial", 11, "bold"), bg="#f8f8f8")
        action_frame.pack(fill=tk.X, pady=(10, 0))

        # 主要操作按钮
        tk.Button(action_frame, text="应用分割 (Enter)", command=self._apply_split,
                  font=("Arial", 12, "bold"), bg="#4CAF50", fg="white", height=2).pack(fill=tk.X, pady=(0, 8))

        # 次要操作按钮
        secondary_frame = tk.Frame(action_frame, bg="#f8f8f8")
        secondary_frame.pack(fill=tk.X)

        tk.Button(secondary_frame, text="还原配置", command=self._restore_config,
                  font=("Arial", 10), width=14, height=1).pack(side=tk.LEFT, padx=(0, 4))

        tk.Button(secondary_frame, text="重置缩放", command=self._reset_zoom,
                  font=("Arial", 10), width=14, height=1).pack(side=tk.RIGHT, padx=(4, 0))

    def _create_navigation_section(self) -> None:
        """创建导航区域"""
        nav_frame = tk.LabelFrame(self.basic_control_frame, text="文件导航", padx=8, pady=8,
                                  font=("Arial", 10, "bold"))
        nav_frame.pack(fill=tk.X, pady=(0, 10))

        # 文件操作按钮
        btn_frame = tk.Frame(nav_frame)
        btn_frame.pack(fill=tk.X, pady=(0, 8))

        tk.Button(btn_frame, text="选择图像目录", command=self._select_dataset,
                  font=("Arial", 9), height=2).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
        tk.Button(btn_frame, text="选择标注目录", command=self._select_label_path,
                  font=("Arial", 9), height=2).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0))

        # 导航按钮
        nav_btn_frame = tk.Frame(nav_frame)
        nav_btn_frame.pack(fill=tk.X)

        tk.Button(nav_btn_frame, text="◀ 上一张", command=self._prev_image,
                  font=("Arial", 10), width=10).pack(side=tk.LEFT, padx=(0, 4))
        tk.Button(nav_btn_frame, text="下一张 ▶", command=self._next_image,
                  font=("Arial", 10), width=10).pack(side=tk.RIGHT, padx=(4, 0))

    def _create_file_list_section(self) -> None:
        """创建文件列表区域"""
        file_frame = tk.LabelFrame(self.basic_control_frame, text="文件列表", padx=8, pady=8,
                                   font=("Arial", 10, "bold"))
        file_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        # 文件列表
        list_frame = tk.Frame(file_frame)
        list_frame.pack(fill=tk.BOTH, expand=True)

        self.file_listbox = tk.Listbox(list_frame, font=("Arial", 9), height=8)
        self.file_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.file_listbox.bind('<<ListboxSelect>>', self._on_file_select)

        scrollbar = tk.Scrollbar(list_frame, orient="vertical")
        scrollbar.config(command=self.file_listbox.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.file_listbox.config(yscrollcommand=scrollbar.set)

    def _create_basic_action_buttons(self) -> None:
        """创建基础操作按钮区域"""
        action_frame = tk.LabelFrame(self.basic_control_frame, text="基础操作", padx=8, pady=8,
                                     font=("Arial", 10, "bold"))
        action_frame.pack(fill=tk.X)

        # 保存标注按钮
        tk.Button(action_frame, text="保存标注 (Ctrl+S)", command=self._save_labels,
                  font=("Arial", 11, "bold"), bg="#2196F3", fg="white", height=2).pack(fill=tk.X)

    def _create_image_panel(self) -> None:
        """创建图像显示面板"""
        self.canvas_frame = tk.Frame(self.main_frame, bg="white")
        self.canvas_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(5, 5), pady=5)

        self.canvas = tk.Canvas(self.canvas_frame, bg="gray90", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # 绑定事件
        self.canvas.bind("<Configure>", self._resize_image)
        # self.canvas.bind("<Button-1>", self._canvas_click)
        self.canvas.bind("<MouseWheel>", self._on_mouse_wheel)
        self.canvas.bind("<Button-4>", self._on_mouse_wheel)
        self.canvas.bind("<Button-5>", self._on_mouse_wheel)
        self.canvas.bind("<ButtonPress-3>", self._start_pan)
        self.canvas.bind("<B3-Motion>", self._pan_image)
        self.canvas.bind("<ButtonRelease-3>", self._end_pan)

        # 添加框选绑定
        self.canvas.bind("<ButtonPress-1>", self._canvas_press)
        self.canvas.bind("<B1-Motion>", self._canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self._canvas_release)

    def _setup_shortcuts(self) -> None:
        """设置快捷键"""
        self.root.bind("<Control-o>", lambda e: self._select_dataset())
        self.root.bind("<Control-s>", lambda e: self._save_labels())
        self.root.bind("<Control-q>", lambda e: self.root.quit())
        self.root.bind("<Left>", lambda e: self._prev_image())
        self.root.bind("<Right>", lambda e: self._next_image())
        self.root.bind("<Return>", lambda e: self._apply_split())

        # === 改进4：修改撤回快捷键绑定 ===
        self.root.bind("<Control-z>", lambda e: self._undo_action())
        self.root.bind("<Control-y>", lambda e: self._redo_action())  # 增加重做

        self.root.bind("<r>", lambda e: self._reset_zoom())
        if self.debug_mode:
            self.root.bind("<d>", lambda e: self._toggle_debug_window())

        # 批量操作快捷键
        self.root.bind("<Shift_L>", lambda e: setattr(self, 'is_shift_pressed', True))
        self.root.bind("<Shift_R>", lambda e: setattr(self, 'is_shift_pressed', True))
        self.root.bind("<KeyRelease-Shift_L>", lambda e: setattr(self, 'is_shift_pressed', False))
        self.root.bind("<KeyRelease-Shift_R>", lambda e: setattr(self, 'is_shift_pressed', False))

        self.root.bind("<Control-a>", lambda e: self._select_all_polygons())
        self.root.bind("<Escape>", lambda e: self._clear_selection())

    # === 改进4：实现步骤级撤回/重做 ===

    def _push_history(self):
        """将当前状态压入历史栈"""
        if not self.current_labels:
            return

        # 深拷贝当前状态
        state = {
            'labels': copy.deepcopy(self.current_labels),
            'selected_idx': self.selected_polygon_idx
        }

        self.history_stack.append(state)
        # 限制历史记录长度，比如50步
        if len(self.history_stack) > 50:
            self.history_stack.pop(0)

        # 清空重做栈，因为产生了新分支
        self.redo_stack.clear()

    def _undo_action(self, event=None):
        """撤回上一步操作"""
        if not self.history_stack:
            self.status_var.set("没有可撤回的操作")
            return

        # 保存当前状态到重做栈
        current_state = {
            'labels': copy.deepcopy(self.current_labels),
            'selected_idx': self.selected_polygon_idx
        }
        self.redo_stack.append(current_state)

        # 弹出上一步状态
        prev_state = self.history_stack.pop()
        self.current_labels = prev_state['labels']
        self.selected_polygon_idx = prev_state['selected_idx']  # 恢复选区

        # 刷新界面
        self.preview_polygons = []  # 清空预览
        self._display_image()
        self._save_labels()  # 自动保存，防止文件不同步
        self.status_var.set(f"已撤回 (剩余步数: {len(self.history_stack)})")

    def _redo_action(self, event=None):
        """重做操作"""
        if not self.redo_stack:
            self.status_var.set("没有可重做的操作")
            return

        # 保存当前状态到历史栈
        current_state = {
            'labels': copy.deepcopy(self.current_labels),
            'selected_idx': self.selected_polygon_idx
        }
        self.history_stack.append(current_state)

        # 弹出下一步状态
        next_state = self.redo_stack.pop()
        self.current_labels = next_state['labels']
        self.selected_polygon_idx = next_state['selected_idx']

        # 刷新界面
        self.preview_polygons = []
        self._display_image()
        self._save_labels()
        self.status_var.set("已重做")

    def _apply_split(self) -> None:
        """应用分割 - 增加历史记录"""
        if not self.preview_polygons:
            self.status_var.set("没有预览分割结果可应用")
            return

        if not self.current_labels:
            self.status_var.set("没有标注数据可修改")
            return

        if self.selected_polygon_idx != -1:
            # === 记录历史 ===
            self._push_history()

            # 移除原多边形
            self.current_labels["shapes"].pop(self.selected_polygon_idx)

            # 添加新多边形
            for poly in self.preview_polygons:
                self.current_labels["shapes"].append(poly)

            # 保存
            self._save_labels()

            # 重置状态
            self.selected_polygon_idx = -1
            self.preview_polygons = []

            # 刷新显示
            self._display_image()
            self.status_var.set("分割已应用 (Ctrl+Z 可撤回)")
        else:
            self.status_var.set("未选择区域，无法应用分割")

    # 更新状态栏信息的方法
    def _update_status_info(self) -> None:
        """更新状态栏信息"""
        if self.image_files:
            total = len(self.image_files)
            current = self.current_image_idx + 1
            filename = self.image_files[self.current_image_idx]
            self.file_info_var.set(f"文件: {current}/{total} - {filename}")
        else:
            self.file_info_var.set("未加载文件")

        # 更新参数信息
        rows = self.rows_var.get()
        cols = self.cols_var.get()
        gap = self.gap_percent_var.get()
        mode = "智能" if self.split_mode_var.get() == self.settings.SPLIT_MODE_WAVE_BASED else "均匀"

        # 显示灵敏度信息
        if self.sensitivity_linked_var.get():
            sens_info = f"灵敏度:{self.sensitivity_h_var.get():.2f}"
        else:
            sens_info = f"灵敏度H:{self.sensitivity_h_var.get():.2f}/V:{self.sensitivity_v_var.get():.2f}"

        self.params_info_var.set(f"参数: {rows}x{cols}, 间隙:{gap}%, {mode}, {sens_info}")

    # 保持原有的所有事件处理方法，但添加状态更新
    def _select_dataset(self) -> None:
        """选择数据集目录"""
        path = filedialog.askdirectory(title="选择图像目录")
        if path:
            self.image_files = self.file_manager.set_dataset_path(path)
            if self.image_files:
                self.current_image_idx = 0
                self.status_var.set(f"找到 {len(self.image_files)} 张图像")

                # 更新文件列表
                self.file_listbox.delete(0, tk.END)
                for file in self.image_files:
                    self.file_listbox.insert(tk.END, file)

                self._load_current_image()
                self._update_status_info()
            else:
                self.status_var.set("目录中没有找到图像文件")

    def _select_label_path(self) -> None:
        """选择标注目录"""
        path = filedialog.askdirectory(title="选择标注目录")
        if path:
            if self.file_manager.set_label_path(path):
                self.status_var.set("标注目录已设置，备份文件夹已创建")
                if self.image_files:
                    self._load_current_labels()
            else:
                self.status_var.set("标注目录设置失败")

    def _on_file_select(self, event: tk.Event) -> None:
        """文件列表选择事件"""
        if not self.image_files:
            return

        selection = self.file_listbox.curselection()
        if selection:
            self.current_image_idx = selection[0]
            self._load_current_image()
            self._update_status_info()

    def _load_current_image(self) -> None:
        """加载当前图像"""
        if not self.image_files:
            return

        image_filename = self.image_files[self.current_image_idx]
        self.current_image = self.file_manager.load_image(image_filename)

        if self.current_image is not None:
            # 更新文件列表选择
            self.file_listbox.selection_clear(0, tk.END)
            self.file_listbox.selection_set(self.current_image_idx)
            self.file_listbox.see(self.current_image_idx)

            # 重置状态
            self.selected_polygon_idx = -1
            self.preview_polygons = []

            # === 新增：重置翻转状态 ===
            self.force_invert_var.set(False)
            self._update_invert_button_style()

            self._reset_zoom()

            # 加载标注
            self._load_current_labels()

            # 显示图像
            self._display_image()
            self._update_status_info()
        else:
            self.status_var.set(f"无法加载图像: {image_filename}")

    def _load_current_labels(self) -> None:
        """加载当前标注"""
        if not self.image_files:
            return

        image_filename = self.image_files[self.current_image_idx]
        self.current_labels = self.file_manager.load_labels(image_filename)

        # 切换图片时清空历史栈，避免跨图片撤回导致混乱
        self.history_stack.clear()
        self.redo_stack.clear()

        if self.current_labels:
            # 保存原始配置
            self.original_config = json.loads(json.dumps(self.current_labels))
            self._display_image()
        else:
            base_name = image_filename.split('.')[0]
            self.status_var.set(f"未找到对应标注文件: {base_name}.json")

    def _prev_image(self) -> None:
        """上一张图像"""
        if self.image_files and self.current_image_idx > 0:
            self.current_image_idx -= 1
            self._load_current_image()

    def _next_image(self) -> None:
        """下一张图像"""
        if self.image_files and self.current_image_idx < len(self.image_files) - 1:
            self.current_image_idx += 1
            self._load_current_image()

    def _on_split_mode_change(self) -> None:
        """分割模式改变事件"""
        self.split_settings.mode = self.split_mode_var.get()

        # 如果切换到波峰模式且启用了自动推荐，则重新推荐参数
        if (self.split_settings.mode == self.settings.SPLIT_MODE_WAVE_BASED and
                self.auto_recommend_var.get() and self.selected_polygon_idx != -1):
            self._recommend_params()
        else:
            self._update_preview()

        mode_name = "智能波峰分割" if self.split_settings.mode == self.settings.SPLIT_MODE_WAVE_BASED else "均匀分割"
        self.status_var.set(f"已切换到{mode_name}模式")
        self._update_status_info()

    def _toggle_auto_recommend(self) -> None:
        """切换自动推荐"""
        self.split_settings.use_auto_recommend = self.auto_recommend_var.get()

        if self.split_settings.use_auto_recommend:
            # 保存当前手动参数
            self.manual_params['rows'] = self.rows_var.get()
            self.manual_params['cols'] = self.cols_var.get()
            self.manual_params['gap'] = self.gap_percent_var.get()

            # 启用自动推荐
            if self.selected_polygon_idx != -1:
                self._recommend_params()
        else:
            # 恢复手动参数
            self.rows_var.set(int(self.manual_params['rows']))
            self.cols_var.set(int(self.manual_params['cols']))
            self.gap_percent_var.set(float(self.manual_params['gap']))

            self._on_row_col_change()
            self._update_preview()

        self._update_status_info()

    def _recommend_params(self) -> None:
        """推荐参数（修改：增加强制刷新逻辑）"""
        # === 新增：双重保险，每次单选分析时强制确保调试模式已连接 ===
        if self.debug_window:
            # 只有当调试窗口可见时才启用，避免无谓的性能消耗
            is_debugging = self.debug_window.is_visible
            self.wave_analyzer.set_debug_mode(is_debugging, self._debug_callback if is_debugging else None)
        # =======================================================

        if self.selected_polygon_idx == -1 or self.current_image is None:
            self.status_var.set("请先选择一个区域")
            return

        if self.current_labels is None:
            self.status_var.set("未加载标签数据")
            return

        try:
            # 获取选中的多边形
            polygon = self.current_labels["shapes"][self.selected_polygon_idx]
            points = np.array(polygon["points"], dtype=np.int32)

            # 创建掩码
            mask = np.zeros(self.current_image.shape[:2], dtype=np.uint8)
            cv2.fillPoly(mask, [points], 255)

            # 提取图像
            masked_image = cv2.bitwise_and(self.current_image, self.current_image, mask=mask)
            gray = cv2.cvtColor(masked_image, cv2.COLOR_BGR2GRAY)

            # 推荐参数（传递行列独立的灵敏度和翻转标志）
            rows, cols, wave_data = self.wave_analyzer.analyze_with_perspective_correction(
                gray, points,
                contrast_factor=self.contrast_var.get(),
                min_blocks=self.min_block_count_var.get(),
                max_blocks=self.max_block_count_var.get(),
                sensitivity_h=self.sensitivity_h_var.get(),  # 修改：水平方向灵敏度
                sensitivity_v=self.sensitivity_v_var.get(),  # 修改：垂直方向灵敏度
                border_margin=self.border_margin_var.get(),
                split_mode=self.split_settings.mode,
                enable_directional_enhancement=self.split_settings.enable_directional_enhancement,
                use_equal_spacing_prior=self.equal_spacing_prior_var.get(),
                force_invert=self.force_invert_var.get()  # === 新增 ===
            )

            # === 关键点：无论是否启用"自动推荐参数"勾选框，只要手动改了灵敏度，就应该更新UI ===
            self.rows_var.set(rows)
            self.cols_var.set(cols)

            # 保存波峰数据用于智能分割
            self.current_wave_data = wave_data

            # 强制立即更新预览（不要等待Timer，直接画）
            self._update_preview_immediate()

            mode_name = "智能波峰" if self.split_settings.mode == self.settings.SPLIT_MODE_WAVE_BASED else "透视矫正"
            enhancement_status = "方向增强" if self.split_settings.enable_directional_enhancement else "基础检测"
            spacing_status = "等间距优化" if self.equal_spacing_prior_var.get() else "无优化"
            invert_status = "波形已翻转" if self.force_invert_var.get() else ""
            margin = self.border_margin_var.get()
            sens_info = f"H:{self.sensitivity_h_var.get():.2f}/V:{self.sensitivity_v_var.get():.2f}" if not self.sensitivity_linked_var.get() else f"{self.sensitivity_h_var.get():.2f}"

            status_parts = [f"{mode_name}参数推荐: {rows}行x{cols}列 (边距:{margin}px, {enhancement_status}, {spacing_status}, 灵敏度:{sens_info})"]
            if invert_status:
                status_parts.append(invert_status)

            self.status_var.set(", ".join(status_parts))
            self._update_status_info()

        except Exception as e:
            self.status_var.set(f"参数推荐失败: {str(e)}")
            print(f"参数推荐错误: {str(e)}")
            import traceback
            traceback.print_exc()

    def _on_row_col_change(self, *args) -> None:
        """行列数改变事件"""
        # 确保值不超过最大区块数
        max_blocks = self.max_block_count_var.get()

        if not self.auto_recommend_var.get():
            current_rows = self.rows_var.get()
            current_cols = self.cols_var.get()

            if current_rows > max_blocks:
                self.rows_var.set(max_blocks)
                self.status_var.set(f"行数已限制为最大值: {max_blocks}")

            if current_cols > max_blocks:
                self.cols_var.set(max_blocks)
                self.status_var.set(f"列数已限制为最大值: {max_blocks}")

        self._update_status_info()
        # 实时更新预览
        self._update_preview()

    def _on_parameter_change(self, *args) -> None:
        """参数改变事件 - 实时更新预览"""
        # 延迟更新以避免频繁计算
        if hasattr(self, '_update_timer'):
            self.root.after_cancel(self._update_timer)

        self._update_timer = self.root.after(50, self._update_preview)

    def _update_preview(self, *args) -> None:
        """更新预览"""
        if self.selected_polygon_idx == -1 or self.current_labels is None:
            return

        # 获取选中的多边形
        polygon = self.current_labels["shapes"][self.selected_polygon_idx]

        # 获取参数
        rows = self.rows_var.get()
        cols = self.cols_var.get()
        gap = self.gap_percent_var.get() / 100.0

        try:
            # 执行分割
            wave_data = getattr(self, 'current_wave_data',
                                None) if self.split_settings.mode == self.settings.SPLIT_MODE_WAVE_BASED else None

            self.preview_polygons = self.polygon_splitter.split_polygon(
                polygon, rows, cols, gap, self.split_settings.mode, wave_data)

            # 更新显示
            self._display_image()

            mode_name = "智能" if self.split_settings.mode == self.settings.SPLIT_MODE_WAVE_BASED else "均匀"
            self.status_var.set(f"{mode_name}分割预览: {rows}行 x {cols}列")
            self._update_status_info()

        except Exception as e:
            self.status_var.set(f"分割预览失败: {str(e)}")
            print(f"分割错误: {str(e)}")

    def _update_preview_immediate(self) -> None:
        """立即更新预览（不经过延迟器）"""
        if self.selected_polygon_idx == -1 or self.current_labels is None:
            return

        # 获取选中的多边形
        polygon = self.current_labels["shapes"][self.selected_polygon_idx]

        # 获取参数
        rows = self.rows_var.get()
        cols = self.cols_var.get()
        gap = self.gap_percent_var.get() / 100.0

        try:
            # 执行分割
            wave_data = getattr(self, 'current_wave_data',
                                None) if self.split_settings.mode == self.settings.SPLIT_MODE_WAVE_BASED else None

            self.preview_polygons = self.polygon_splitter.split_polygon(
                polygon, rows, cols, gap, self.split_settings.mode, wave_data)

            # 立即重绘
            self._display_image()

        except Exception as e:
            print(f"立即更新预览错误: {str(e)}")

    def _save_labels(self) -> None:
        """保存标注"""
        if not self.current_labels or not self.image_files:
            return

        image_filename = self.image_files[self.current_image_idx]

        if self.file_manager.save_labels(image_filename, self.current_labels):
            self.status_var.set("标注文件已更新并备份")
        else:
            self.status_var.set("保存标注文件失败")

    def _restore_config(self) -> None:
        """还原配置"""
        if self.original_config:
            confirm = messagebox.askyesno("确认还原", "确定要还原到初始配置吗？")
            if confirm:
                self.current_labels = json.loads(json.dumps(self.original_config))
                self.selected_polygon_idx = -1
                self.preview_polygons = []
                self._display_image()
                self.status_var.set("已还原到初始配置")
        else:
            self.status_var.set("没有可还原的配置")

    def _toggle_debug_window(self) -> None:
        """切换调试窗口"""
        if self.debug_window:
            self.debug_window.toggle()
            status = "已显示" if self.debug_window.is_visible else "已隐藏"
            self.status_var.set(f"调试窗口{status}")

    def _debug_callback(self, *args, **kwargs):
        """
        调试回调函数 - 增强兼容性版
        自动适配不同版本的 WaveAnalyzer 和 DebugWindow 接口
        """
        if not (self.debug_window and self.debug_window.is_visible):
            return

        try:
            # 1. 解析参数：支持位置参数和关键字参数
            # 标准参数列表 (对应 WaveAnalyzer 最新版)
            params = [
                'h_proj', 'v_proj', 'h_internal_peaks', 'v_internal_peaks',
                'h_boundary_peaks', 'v_boundary_peaks', 'corrected_img',
                'h_enhanced', 'v_enhanced', 'wave_data', 'border_margin',
                'sensitivity_h', 'sensitivity_v'
            ]

            data = {}

            # 处理位置参数
            if args:
                for i, value in enumerate(args):
                    if i < len(params):
                        data[params[i]] = value

            # 处理关键字参数 (覆盖位置参数)
            data.update(kwargs)

            # 2. 确保必要的参数存在 (兼容旧版本缺少 sensitivity_v 的情况)
            if 'sensitivity_h' not in data:
                data['sensitivity_h'] = self.sensitivity_h_var.get()

            if 'sensitivity_v' not in data:
                # 如果回调没传垂直灵敏度，尝试用水平灵敏度代替，或者从变量获取
                data['sensitivity_v'] = self.sensitivity_v_var.get()

            # 3. 尝试调用 DebugWindow (处理 DebugWindow 接口版本不一致的情况)
            try:
                # 尝试 A: 调用最新版接口 (带 sensitivity_v)
                self.debug_window.display_wave_analysis(
                    data.get('h_proj'), data.get('v_proj'),
                    data.get('h_internal_peaks'), data.get('v_internal_peaks'),
                    data.get('h_boundary_peaks'), data.get('v_boundary_peaks'),
                    data.get('corrected_img'),
                    data.get('h_enhanced'), data.get('v_enhanced'),
                    data.get('wave_data'),
                    data.get('border_margin'),
                    data.get('sensitivity_h'),
                    data.get('sensitivity_v')
                )
            except TypeError:
                # 尝试 B: 回退到旧版接口 (不带 sensitivity_v)
                self.debug_window.display_wave_analysis(
                    data.get('h_proj'), data.get('v_proj'),
                    data.get('h_internal_peaks'), data.get('v_internal_peaks'),
                    data.get('h_boundary_peaks'), data.get('v_boundary_peaks'),
                    data.get('corrected_img'),
                    data.get('h_enhanced'), data.get('v_enhanced'),
                    data.get('wave_data'),
                    data.get('border_margin'),
                    data.get('sensitivity_h')
                )

        except Exception as e:
            print(f"调试窗口更新失败: {str(e)}")
            # 防止调试错误影响主流程，不做弹窗打扰

        # 图像显示相关方法

    def _display_image(self) -> None:
        """显示图像和网格"""
        if self.current_image is None:
            return

        # 首先显示图像（不包含网格线）
        self._display_scaled_image(self.current_image.copy())

        # 然后在canvas上绘制矢量化的网格线
        self._draw_vector_grid()

    def _display_scaled_image(self, img: np.ndarray) -> None:
        """显示缩放后的图像（仅图像，不含网格）"""
        canvas_width = self.canvas.winfo_width()
        canvas_height = self.canvas.winfo_height()

        if canvas_width <= 1 or canvas_height <= 1:
            self.root.after(100, lambda: self._display_scaled_image(img))
            return

        # 计算缩放和位置
        img_height, img_width = img.shape[:2]
        base_scale = min(canvas_width / img_width, canvas_height / img_height)
        scale = base_scale * self.zoom_factor

        new_width = int(img_width * scale)
        new_height = int(img_height * scale)
        resized_img = cv2.resize(img, (new_width, new_height))

        # 创建背景
        background = np.ones((canvas_height, canvas_width, 3), dtype=np.uint8) * 230

        # 计算偏移
        offset_x = (canvas_width - new_width) // 2 + self.pan_offset_x
        offset_y = (canvas_height - new_height) // 2 + self.pan_offset_y

        # 边界检查和图像放置
        x1 = max(0, offset_x)
        y1 = max(0, offset_y)
        x2 = min(canvas_width, offset_x + new_width)
        y2 = min(canvas_height, offset_y + new_height)

        img_x1 = max(0, -offset_x)
        img_y1 = max(0, -offset_y)
        img_x2 = img_x1 + (x2 - x1)
        img_y2 = img_y1 + (y2 - y1)

        if x1 < x2 and y1 < y2 and img_x1 < img_x2 and img_y1 < img_y2:
            try:
                background[y1:y2, x1:x2] = resized_img[img_y1:img_y2, img_x1:img_x2]
            except ValueError:
                pass

        # 转换并显示
        self.tk_image = ImageTk.PhotoImage(image=Image.fromarray(cv2.cvtColor(background, cv2.COLOR_BGR2RGB)))

        self.canvas.delete("all")
        self.canvas.create_image(canvas_width // 2, canvas_height // 2, image=self.tk_image)

        # 更新坐标转换器
        self.coordinate_converter.update_transform(scale, offset_x, offset_y)

    def _draw_vector_grid(self) -> None:
        """在canvas上绘制矢量化的网格线 - 修正版"""
        # 清除之前的网格
        for item in self.grid_canvas_items:
            self.canvas.delete(item)
        self.grid_canvas_items.clear()

        if not self.current_labels:
            return

        line_thickness = max(1, self.line_thickness_var.get())

        # 绘制原始标注多边形
        for i, shape in enumerate(self.current_labels.get("shapes", [])):
            if shape["shape_type"] == "polygon":
                points = shape["points"]
                canvas_points = []

                for point in points:
                    canvas_x, canvas_y = self.coordinate_converter.image_to_canvas(point[0], point[1])
                    canvas_points.extend([canvas_x, canvas_y])

                if len(canvas_points) >= 6:
                    # 判断颜色：优先级 批量排除 > 批量选中 > 单选 > 未选中
                    if i in self.excluded_indices:
                        color = "#FF6B6B"  # 红色：批量已排除
                    elif i in self.selected_polygon_indices:
                        color = "#00FF00"  # 绿色：批量已选中
                    elif i == self.selected_polygon_idx:
                        color = "#00FF00"  # 绿色：单选模式
                    else:
                        color = "#0000FF"  # 蓝色：未选中

                    item = self.canvas.create_polygon(canvas_points, outline=color,
                                                      fill="", width=line_thickness)
                    self.grid_canvas_items.append(item)

        # 绘制单选预览网格（橙色）
        if self.preview_polygons and self.selected_polygon_idx != -1:
            for poly in self.preview_polygons:
                points = poly["points"]
                canvas_points = []

                for point in points:
                    canvas_x, canvas_y = self.coordinate_converter.image_to_canvas(point[0], point[1])
                    canvas_points.extend([canvas_x, canvas_y])

                if len(canvas_points) >= 6:
                    item = self.canvas.create_polygon(canvas_points, outline="#FFA500",
                                                      fill="", width=line_thickness)
                    self.grid_canvas_items.append(item)

        # 绘制批量预览网格（紫色）
        if self.batch_preview_results:
            for i, (idx, result) in enumerate(zip(self.selected_polygon_indices, self.batch_preview_results)):
                if idx in self.excluded_indices:
                    continue  # 跳过已排除的

                for poly in result:
                    points = poly["points"]
                    canvas_points = []

                    for point in points:
                        canvas_x, canvas_y = self.coordinate_converter.image_to_canvas(point[0], point[1])
                        canvas_points.extend([canvas_x, canvas_y])

                    if len(canvas_points) >= 6:
                        # 批量预览用紫色区分
                        item = self.canvas.create_polygon(canvas_points, outline="#9C27B0",
                                                          fill="", width=line_thickness)
                        self.grid_canvas_items.append(item)

    def _resize_image(self, event: Optional[tk.Event] = None) -> None:
        """窗口大小改变时重新显示图像"""
        if self.current_image is not None:
            self._display_image()

        # 鼠标交互事件

    def _canvas_click(self, event: tk.Event) -> None:
        """画布点击事件 - 修正版：保持单选能力"""
        if not self.current_labels:
            return

        # 转换坐标
        img_x, img_y = self.coordinate_converter.canvas_to_image(event.x, event.y)

        # 检查点击的多边形
        clicked_idx = -1
        for i, shape in enumerate(self.current_labels.get("shapes", [])):
            if shape["shape_type"] == "polygon":
                points = np.array(shape["points"], dtype=np.int32)
                if cv2.pointPolygonTest(points, (img_x, img_y), False) >= 0:
                    clicked_idx = i
                    break

        if clicked_idx == -1:
            # 没点中任何区域
            if not self.is_shift_pressed:
                # 清空所有选择（包括批量和单选）
                if self.selected_polygon_indices or self.selected_polygon_idx != -1:
                    self._clear_selection()
            return

        # === 核心逻辑：区分单选和多选模式 ===
        if self.is_shift_pressed:
            # Shift按下：进入/维持批量模式
            if self.selected_polygon_idx != -1:
                # 之前是单选模式，切换到批量模式
                self.selected_polygon_indices = [self.selected_polygon_idx]
                self.selected_polygon_idx = -1
                self.preview_polygons = []  # 清空单选预览

            # 切换选择状态
            if clicked_idx in self.selected_polygon_indices:
                self.selected_polygon_indices.remove(clicked_idx)
            else:
                self.selected_polygon_indices.append(clicked_idx)

            self._update_batch_status()
            self._display_image()

        else:
            # 没按Shift：单选模式
            if self.selected_polygon_indices:
                # 清空批量选择
                self.selected_polygon_indices.clear()
                self.batch_preview_results.clear()
                self.batch_analysis_results.clear()
                self.excluded_indices.clear()

            # 选中单个区块
            self.selected_polygon_idx = clicked_idx
            self.force_invert_var.set(False)
            self._update_invert_button_style()

            # 触发单选逻辑
            if self.auto_recommend_var.get():
                self._recommend_params()
            else:
                self._update_preview()

            shape = self.current_labels["shapes"][clicked_idx]
            self.status_var.set(f"已选择区域: {shape['label']} (单选模式)")
            self._display_image()

    def _canvas_press(self, event: tk.Event) -> None:
        """鼠标按下事件"""
        if self.is_shift_pressed:
            # Shift按下：记录起点，此时不确定是【点击】还是【框选】，留给 Release 判断
            self.selection_rect_start = (event.x, event.y)
            # 重置终点
            self.selection_rect_end = None
        else:
            # 没按Shift：直接触发普通点击逻辑（单选）
            self._canvas_click(event)

    def _canvas_drag(self, event: tk.Event) -> None:
        """框选拖拽"""
        if self.is_shift_pressed and self.selection_rect_start:
            self.selection_rect_end = (event.x, event.y)

            # 绘制选择框
            if self.selection_rect_id:
                self.canvas.delete(self.selection_rect_id)

            x1, y1 = self.selection_rect_start
            x2, y2 = self.selection_rect_end
            self.selection_rect_id = self.canvas.create_rectangle(
                x1, y1, x2, y2, outline="yellow", width=3, dash=(5, 5)
            )

    def _canvas_release(self, event: tk.Event) -> None:
        """鼠标释放事件：处理Shift点击或完成框选"""
        if self.is_shift_pressed and self.selection_rect_start:

            # 1. 计算鼠标移动距离
            dx = abs(event.x - self.selection_rect_start[0])
            dy = abs(event.y - self.selection_rect_start[1])

            # === 新增逻辑：如果移动距离极小，视为【Shift+单击】 ===
            if dx < 5 and dy < 5:
                # 清除可能画出的小框（如果有的话）
                if self.selection_rect_id:
                    self.canvas.delete(self.selection_rect_id)
                    self.selection_rect_id = None

                # 手动调用点击逻辑，_canvas_click 内部已有处理 Shift 的逻辑（加/减选）
                self._canvas_click(event)

            # === 原有逻辑：如果移动距离较大，视为【框选】 ===
            elif self.selection_rect_end:
                # 计算框选范围（图像坐标）
                x1, y1 = self.coordinate_converter.canvas_to_image(*self.selection_rect_start)
                x2, y2 = self.coordinate_converter.canvas_to_image(*self.selection_rect_end)

                min_x, max_x = min(x1, x2), max(x1, x2)
                min_y, max_y = min(y1, y2), max(y1, y2)

                # 检查哪些多边形在框选范围内
                for i, shape in enumerate(self.current_labels.get("shapes", [])):
                    if shape["shape_type"] == "polygon":
                        points = np.array(shape["points"], dtype=np.float32)
                        # 检查多边形中心是否在框内
                        center_x = np.mean(points[:, 0])
                        center_y = np.mean(points[:, 1])

                        if min_x <= center_x <= max_x and min_y <= center_y <= max_y:
                            # 避免重复添加
                            if i not in self.selected_polygon_indices:
                                self.selected_polygon_indices.append(i)

                # 清除选择框
                if self.selection_rect_id:
                    self.canvas.delete(self.selection_rect_id)
                    self.selection_rect_id = None

                self._update_batch_status()
                self._display_image()

            # 重置状态
            self.selection_rect_start = None
            self.selection_rect_end = None

    def _on_mouse_wheel(self, event: tk.Event) -> None:
        """鼠标滚轮事件"""
        # 确定缩放方向
        if hasattr(event, 'delta'):
            delta = 1 if event.delta > 0 else -1
        elif hasattr(event, 'num'):
            delta = 1 if event.num == 4 else -1
        else:
            return

        # 应用缩放
        if delta > 0:
            self.zoom_factor = min(self.settings.max_zoom, self.zoom_factor * (1 + self.settings.zoom_step))
        else:
            self.zoom_factor = max(self.settings.min_zoom, self.zoom_factor * (1 - self.settings.zoom_step))

        self._display_image()

    def _start_pan(self, event: tk.Event) -> None:
        """开始平移"""
        self.is_panning = True
        self.pan_start_x = event.x
        self.pan_start_y = event.y

    def _pan_image(self, event: tk.Event) -> None:
        """平移图像"""
        if not self.is_panning:
            return

        dx = event.x - self.pan_start_x
        dy = event.y - self.pan_start_y

        self.pan_start_x = event.x
        self.pan_start_y = event.y

        self.pan_offset_x += dx
        self.pan_offset_y += dy

        self._display_image()

    def _end_pan(self, event: tk.Event) -> None:
        """结束平移"""
        self.is_panning = False

    def _reset_zoom(self, event: Optional[tk.Event] = None) -> None:
        """重置缩放"""
        self.zoom_factor = 1.0
        self.pan_offset_x = 0
        self.pan_offset_y = 0
        self._display_image()
        self.status_var.set("已重置缩放")

    def _toggle_directional_enhancement(self) -> None:
        """切换方向增强功能"""
        self.split_settings.enable_directional_enhancement = self.directional_enhancement_var.get()

        # 如果当前有选中区域且启用了自动推荐，重新分析
        if self.selected_polygon_idx != -1 and self.auto_recommend_var.get():
            self._recommend_params()

        status = "启用" if self.split_settings.enable_directional_enhancement else "禁用"
        self.status_var.set(f"方向增强功能已{status}")

    def _toggle_equal_spacing_prior(self) -> None:
        """切换等间距先验功能"""
        # 如果当前有选中区域且启用了自动推荐，重新分析
        if self.selected_polygon_idx != -1 and self.auto_recommend_var.get():
            self._recommend_params()

        status = "启用" if self.equal_spacing_prior_var.get() else "禁用"
        self.status_var.set(f"等间距先验功能已{status}")

    def _select_all_polygons(self) -> None:
        """全选所有多边形"""
        if not self.current_labels:
            return

        self.selected_polygon_indices = [
            i for i, shape in enumerate(self.current_labels["shapes"])
            if shape["shape_type"] == "polygon"
        ]
        self._update_batch_status()
        self._display_image()

    def _clear_selection(self) -> None:
        """清除选择 - 同时清空单选和批量"""
        # 清空批量选择
        self.selected_polygon_indices.clear()
        self.batch_preview_results.clear()
        self.batch_analysis_results.clear()
        self.excluded_indices.clear()

        # 清空单选
        self.selected_polygon_idx = -1
        self.preview_polygons = []

        self._update_batch_status()
        self._display_image()
        self.status_var.set("已清除所有选择")

    def _update_batch_status(self) -> None:
        """更新批量状态显示 - 区分单选和批量"""
        batch_count = len(self.selected_polygon_indices)

        if self.selected_polygon_idx != -1 and batch_count == 0:
            # 单选模式
            self.batch_status_var.set("单选模式")
        elif batch_count == 0:
            # 无选择
            self.batch_status_var.set("未选择区块")
        else:
            # 批量模式
            excluded_count = len(self.excluded_indices)
            self.batch_status_var.set(
                f"批量: {batch_count}个区块{f' (排除{excluded_count}个)' if excluded_count > 0 else ''}"
            )

    def _batch_analyze(self) -> None:
        """批量分析 - 修正版"""
        selected_count = len(self.selected_polygon_indices)

        # 允许1个区块，用于快速应用统一参数
        if selected_count == 0:
            messagebox.showwarning("提示", "请至少选择1个区块")
            return

        if self.current_image is None or self.current_labels is None:
            return

        # === 关键点1：批量开始前，暂时关闭调试回调，防止线程冲突炸毁 UI ===
        if self.debug_window:
            self.wave_analyzer.set_debug_mode(False, None)

        # 显示进度对话框
        progress_window = tk.Toplevel(self.root)
        progress_window.title("批量分析中...")
        progress_window.geometry("400x150")
        progress_window.transient(self.root)
        progress_window.grab_set()

        tk.Label(progress_window, text="正在处理...",
                 font=("Arial", 12)).pack(pady=10)

        progress_var = tk.DoubleVar()
        progress_bar = ttk.Progressbar(progress_window, length=350,
                                       variable=progress_var, maximum=100)
        progress_bar.pack(pady=10)

        status_label = tk.Label(progress_window, text="", font=("Arial", 9))
        status_label.pack(pady=5)

        # 准备数据
        selected_polygons = [
            self.current_labels["shapes"][i]
            for i in self.selected_polygon_indices
        ]

        def analyze_thread():
            try:
                mode = self.batch_mode_var.get()

                if mode == "vote" and selected_count >= 2:
                    # === 智能投票模式：并行分析 + 投票 + 统一分割 ===
                    status_label.config(text="并行智能分析中...")
                    progress_var.set(20)

                    # 1. 并行分析每个区块
                    voted_params, analysis_results = self.batch_splitter.parallel_analyze(
                        self.current_image,
                        selected_polygons,
                        contrast_factor=self.contrast_var.get(),
                        min_blocks=self.min_block_count_var.get(),
                        max_blocks=self.max_block_count_var.get(),
                        sensitivity_h=self.sensitivity_h_var.get(),
                        sensitivity_v=self.sensitivity_v_var.get(),
                        border_margin=self.border_margin_var.get(),
                        split_mode=self.split_settings.mode,
                        enable_directional_enhancement=self.split_settings.enable_directional_enhancement,
                        use_equal_spacing_prior=self.equal_spacing_prior_var.get(),
                        force_invert=self.force_invert_var.get(),
                        max_workers=self.max_workers_var.get()
                    )

                    self.batch_analysis_results = analysis_results

                    # 2. 更新UI参数为投票结果
                    self.rows_var.set(voted_params['rows'])
                    self.cols_var.set(voted_params['cols'])

                    status_label.config(text=f"投票完成: {voted_params['rows']}行×{voted_params['cols']}列")
                    progress_var.set(60)

                    # 3. 使用投票后的统一参数分割所有区块
                    self.batch_preview_results = self.batch_splitter.batch_split_with_uniform_params(
                        selected_polygons,
                        rows=voted_params['rows'],
                        cols=voted_params['cols'],
                        gap=self.gap_percent_var.get() / 100.0,
                        split_mode=self.split_settings.mode
                    )

                else:
                    # === 统一参数模式：直接使用UI参数分割 ===
                    if mode == "vote" and selected_count == 1:
                        status_label.config(text="单个区块，使用当前参数...")
                    else:
                        status_label.config(text="使用统一参数分割...")

                    progress_var.set(40)

                    self.batch_analysis_results = []  # 无需分析结果

                    # 直接用当前UI参数分割
                    self.batch_preview_results = self.batch_splitter.batch_split_with_uniform_params(
                        selected_polygons,
                        rows=self.rows_var.get(),
                        cols=self.cols_var.get(),
                        gap=self.gap_percent_var.get() / 100.0,
                        split_mode=self.split_settings.mode
                    )

                progress_var.set(100)
                status_label.config(text="完成！")

                # 关闭进度窗口
                self.root.after(500, progress_window.destroy)

                # === 关键点2：批量结束后，恢复调试回调 ===
                if self.debug_window:
                    self.wave_analyzer.set_debug_mode(True, self._debug_callback)

                # 显示结果
                self.root.after(600, self._show_batch_preview_dialog)

            except Exception as e:
                progress_window.destroy()
                messagebox.showerror("错误", f"批量分析失败:\n{str(e)}")
                import traceback
                traceback.print_exc()

        # 启动分析线程
        import threading
        threading.Thread(target=analyze_thread, daemon=True).start()

    def _show_batch_preview_dialog(self) -> None:
        """显示批量预览对话框 - 修正版"""
        if not self.batch_preview_results:
            return

        # 创建预览窗口
        preview_window = tk.Toplevel(self.root)
        preview_window.title("批量分割预览")
        preview_window.geometry("600x700")
        preview_window.transient(self.root)

        # 顶部信息
        info_frame = tk.Frame(preview_window)
        info_frame.pack(fill=tk.X, padx=10, pady=10)

        mode = self.batch_mode_var.get()
        selected_count = len(self.selected_polygon_indices)

        if mode == "vote" and selected_count >= 2:
            # 智能投票模式
            vote_info = {}
            if self.batch_analysis_results:
                # 从第一个结果中提取投票信息（所有结果共享）
                for result in self.batch_analysis_results:
                    if result.get('success') and 'vote_info' in result:
                        vote_info = result['vote_info']
                        break

            info_text = f"模式: 智能投票 (并行分析)\n"
            info_text += f"投票结果: {self.rows_var.get()}行 × {self.cols_var.get()}列\n"

            if vote_info:
                rows_dist = vote_info.get('rows_distribution', {})
                cols_dist = vote_info.get('cols_distribution', {})
                info_text += f"行数分布: {rows_dist}\n"
                info_text += f"列数分布: {cols_dist}"
        else:
            # 统一参数模式
            info_text = f"模式: 统一参数\n"
            info_text += f"参数: {self.rows_var.get()}行 × {self.cols_var.get()}列"

        tk.Label(info_frame, text=info_text, font=("Arial", 10),
                 justify=tk.LEFT).pack(anchor=tk.W)

        # 区块列表
        list_frame = tk.Frame(preview_window)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        tk.Label(list_frame, text="预览结果（取消勾选可排除）",
                 font=("Arial", 10, "bold")).pack(anchor=tk.W)

        # 创建滚动列表
        canvas = tk.Canvas(list_frame)
        scrollbar = tk.Scrollbar(list_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas)

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        # 添加区块项
        check_vars = []
        for i, (idx, result) in enumerate(zip(self.selected_polygon_indices, self.batch_preview_results)):
            polygon = self.current_labels["shapes"][idx]

            item_frame = tk.Frame(scrollable_frame, relief=tk.RAISED, borderwidth=1)
            item_frame.pack(fill=tk.X, pady=2)

            var = tk.BooleanVar(value=True)
            check_vars.append((idx, var))

            # 勾选框
            check = tk.Checkbutton(item_frame, variable=var,
                                   command=lambda v=var, ix=idx: self._toggle_exclude(ix, not v.get()))
            check.pack(side=tk.LEFT, padx=5)

            # 信息文本
            info_text = f"区块 #{idx + 1}: {polygon.get('label', '未命名')}"
            info_text += f" | 生成 {len(result)} 个子块"

            # 如果有分析结果，显示置信度
            if i < len(self.batch_analysis_results):
                analysis = self.batch_analysis_results[i]
                if analysis.get('success'):
                    confidence = analysis.get('confidence', 0.0)
                    rows = analysis.get('rows', 0)
                    cols = analysis.get('cols', 0)
                    info_text += f" | 推荐: {rows}×{cols} (置信度: {confidence:.1%})"

            label = tk.Label(item_frame, text=info_text, anchor=tk.W)
            label.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # 底部按钮
        button_frame = tk.Frame(preview_window)
        button_frame.pack(fill=tk.X, padx=10, pady=10)

        def apply_and_close():
            self.excluded_indices = {idx for idx, var in check_vars if not var.get()}
            preview_window.destroy()
            self._apply_batch_split()

        tk.Button(button_frame, text="✓ 确认应用", command=apply_and_close,
                  font=("Arial", 11, "bold"), bg="#4CAF50", fg="white",
                  width=15, height=2).pack(side=tk.LEFT, padx=5)

        tk.Button(button_frame, text="✗ 取消", command=preview_window.destroy,
                  font=("Arial", 11), width=15, height=2).pack(side=tk.RIGHT, padx=5)

        # 刷新画布显示
        self._display_image()

    def _toggle_exclude(self, index: int, exclude: bool) -> None:
        """切换排除状态"""
        if exclude:
            self.excluded_indices.add(index)
        else:
            self.excluded_indices.discard(index)
        self._update_batch_status()

    def _apply_batch_split(self) -> None:
        """应用批量分割"""
        if not self.batch_preview_results:
            self.status_var.set("没有批量预览结果可应用")
            return

        # 记录历史
        self._push_history()

        # 按索引倒序删除（避免索引变化）
        sorted_indices = sorted(
            [i for i in self.selected_polygon_indices if i not in self.excluded_indices],
            reverse=True
        )

        # 收集所有新多边形
        all_new_polygons = []
        for i, idx in enumerate(self.selected_polygon_indices):
            if idx not in self.excluded_indices:
                result_idx = self.selected_polygon_indices.index(idx)
                all_new_polygons.extend(self.batch_preview_results[result_idx])

        # 删除旧多边形
        for idx in sorted_indices:
            self.current_labels["shapes"].pop(idx)

        # 添加新多边形
        self.current_labels["shapes"].extend(all_new_polygons)

        # 保存
        self._save_labels()

        # 清理状态
        applied_count = len(sorted_indices)
        excluded_count = len(self.excluded_indices)
        self._clear_selection()

        self.status_var.set(
            f"批量分割已应用: {applied_count}个区块{f' (排除{excluded_count}个)' if excluded_count > 0 else ''}"
        )
        self._display_image()

    def _cancel_batch_operation(self) -> None:
        """取消批量操作"""
        if self.batch_preview_results or self.selected_polygon_indices:
            self._clear_selection()
            self.status_var.set("已取消批量操作")
        else:
            self.status_var.set("没有进行中的批量操作")

    def _show_enhancement_help(self) -> None:
        """显示方向增强帮助信息"""
        help_text = """方向增强功能说明：

        启用时：
        • 使用定向形态学操作增强水平和垂直线条
        • 可能提高线条检测的准确性
        • 但在某些图像上可能产生过度增强

        禁用时：
        • 使用基础的边缘检测
        • 处理速度更快
        • 对复杂纹理图像可能效果更好

        建议：
        • 对于清晰的网格图像，可以尝试启用
        • 对于复杂背景的图像，建议禁用
        • 可以切换对比效果后选择最佳设置
        """
        messagebox.showinfo("方向增强功能说明", help_text)

    def _show_spacing_help(self) -> None:
        """显示等间距先验帮助信息"""
        help_text = """等间距先验功能说明：

        启用时：
        • 自动合并距离过近的波峰（去除毛刺）
        • 基于中位数间距剔除异常波峰
        • 可能补全明显缺失的网格线
        • 适用于标准的等间距电池板阵列

        禁用时：
        • 保留所有检测到的波峰
        • 适用于非等距或特殊布局的阵列
        • 避免对不规则网格的错误优化

        建议：
        • 对于标准太阳能板（等间距），建议启用
        • 对于特殊布局或间距不均的阵列，建议禁用
        • 如果自动优化效果不佳，可关闭后手动调整
        """
        messagebox.showinfo("等间距先验功能说明", help_text)

    def _show_shortcuts_help(self) -> None:
        """显示快捷键帮助"""
        help_text = """
        快捷键说明：

        文件操作：
        Ctrl+O    - 选择图像目录
        Ctrl+S    - 保存标注
        Ctrl+Q    - 退出程序

        图像导航：
        ←/→      - 上一张/下一张图像
        R         - 重置缩放

        编辑操作：
        Enter     - 应用分割
        Ctrl+Z    - 撤回
        Ctrl+Y    - 重做

        鼠标操作：
        左键      - 选择区域
        滚轮      - 缩放图像
        右键拖拽  - 平移图像
        """
        messagebox.showinfo("快捷键帮助", help_text)

    def _show_about(self) -> None:
        """显示关于信息"""
        about_text = """
        阵列分割标注工具

        版本: 2.2
        功能: 智能分割太阳能电池板阵列标注

        主要特性：
        • 均匀分割和智能波峰分割
        • 自动参数推荐（基于prominence）
        • 等间距先验优化（可选）
        • 行列独立灵敏度调节
        • 调试窗口交互式阈值设置
        • 实时预览
        • 批量处理
        • 调试模式支持
        • 步骤级撤回/重做

        开发团队版权所有
        """
        messagebox.showinfo("关于", about_text)

    def _auto_show_debug_window(self) -> None:
        """自动显示调试窗口（仅在debug模式下调用）"""
        if self.debug_window and not self.debug_window.is_visible:
            self.debug_window.show()
            self.status_var.set("调试模式：调试窗口已自动显示")

