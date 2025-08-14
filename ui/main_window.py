# ui/main_window.py
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import numpy as np
from PIL import Image, ImageTk
import cv2
import json
from typing import Optional, List, Dict, Any

from config.settings import AppSettings, SplitSettings
from utils.file_manager import FileManager
from utils.coordinate_converter import CoordinateConverter
from core.wave_analyzer import WaveAnalyzer
from core.polygon_splitter import PolygonSplitter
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

        # 设置调试模式
        self.debug_mode = debug_mode
        self.debug_window = DebugWindow(root) if debug_mode else None
        if self.debug_window:
            self.wave_analyzer.set_debug_mode(True, self._debug_callback)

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
        self.root.geometry("1400x900")
        self.root.minsize(1200, 700)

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
        self.sensitivity_var = tk.DoubleVar(value=self.settings.default_sensitivity)
        self.border_margin_var = tk.IntVar(value=self.settings.default_border_margin)

        # 功能开关
        self.auto_recommend_var = tk.BooleanVar(value=self.split_settings.use_auto_recommend)
        self.split_mode_var = tk.StringVar(value=self.split_settings.mode)
        self.directional_enhancement_var = tk.BooleanVar(value=self.split_settings.enable_directional_enhancement)  # 新增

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

        # 左侧控制面板
        self._create_control_panel()

        # 右侧图像显示区域
        self._create_image_panel()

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

        # 编辑菜单
        edit_menu = tk.Menu(self.menubar, tearoff=0)
        self.menubar.add_cascade(label="编辑", menu=edit_menu)
        edit_menu.add_command(label="还原配置", command=self._restore_config, accelerator="Ctrl+Z")
        edit_menu.add_command(label="应用分割", command=self._apply_split, accelerator="Enter")

        # 视图菜单
        view_menu = tk.Menu(self.menubar, tearoff=0)
        self.menubar.add_cascade(label="视图", menu=view_menu)
        view_menu.add_command(label="重置缩放", command=self._reset_zoom, accelerator="R")
        view_menu.add_command(label="上一张图像", command=self._prev_image, accelerator="←")
        view_menu.add_command(label="下一张图像", command=self._next_image, accelerator="→")

        # 工具菜单
        tools_menu = tk.Menu(self.menubar, tearoff=0)
        self.menubar.add_cascade(label="工具", menu=tools_menu)

        # 高级参数子菜单
        advanced_menu = tk.Menu(tools_menu, tearoff=0)
        tools_menu.add_cascade(label="高级参数", menu=advanced_menu)
        advanced_menu.add_command(label="调整对比度...", command=self._show_contrast_dialog)
        advanced_menu.add_command(label="调整灵敏度...", command=self._show_sensitivity_dialog)
        advanced_menu.add_command(label="设置区块数限制...", command=self._show_block_limits_dialog)
        advanced_menu.add_command(label="调整边界边距...", command=self._show_border_margin_dialog)

        tools_menu.add_separator()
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

    def _create_control_panel(self) -> None:
        """创建优化的控制面板"""
        self.control_frame = tk.Frame(self.main_frame, width=280, bg="#f0f0f0")
        self.control_frame.pack(side=tk.LEFT, fill=tk.Y, padx=5, pady=5)
        self.control_frame.pack_propagate(False)

        # 文件导航区域
        self._create_navigation_section()

        # 文件列表
        self._create_file_list_section()

        # 分割模式
        self._create_split_mode_section()

        # 主要参数
        self._create_main_params_section()

        # 操作按钮
        self._create_action_buttons()

    def _create_navigation_section(self) -> None:
        """创建导航区域"""
        nav_frame = tk.LabelFrame(self.control_frame, text="文件导航", padx=8, pady=8,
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
        file_frame = tk.LabelFrame(self.control_frame, text="文件列表", padx=8, pady=8,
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

    def _create_split_mode_section(self) -> None:
        """创建分割模式区域"""
        mode_frame = tk.LabelFrame(self.control_frame, text="分割模式", padx=8, pady=8,
                                   font=("Arial", 10, "bold"))
        mode_frame.pack(fill=tk.X, pady=(0, 10))

        # 模式选择
        mode_buttons_frame = tk.Frame(mode_frame)
        mode_buttons_frame.pack(fill=tk.X, pady=(0, 8))

        tk.Radiobutton(mode_buttons_frame, text="均匀分割", variable=self.split_mode_var,
                       value=self.settings.SPLIT_MODE_UNIFORM, font=("Arial", 10),
                       command=self._on_split_mode_change).pack(side=tk.LEFT)

        tk.Radiobutton(mode_buttons_frame, text="智能分割", variable=self.split_mode_var,
                       value=self.settings.SPLIT_MODE_WAVE_BASED, font=("Arial", 10),
                       command=self._on_split_mode_change).pack(side=tk.LEFT, padx=(10, 0))

        # 功能开关
        options_frame = tk.Frame(mode_frame)
        options_frame.pack(fill=tk.X, pady=(0, 8))

        # 自动推荐
        auto_frame = tk.Frame(options_frame)
        auto_frame.pack(fill=tk.X, pady=(0, 4))

        tk.Checkbutton(auto_frame, text="自动推荐参数", variable=self.auto_recommend_var,
                       font=("Arial", 10), command=self._toggle_auto_recommend).pack(side=tk.LEFT)

        tk.Button(auto_frame, text="立即推荐", command=self._recommend_params,
                  font=("Arial", 9), width=10).pack(side=tk.RIGHT)

        # 方向增强开关
        enhancement_frame = tk.Frame(options_frame)
        enhancement_frame.pack(fill=tk.X)

        tk.Checkbutton(enhancement_frame, text="启用方向增强",
                       variable=self.directional_enhancement_var,
                       font=("Arial", 10),
                       command=self._toggle_directional_enhancement).pack(side=tk.LEFT)

        # 添加说明按钮
        tk.Button(enhancement_frame, text="?", command=self._show_enhancement_help,
                  font=("Arial", 8), width=3).pack(side=tk.RIGHT)

    def _create_main_params_section(self) -> None:
        """创建主要参数区域"""
        params_frame = tk.LabelFrame(self.control_frame, text="分割参数", padx=8, pady=8,
                                     font=("Arial", 10, "bold"))
        params_frame.pack(fill=tk.X, pady=(0, 10))

        # 行数
        self._create_param_row(params_frame, "行数:", self.rows_var, 1, 50, 1)

        # 列数
        self._create_param_row(params_frame, "列数:", self.cols_var, 1, 50, 1)

        # 间隙
        self._create_param_row(params_frame, "间隙 (%):", self.gap_percent_var, 0, 20, 0.5, is_float=True)

        # 线条粗细
        self._create_param_row(params_frame, "线条粗细:", self.line_thickness_var, 1, 5, 1)

    def _create_param_row(self, parent: tk.Widget, label: str, variable: tk.Variable,
                          min_val: float, max_val: float, increment: float, is_float: bool = False) -> None:
        """创建参数行"""
        row_frame = tk.Frame(parent)
        row_frame.pack(fill=tk.X, pady=4)

        # 标签
        tk.Label(row_frame, text=label, font=("Arial", 10), width=12, anchor=tk.W).pack(side=tk.LEFT)

        # 输入框
        if is_float:
            spinbox = tk.Spinbox(row_frame, from_=min_val, to=max_val, increment=increment,
                                 textvariable=variable, width=8, format="%.1f", font=("Arial", 10))
        else:
            spinbox = tk.Spinbox(row_frame, from_=int(min_val), to=int(max_val),
                                 textvariable=variable, width=8, font=("Arial", 10))

        spinbox.pack(side=tk.LEFT, padx=(0, 8))

        # 绑定实时更新事件
        spinbox.bind("<KeyRelease>", self._on_parameter_change)
        spinbox.bind("<FocusOut>", self._on_parameter_change)

        # 滑动条
        if is_float:
            scale = tk.Scale(row_frame, from_=min_val, to=max_val, resolution=increment,
                             orient=tk.HORIZONTAL, variable=variable, showvalue=0, length=120)
        else:
            scale = tk.Scale(row_frame, from_=int(min_val), to=int(max_val), resolution=1,
                             orient=tk.HORIZONTAL, variable=variable, showvalue=0, length=120)

        scale.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # 绑定实时更新事件
        scale.bind("<Motion>", self._on_parameter_change)
        scale.bind("<ButtonRelease-1>", self._on_parameter_change)

        # 绑定行列数变化事件
        if variable in [self.rows_var, self.cols_var]:
            scale.bind("<Motion>", self._on_row_col_change)
            scale.bind("<ButtonRelease-1>", self._on_row_col_change)
            spinbox.bind("<KeyRelease>", self._on_row_col_change)
            spinbox.bind("<FocusOut>", self._on_row_col_change)

    def _create_action_buttons(self) -> None:
        """创建操作按钮区域"""
        action_frame = tk.LabelFrame(self.control_frame, text="操作", padx=8, pady=8,
                                     font=("Arial", 10, "bold"))
        action_frame.pack(fill=tk.X)

        # 主要操作按钮
        tk.Button(action_frame, text="应用分割 (Enter)", command=self._apply_split,
                  font=("Arial", 11, "bold"), bg="#4CAF50", fg="white", height=2).pack(fill=tk.X, pady=(0, 6))

        # 次要操作按钮
        secondary_frame = tk.Frame(action_frame)
        secondary_frame.pack(fill=tk.X)

        tk.Button(secondary_frame, text="还原配置", command=self._restore_config,
                  font=("Arial", 10), width=12).pack(side=tk.LEFT, padx=(0, 4))

        tk.Button(secondary_frame, text="重置缩放", command=self._reset_zoom,
                  font=("Arial", 10), width=12).pack(side=tk.RIGHT, padx=(4, 0))

    def _create_image_panel(self) -> None:
        """创建图像显示面板"""
        self.canvas_frame = tk.Frame(self.main_frame, bg="white")
        self.canvas_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(5, 5), pady=5)

        self.canvas = tk.Canvas(self.canvas_frame, bg="gray90", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # 绑定事件
        self.canvas.bind("<Configure>", self._resize_image)
        self.canvas.bind("<Button-1>", self._canvas_click)
        self.canvas.bind("<MouseWheel>", self._on_mouse_wheel)
        self.canvas.bind("<Button-4>", self._on_mouse_wheel)
        self.canvas.bind("<Button-5>", self._on_mouse_wheel)
        self.canvas.bind("<ButtonPress-3>", self._start_pan)
        self.canvas.bind("<B3-Motion>", self._pan_image)
        self.canvas.bind("<ButtonRelease-3>", self._end_pan)

    def _setup_shortcuts(self) -> None:
        """设置快捷键"""
        self.root.bind("<Control-o>", lambda e: self._select_dataset())
        self.root.bind("<Control-s>", lambda e: self._save_labels())
        self.root.bind("<Control-q>", lambda e: self.root.quit())
        self.root.bind("<Left>", lambda e: self._prev_image())
        self.root.bind("<Right>", lambda e: self._next_image())
        self.root.bind("<Return>", lambda e: self._apply_split())
        self.root.bind("<Control-z>", lambda e: self._restore_config())
        self.root.bind("<r>", lambda e: self._reset_zoom())
        if self.debug_mode:
            self.root.bind("<d>", lambda e: self._toggle_debug_window())

    # 菜单栏对话框方法
    def _show_contrast_dialog(self) -> None:
        """显示对比度调整对话框"""
        self._show_parameter_dialog("对比度调整", "对比度:", self.contrast_var, 0.1, 3.0, 0.1, True)

    def _show_sensitivity_dialog(self) -> None:
        """显示灵敏度调整对话框"""
        self._show_parameter_dialog("灵敏度调整", "灵敏度:", self.sensitivity_var, 0.01, 1.0, 0.01, True)

    def _show_block_limits_dialog(self) -> None:
        """显示区块数限制对话框"""
        dialog = tk.Toplevel(self.root)
        dialog.title("区块数限制设置")
        dialog.geometry("350x200")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()

        tk.Label(dialog, text="设置自动推荐的区块数范围", font=("Arial", 12, "bold")).pack(pady=10)

        frame = tk.Frame(dialog)
        frame.pack(pady=10)

        tk.Label(frame, text="最小区块数:", font=("Arial", 10)).grid(row=0, column=0, padx=5, pady=5, sticky=tk.W)
        min_spinbox = tk.Spinbox(frame, from_=1, to=50, textvariable=self.min_block_count_var, width=10)
        min_spinbox.grid(row=0, column=1, padx=5, pady=5)

        tk.Label(frame, text="最大区块数:", font=("Arial", 10)).grid(row=1, column=0, padx=5, pady=5, sticky=tk.W)
        max_spinbox = tk.Spinbox(frame, from_=2, to=200, textvariable=self.max_block_count_var, width=10)
        max_spinbox.grid(row=1, column=1, padx=5, pady=5)

        btn_frame = tk.Frame(dialog)
        btn_frame.pack(pady=20)

        tk.Button(btn_frame, text="确定", command=dialog.destroy, width=10).pack(side=tk.LEFT, padx=5)
        tk.Button(btn_frame, text="取消", command=dialog.destroy, width=10).pack(side=tk.LEFT, padx=5)

    def _show_border_margin_dialog(self) -> None:
        """显示边界边距调整对话框"""
        self._show_parameter_dialog("边界边距调整", "边距 (像素):", self.border_margin_var, 0, 50, 1, False)

    def _show_parameter_dialog(self, title: str, label: str, variable: tk.Variable,
                               min_val: float, max_val: float, increment: float, is_float: bool) -> None:
        """显示参数调整对话框"""
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.geometry("300x150")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()

        tk.Label(dialog, text=label, font=("Arial", 10)).pack(pady=10)

        if is_float:
            spinbox = tk.Spinbox(dialog, from_=min_val, to=max_val, increment=increment,
                                 textvariable=variable, width=15, format="%.2f")
        else:
            spinbox = tk.Spinbox(dialog, from_=int(min_val), to=int(max_val),
                                 textvariable=variable, width=15)
        spinbox.pack(pady=5)

        btn_frame = tk.Frame(dialog)
        btn_frame.pack(pady=20)

        tk.Button(btn_frame, text="确定", command=dialog.destroy, width=10).pack(side=tk.LEFT, padx=5)
        tk.Button(btn_frame, text="取消", command=dialog.destroy, width=10).pack(side=tk.LEFT, padx=5)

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
Space     - 应用分割
Ctrl+Z    - 还原配置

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

版本: 2.0
功能: 智能分割太阳能电池板阵列标注

主要特性：
• 均匀分割和智能波峰分割
• 自动参数推荐
• 实时预览
• 批量处理
• 调试模式支持

开发团队版权所有
"""
        messagebox.showinfo("关于", about_text)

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
        self.params_info_var.set(f"参数: {rows}x{cols}, 间隙:{gap}%, {mode}模式")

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
        """推荐参数"""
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

            # 推荐参数（传递方向增强设置）
            rows, cols, wave_data = self.wave_analyzer.analyze_with_perspective_correction(
                gray, points,
                contrast_factor=self.contrast_var.get(),
                min_blocks=self.min_block_count_var.get(),
                max_blocks=self.max_block_count_var.get(),
                sensitivity=self.sensitivity_var.get(),
                border_margin=self.border_margin_var.get(),
                split_mode=self.split_settings.mode,
                enable_directional_enhancement=self.split_settings.enable_directional_enhancement  # 新增参数
            )

            # 设置推荐参数
            self.rows_var.set(rows)
            self.cols_var.set(cols)

            # 保存波峰数据用于智能分割
            self.current_wave_data = wave_data

            # 更新预览
            self._update_preview()

            mode_name = "智能波峰" if self.split_settings.mode == self.settings.SPLIT_MODE_WAVE_BASED else "透视矫正"
            enhancement_status = "方向增强" if self.split_settings.enable_directional_enhancement else "基础检测"
            margin = self.border_margin_var.get()
            self.status_var.set(f"{mode_name}参数推荐: {rows}行x{cols}列 (边距:{margin}px, {enhancement_status})")
            self._update_status_info()

        except Exception as e:
            self.status_var.set(f"参数推荐失败: {str(e)}")
            print(f"参数推荐错误: {str(e)}")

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

    def _apply_split(self) -> None:
        """应用分割"""
        if not self.preview_polygons:
            self.status_var.set("没有预览分割结果可应用")
            return

        if not self.current_labels:
            self.status_var.set("没有标注数据可修改")
            return

        if self.selected_polygon_idx != -1:
            # 备份当前状态
            if not self.original_config:
                self.original_config = json.loads(json.dumps(self.current_labels))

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
            self.status_var.set("分割已应用并保存")
        else:
            self.status_var.set("未选择区域，无法应用分割")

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

    def _debug_callback(self, h_proj, v_proj, h_internal_peaks, v_internal_peaks,
                        h_boundary_peaks, v_boundary_peaks, corrected_img, h_enhanced, v_enhanced,
                        wave_data, border_margin):
        """调试回调函数"""
        if self.debug_window and self.debug_window.is_visible:
            self.debug_window.display_wave_analysis(
                h_proj, v_proj, h_internal_peaks, v_internal_peaks,
                h_boundary_peaks, v_boundary_peaks, corrected_img, h_enhanced, v_enhanced,
                wave_data, border_margin)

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
        """在canvas上绘制矢量化的网格线"""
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

                if len(canvas_points) >= 6:  # 至少3个点
                    color = "#00FF00" if i == self.selected_polygon_idx else "#0000FF"  # 绿色选中，蓝色未选中

                    # 绘制多边形边框
                    item = self.canvas.create_polygon(canvas_points, outline=color,
                                                      fill="", width=line_thickness)
                    self.grid_canvas_items.append(item)

        # 绘制预览分割网格
        for poly in self.preview_polygons:
            points = poly["points"]
            canvas_points = []

            for point in points:
                canvas_x, canvas_y = self.coordinate_converter.image_to_canvas(point[0], point[1])
                canvas_points.extend([canvas_x, canvas_y])

            if len(canvas_points) >= 6:  # 至少3个点
                # 绘制分割网格（橙色）
                item = self.canvas.create_polygon(canvas_points, outline="#FFA500",
                                                  fill="", width=line_thickness)
                self.grid_canvas_items.append(item)

    def _resize_image(self, event: Optional[tk.Event] = None) -> None:
        """窗口大小改变时重新显示图像"""
        if self.current_image is not None:
            self._display_image()

    def _canvas_click(self, event: tk.Event) -> None:
        """画布点击事件"""
        if not self.current_labels:
            return

        # 转换坐标
        img_x, img_y = self.coordinate_converter.canvas_to_image(event.x, event.y)

        # 检查是否点击在多边形内
        selected = False
        for i, shape in enumerate(self.current_labels.get("shapes", [])):
            if shape["shape_type"] == "polygon":
                points = np.array(shape["points"], dtype=np.int32)
                if cv2.pointPolygonTest(points, (img_x, img_y), False) >= 0:
                    if self.selected_polygon_idx != i:
                        self.selected_polygon_idx = i
                        self.status_var.set(f"已选择区域: {shape['label']}")

                        # 如果启用了自动推荐，更新参数
                        if self.auto_recommend_var.get():
                            self._recommend_params()
                        else:
                            self._update_preview()
                    selected = True
                    break

        if not selected and self.selected_polygon_idx != -1:
            # 清除选择
            self.selected_polygon_idx = -1
            self.preview_polygons = []
            self.status_var.set("未选择任何区域")
            self._display_image()

    # 鼠标交互事件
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
