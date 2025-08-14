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
    """主窗口类"""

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

    def _setup_window(self) -> None:
        """设置主窗口"""
        self.root.title("阵列分割标注工具 - 增强版")
        self.root.geometry(self.settings.window_geometry)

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
        self.border_percent_var = tk.DoubleVar(value=self.settings.default_border_percent)

        # 功能开关
        self.auto_recommend_var = tk.BooleanVar(value=self.split_settings.use_auto_recommend)
        self.split_mode_var = tk.StringVar(value=self.split_settings.mode)

        # 状态信息
        self.status_var = tk.StringVar(value="就绪")

        # 存储手动设置的参数
        self.manual_params: Dict[str, Any] = {
            'rows': self.settings.default_rows,
            'cols': self.settings.default_cols,
            'gap': self.settings.default_gap_percent
        }

    def _setup_ui(self) -> None:
        """设置用户界面"""
        # 创建主框架
        self.main_frame = tk.Frame(self.root)
        self.main_frame.pack(fill=tk.BOTH, expand=True)

        # 左侧控制面板
        self._create_control_panel()

        # 右侧图像显示区域
        self._create_image_panel()

    def _create_control_panel(self) -> None:
        """创建控制面板"""
        self.control_frame = tk.Frame(self.main_frame, width=self.settings.control_panel_width,
                                      padx=10, pady=10)
        self.control_frame.pack(side=tk.LEFT, fill=tk.Y)

        # 文件操作区域
        self._create_file_section()

        # 图像导航区域
        self._create_navigation_section()

        # 文件列表
        self._create_file_list_section()

        # 分割模式选择
        self._create_split_mode_section()

        # 分割参数设置
        self._create_split_params_section()

        # 自动参数控制
        self._create_auto_params_section()

        # 操作按钮
        self._create_action_section()

        # 帮助信息
        self._create_help_section()

        # 状态信息
        self._create_status_section()

    def _create_file_section(self) -> None:
        """创建文件操作区域"""
        file_frame = tk.LabelFrame(self.control_frame, text="文件操作", padx=5, pady=5)
        file_frame.pack(fill=tk.X, pady=5)

        tk.Button(file_frame, text="选择图像目录", command=self._select_dataset).pack(fill=tk.X, pady=2)
        tk.Button(file_frame, text="选择标注目录", command=self._select_label_path).pack(fill=tk.X, pady=2)

    def _create_navigation_section(self) -> None:
        """创建导航区域"""
        nav_frame = tk.LabelFrame(self.control_frame, text="图像导航", padx=5, pady=5)
        nav_frame.pack(fill=tk.X, pady=5)

        btn_frame = tk.Frame(nav_frame)
        btn_frame.pack(fill=tk.X)
        tk.Button(btn_frame, text="上一张 (←)", command=self._prev_image).pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Button(btn_frame, text="下一张 (→)", command=self._next_image).pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.file_info_frame = tk.Frame(nav_frame)
        self.file_info_frame.pack(fill=tk.X, pady=2)

        self.file_label = tk.Label(self.file_info_frame, text="当前文件: 无", anchor=tk.W)
        self.file_label.pack(fill=tk.X)

        self.file_idx_label = tk.Label(self.file_info_frame, text="0/0", anchor=tk.W)
        self.file_idx_label.pack(fill=tk.X)

    def _create_file_list_section(self) -> None:
        """创建文件列表区域"""
        file_list_frame = tk.LabelFrame(self.control_frame, text="文件列表", padx=5, pady=5)
        file_list_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        self.file_listbox = tk.Listbox(file_list_frame)
        self.file_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.file_listbox.bind('<<ListboxSelect>>', self._on_file_select)

        scrollbar = tk.Scrollbar(file_list_frame, orient="vertical")
        scrollbar.config(command=self.file_listbox.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.file_listbox.config(yscrollcommand=scrollbar.set)

    def _create_split_mode_section(self) -> None:
        """创建分割模式选择区域"""
        mode_frame = tk.LabelFrame(self.control_frame, text="分割模式", padx=5, pady=5)
        mode_frame.pack(fill=tk.X, pady=5)

        # 模式选择
        tk.Radiobutton(mode_frame, text="均匀分割", variable=self.split_mode_var,
                       value=self.settings.SPLIT_MODE_UNIFORM,
                       command=self._on_split_mode_change).pack(anchor=tk.W)

        tk.Radiobutton(mode_frame, text="智能波峰分割", variable=self.split_mode_var,
                       value=self.settings.SPLIT_MODE_WAVE_BASED,
                       command=self._on_split_mode_change).pack(anchor=tk.W)

        # 自动推荐开关
        auto_frame = tk.Frame(mode_frame)
        auto_frame.pack(fill=tk.X, pady=2)
        tk.Checkbutton(auto_frame, text="启用自动参数推荐", variable=self.auto_recommend_var,
                       command=self._toggle_auto_recommend).pack(side=tk.LEFT)
        tk.Button(auto_frame, text="推荐", command=self._recommend_params).pack(side=tk.RIGHT)

        # 调试模式开关（如果启用）
        if self.debug_mode:
            debug_frame = tk.Frame(mode_frame)
            debug_frame.pack(fill=tk.X, pady=2)
            tk.Checkbutton(debug_frame, text="显示调试窗口",
                           command=self._toggle_debug_window).pack(side=tk.LEFT)

    def _create_split_params_section(self) -> None:
        """创建分割参数区域"""
        params_frame = tk.LabelFrame(self.control_frame, text="分割参数", padx=5, pady=5)
        params_frame.pack(fill=tk.X, pady=5)

        # 行数设置
        self._create_param_control(params_frame, "行数:", self.rows_var, 1, 100, 1, 20)

        # 列数设置
        self._create_param_control(params_frame, "列数:", self.cols_var, 1, 100, 1, 20)

        # 间隙设置
        self._create_param_control(params_frame, "间隙(%):", self.gap_percent_var, 0, 20, 0.5, 20, is_float=True)

        # 线条粗细设置
        self._create_param_control(params_frame, "线条粗细:", self.line_thickness_var, 1, 10, 1, 10)

    def _create_param_control(self, parent: tk.Widget, label: str, variable: tk.Variable,
                              min_val: float, max_val: float, increment: float, scale_max: float,
                              is_float: bool = False) -> None:
        """创建参数控制组件"""
        frame = tk.Frame(parent)
        frame.pack(fill=tk.X, pady=2)

        tk.Label(frame, text=label).pack(side=tk.LEFT)

        # Spinbox
        if is_float:
            spinbox = tk.Spinbox(frame, from_=min_val, to=max_val, increment=increment,
                                 textvariable=variable, width=5, format="%.1f")
        else:
            spinbox = tk.Spinbox(frame, from_=int(min_val), to=int(max_val),
                                 textvariable=variable, width=5)

        spinbox.pack(side=tk.LEFT, padx=5)
        spinbox.bind("<KeyRelease>", self._update_preview)
        spinbox.bind("<ButtonRelease-1>", self._update_preview)

        # Scale
        if is_float:
            scale = tk.Scale(frame, from_=min_val, to=scale_max, resolution=increment,
                             orient=tk.HORIZONTAL, variable=variable, showvalue=0)
        else:
            scale = tk.Scale(frame, from_=int(min_val), to=int(scale_max), resolution=1,
                             orient=tk.HORIZONTAL, variable=variable, showvalue=0)

        scale.pack(side=tk.LEFT, fill=tk.X, expand=True)
        scale.bind("<ButtonRelease-1>", self._update_preview)

        # 如果是行列数，绑定变化事件
        if variable in [self.rows_var, self.cols_var]:
            scale.bind("<ButtonRelease-1>", self._on_row_col_change)
            spinbox.bind("<KeyRelease>", self._on_row_col_change)

    def _create_auto_params_section(self) -> None:
        """创建自动参数控制区域"""
        auto_params_frame = tk.LabelFrame(self.control_frame, text="自动参数控制", padx=5, pady=5)
        auto_params_frame.pack(fill=tk.X, pady=5)

        # 对比度
        self._create_param_control(auto_params_frame, "对比度:", self.contrast_var, 0.1, 3.0, 0.1, 3.0, True)

        # 最小区块数
        min_frame = tk.Frame(auto_params_frame)
        min_frame.pack(fill=tk.X, pady=2)
        tk.Label(min_frame, text="最小区块数:").pack(side=tk.LEFT)
        tk.Spinbox(min_frame, from_=1, to=50, textvariable=self.min_block_count_var, width=5).pack(side=tk.LEFT, padx=5)

        # 最大区块数
        max_frame = tk.Frame(auto_params_frame)
        max_frame.pack(fill=tk.X, pady=2)
        tk.Label(max_frame, text="最大区块数:").pack(side=tk.LEFT)
        tk.Spinbox(max_frame, from_=2, to=200, textvariable=self.max_block_count_var, width=5).pack(side=tk.LEFT,
                                                                                                    padx=5)

        # 灵敏度
        self._create_param_control(auto_params_frame, "灵敏度:", self.sensitivity_var, 0.01, 1, 0.01, 1, True)

        # 边界忽略百分比
        self._create_param_control(auto_params_frame, "边界忽略(%):", self.border_percent_var, 0, 0.3, 0.01, 0.3, True)

    def _create_action_section(self) -> None:
        """创建操作按钮区域"""
        action_frame = tk.LabelFrame(self.control_frame, text="操作", padx=5, pady=5)
        action_frame.pack(fill=tk.X, pady=5)

        tk.Button(action_frame, text="应用分割 (Space)", command=self._apply_split).pack(fill=tk.X, pady=2)
        tk.Button(action_frame, text="还原配置 (Ctrl+Z)", command=self._restore_config).pack(fill=tk.X, pady=2)
        tk.Button(action_frame, text="重置缩放 (R)", command=self._reset_zoom).pack(fill=tk.X, pady=2)

    def _create_help_section(self) -> None:
        """创建帮助信息区域"""
        help_frame = tk.LabelFrame(self.control_frame, text="操作说明", padx=5, pady=5)
        help_frame.pack(fill=tk.X, pady=5)

        help_text = [
            "• 鼠标滚轮: 放大/缩小",
            "• 右键拖动: 平移图像",
            "• 点击区域: 选择多边形",
            "• Space: 应用分割",
            "• R: 重置缩放",
            "• Ctrl+Z: 还原配置"
        ]

        for text in help_text:
            tk.Label(help_frame, text=text, anchor=tk.W, font=("Arial", 8)).pack(fill=tk.X)

    def _create_status_section(self) -> None:
        """创建状态信息区域"""
        status_frame = tk.Frame(self.control_frame)
        status_frame.pack(fill=tk.X, pady=5, side=tk.BOTTOM)
        tk.Label(status_frame, textvariable=self.status_var, anchor=tk.W,
                 relief=tk.SUNKEN, padx=5).pack(fill=tk.X)

    def _create_image_panel(self) -> None:
        """创建图像显示面板"""
        self.canvas_frame = tk.Frame(self.main_frame)
        self.canvas_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(self.canvas_frame, bg="gray")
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
        self.root.bind("<Left>", lambda e: self._prev_image())
        self.root.bind("<Right>", lambda e: self._next_image())
        self.root.bind("<space>", lambda e: self._apply_split())
        self.root.bind("<Control-s>", lambda e: self._save_labels())
        self.root.bind("<Control-z>", lambda e: self._restore_config())
        self.root.bind("<r>", lambda e: self._reset_zoom())
        if self.debug_mode:
            self.root.bind("<d>", lambda e: self._toggle_debug_window())

    # 事件处理方法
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

    def _load_current_image(self) -> None:
        """加载当前图像"""
        if not self.image_files:
            return

        image_filename = self.image_files[self.current_image_idx]
        self.current_image = self.file_manager.load_image(image_filename)

        if self.current_image is not None:
            # 更新界面信息
            self.file_label.config(text=f"当前文件: {image_filename}")
            self.file_idx_label.config(text=f"{self.current_image_idx + 1}/{len(self.image_files)}")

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

            # 修复：将边界忽略参数传递给波形分析器
            self.wave_analyzer._current_border_percent = self.border_percent_var.get()

            # 波形分析
            rows, cols, wave_data = self.wave_analyzer.analyze_with_perspective_correction(
                gray, points,
                contrast_factor=self.contrast_var.get(),
                min_blocks=self.min_block_count_var.get(),
                max_blocks=self.max_block_count_var.get(),
                sensitivity=self.sensitivity_var.get(),
                split_mode=self.split_settings.mode
            )

            # 设置推荐参数
            self.rows_var.set(rows)
            self.cols_var.set(cols)

            # 保存波峰数据用于智能分割
            self.current_wave_data = wave_data

            # 更新预览
            self._update_preview()

            mode_name = "智能波峰" if self.split_settings.mode == self.settings.SPLIT_MODE_WAVE_BASED else "透视矫正"
            self.status_var.set(f"{mode_name}参数推荐: {rows}行 x {cols}列")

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
                        h_boundary_peaks, v_boundary_peaks, corrected_img, h_enhanced, v_enhanced, wave_data):
        """
        修复版：调试回调函数，传递正确的参数
        """
        if self.debug_window and self.debug_window.is_visible:
            self.debug_window.display_wave_analysis(
                h_proj, v_proj, h_internal_peaks, v_internal_peaks,
                h_boundary_peaks, v_boundary_peaks, corrected_img, h_enhanced, v_enhanced, wave_data)

    # 图像显示相关方法
    def _display_image(self) -> None:
        """显示图像"""
        if self.current_image is None:
            return

        # 创建副本用于绘制
        display_img = self.current_image.copy()
        line_thickness = self.line_thickness_var.get()

        # 绘制标注
        if self.current_labels:
            for i, shape in enumerate(self.current_labels.get("shapes", [])):
                if shape["shape_type"] == "polygon":
                    points = np.array(shape["points"], dtype=np.int32)
                    color = (0, 255, 0) if i == self.selected_polygon_idx else (0, 0, 255)
                    cv2.polylines(display_img, [points], True, color, max(1, line_thickness))

        # 绘制预览多边形
        for poly in self.preview_polygons:
            points = np.array(poly["points"], dtype=np.int32)
            cv2.polylines(display_img, [points], True, (255, 165, 0), max(1, line_thickness - 1))

        # 显示缩放后的图像
        self._display_scaled_image(display_img)

    def _display_scaled_image(self, img: np.ndarray) -> None:
        """显示缩放后的图像"""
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
        background = np.ones((canvas_height, canvas_width, 3), dtype=np.uint8) * 200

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
