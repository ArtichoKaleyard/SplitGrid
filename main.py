import os
import json
import cv2
import numpy as np
import tkinter as tk
from tkinter import filedialog, ttk, messagebox
from PIL import Image, ImageTk
import shutil
from datetime import datetime
from scipy.signal import find_peaks
from typing import List, Dict, Any, Tuple, Optional, Union, cast
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib
from matplotlib import font_manager
import platform

# 配置matplotlib支持中文显示
def configure_matplotlib_fonts():
    # 检测操作系统类型并设置合适的中文字体
    system = platform.system()
    if system == 'Windows':
        font_list = ['Microsoft YaHei', 'SimHei']
    elif system == 'Darwin':  # macOS
        font_list = ['PingFang SC', 'STHeiti']
    else:  # Linux等其他系统
        font_list = ['WenQuanYi Micro Hei', 'Droid Sans Fallback']

    # 尝试设置字体
    font_found = False
    for font_name in font_list:
        try:
            # 检查字体是否可用
            font_path = font_manager.findfont(font_manager.FontProperties(family=font_name))
            if os.path.exists(font_path):
                matplotlib.rcParams['font.family'] = font_name
                matplotlib.rcParams['axes.unicode_minus'] = False  # 解决负号显示问题
                print(f"已设置matplotlib字体: {font_name}")
                font_found = True
                break
        except Exception as e:
            print(f"尝试设置字体 {font_name} 失败: {e}")

    if not font_found:
        print("警告: 未找到合适的中文字体，可能导致中文显示异常")

# 启动时配置字体
configure_matplotlib_fonts()

class MatrixSplitTool:
    def __init__(self, root: tk.Tk, debug_mode: bool = False):
        self.root = root
        self.root.title("阵列分割标注工具")
        self.root.geometry("1400x900")

        # 调试模式标志
        self.debug_mode = debug_mode
        self.debug_window = None
        self.debug_canvas = None

        # 数据存储
        self.dataset_path: str = ""
        self.label_path: str = ""
        self.image_files: List[str] = []
        self.current_image_idx: int = 0
        self.current_image: Optional[np.ndarray] = None
        self.current_labels: Optional[Dict[str, Any]] = None
        self.selected_polygon_idx: int = -1
        self.preview_polygons: List[Dict[str, Any]] = []
        self.original_config: Dict[str, Any] = {}  # 用于存储初始配置

        # 分割参数
        self.rows_var = tk.IntVar(value=2)
        self.cols_var = tk.IntVar(value=2)
        self.gap_percent_var = tk.DoubleVar(value=5.0)  # 间隙百分比
        self.line_thickness_var = tk.IntVar(value=2)    # 预览线条粗细

        # 自动推荐参数
        self.contrast_var = tk.DoubleVar(value=1.0)       # 对比度增强因子
        self.min_block_count_var = tk.IntVar(value=2)     # 最小期望区块数
        self.max_block_count_var = tk.IntVar(value=100)    # 最大期望区块数
        self.sensitivity_var = tk.DoubleVar(value=0.5)   # 灵敏度阈值
        self.border_percent_var = tk.DoubleVar(value=0.02) # 边界忽略百分比

        # 存储手动设置的参数，用于在自动推荐后恢复
        self.manual_params: Dict[str, Union[int, float]] = {
            'rows': 2,
            'cols': 2,
            'gap': 5.0
        }

        # 自动推荐参数开关
        self.auto_recommend_var = tk.BooleanVar(value=False)

        # 图像缩放参数
        self.zoom_factor: float = 1.0
        self.pan_start_x: int = 0
        self.pan_start_y: int = 0
        self.pan_offset_x: int = 0
        self.pan_offset_y: int = 0
        self.is_panning: bool = False

        # 用于坐标转换的变量
        self.scale_factor: float = 1.0
        self.offset_x: int = 0
        self.offset_y: int = 0

        # 图像显示对象
        self.tk_image: Optional[ImageTk.PhotoImage] = None

        # 设置UI
        self.setup_ui()

        # 设置快捷键
        self.setup_shortcuts()

        # 创建备份文件夹
        self.backup_folder: str = ""

        # 如果启用调试模式，创建调试窗口
        if self.debug_mode:
            self.create_debug_window()

    def create_debug_window(self) -> None:
        """创建调试窗口，用于显示波形分析图"""
        self.debug_window = tk.Toplevel(self.root)
        self.debug_window.title("波形分析调试窗口")
        self.debug_window.geometry("800x600")

        # 创建一个Figure和子图
        self.debug_fig = Figure(figsize=(8, 6), dpi=100)
        self.h_subplot = self.debug_fig.add_subplot(211)  # 上半部分显示水平投影
        self.v_subplot = self.debug_fig.add_subplot(212)  # 下半部分显示垂直投影

        # 创建Canvas
        self.debug_canvas = FigureCanvasTkAgg(self.debug_fig, master=self.debug_window)
        self.debug_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        # 添加关闭时的处理
        self.debug_window.protocol("WM_DELETE_WINDOW", self.on_debug_window_close)

    def on_debug_window_close(self) -> None:
        """处理调试窗口关闭事件"""
        self.debug_window.withdraw()  # 隐藏而不是销毁，以便可以再次显示

    def show_debug_waves(self, h_proj: np.ndarray, v_proj: np.ndarray,
                         h_waves: List[Tuple[int, int]], v_waves: List[Tuple[int, int]],
                         h_threshold: float, v_threshold: float) -> None:
        """在调试窗口中显示波形分析图"""
        if not self.debug_mode or self.debug_window is None:
            return

        # 确保调试窗口可见
        self.debug_window.deiconify()

        # 清除旧图
        self.h_subplot.clear()
        self.v_subplot.clear()

        # 绘制水平投影及其波形
        x_range = np.arange(len(h_proj))
        self.h_subplot.plot(x_range, h_proj)
        self.h_subplot.axhline(y=h_threshold, color='r', linestyle='-', alpha=0.3, label="阈值线")

        # 标记波形
        for i, (start, end) in enumerate(h_waves):
            self.h_subplot.axvspan(start, end, color='green', alpha=0.2)
            self.h_subplot.text((start + end) / 2, max(h_proj) * 0.9, f"波{i+1}",
                                horizontalalignment='center', color='green')

        self.h_subplot.set_title(f"水平投影 (发现{len(h_waves)}个波)")
        self.h_subplot.legend()

        # 绘制垂直投影及其波形
        x_range = np.arange(len(v_proj))
        self.v_subplot.plot(x_range, v_proj)
        self.v_subplot.axhline(y=v_threshold, color='r', linestyle='-', alpha=0.3, label="阈值线")

        # 标记波形
        for i, (start, end) in enumerate(v_waves):
            self.v_subplot.axvspan(start, end, color='blue', alpha=0.2)
            self.v_subplot.text((start + end) / 2, max(v_proj) * 0.9, f"波{i+1}",
                                horizontalalignment='center', color='blue')

        self.v_subplot.set_title(f"垂直投影 (发现{len(v_waves)}个波)")
        self.v_subplot.legend()

        # 更新画布
        self.debug_fig.tight_layout()
        self.debug_canvas.draw()

    def setup_shortcuts(self) -> None:
        """设置快捷键"""
        self.root.bind("<Left>", lambda e: self.prev_image())
        self.root.bind("<Right>", lambda e: self.next_image())
        self.root.bind("<space>", lambda e: self.apply_split())
        self.root.bind("<Control-s>", lambda e: self.save_labels())
        self.root.bind("<Control-z>", lambda e: self.restore_config())
        self.root.bind("<r>", lambda e: self.reset_zoom())
        self.root.bind("<d>", lambda e: self.toggle_debug_mode())

    def toggle_debug_mode(self, event=None) -> None:
        """切换调试模式"""
        self.debug_mode = not self.debug_mode
        if self.debug_mode and self.debug_window is None:
            self.create_debug_window()
        elif self.debug_mode and self.debug_window is not None:
            self.debug_window.deiconify()  # 显示窗口
        elif not self.debug_mode and self.debug_window is not None:
            self.debug_window.withdraw()  # 隐藏窗口

        status = "开启" if self.debug_mode else "关闭"
        self.status_var.set(f"调试模式已{status}")

    def setup_ui(self) -> None:
        # 创建主框架
        self.main_frame = tk.Frame(self.root)
        self.main_frame.pack(fill=tk.BOTH, expand=True)

        # 左侧控制面板
        self.control_frame = tk.Frame(self.main_frame, width=300, padx=10, pady=10)
        self.control_frame.pack(side=tk.LEFT, fill=tk.Y)

        # 文件操作区域
        file_frame = tk.LabelFrame(self.control_frame, text="文件操作", padx=5, pady=5)
        file_frame.pack(fill=tk.X, pady=5)

        tk.Button(file_frame, text="选择图像目录", command=self.select_dataset).pack(fill=tk.X, pady=2)
        tk.Button(file_frame, text="选择标注目录", command=self.select_label_path).pack(fill=tk.X, pady=2)

        # 图像导航
        nav_frame = tk.LabelFrame(self.control_frame, text="图像导航", padx=5, pady=5)
        nav_frame.pack(fill=tk.X, pady=5)

        btn_frame = tk.Frame(nav_frame)
        btn_frame.pack(fill=tk.X)
        tk.Button(btn_frame, text="上一张 (←)", command=self.prev_image).pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Button(btn_frame, text="下一张 (→)", command=self.next_image).pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.file_info_frame = tk.Frame(nav_frame)
        self.file_info_frame.pack(fill=tk.X, pady=2)

        self.file_label = tk.Label(self.file_info_frame, text="当前文件: 无", anchor=tk.W)
        self.file_label.pack(fill=tk.X)

        self.file_idx_label = tk.Label(self.file_info_frame, text="0/0", anchor=tk.W)
        self.file_idx_label.pack(fill=tk.X)

        # 文件列表
        file_list_frame = tk.LabelFrame(self.control_frame, text="文件列表", padx=5, pady=5)
        file_list_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        self.file_listbox = tk.Listbox(file_list_frame)
        self.file_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.file_listbox.bind('<<ListboxSelect>>', self.on_file_select)

        scrollbar = tk.Scrollbar(file_list_frame, orient="vertical")
        scrollbar.config(command=self.file_listbox.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.file_listbox.config(yscrollcommand=scrollbar.set)

        # 分割参数设置区域
        params_frame = tk.LabelFrame(self.control_frame, text="分割参数", padx=5, pady=5)
        params_frame.pack(fill=tk.X, pady=5)

        # 自动推荐参数开关
        auto_frame = tk.Frame(params_frame)
        auto_frame.pack(fill=tk.X, pady=2)
        tk.Checkbutton(auto_frame, text="启用自动参数推荐", variable=self.auto_recommend_var,
                       command=self.toggle_auto_recommend).pack(side=tk.LEFT)
        tk.Button(auto_frame, text="推荐参数", command=self.recommend_params).pack(side=tk.RIGHT)

        # 调试模式开关
        debug_frame = tk.Frame(params_frame)
        debug_frame.pack(fill=tk.X, pady=2)
        debug_chk = tk.Checkbutton(debug_frame, text="调试模式 (D)",
                                   command=self.toggle_debug_mode)
        debug_chk.pack(side=tk.LEFT)
        if self.debug_mode:
            debug_chk.select()

        # 行数设置
        row_frame = tk.Frame(params_frame)
        row_frame.pack(fill=tk.X, pady=2)
        tk.Label(row_frame, text="行数:").pack(side=tk.LEFT)
        row_spin = tk.Spinbox(row_frame, from_=1, to=100, textvariable=self.rows_var, width=5,
                              command=self.on_row_col_change)
        row_spin.pack(side=tk.LEFT, padx=5)
        row_spin.bind("<KeyRelease>", self.update_preview)
        row_spin.bind("<ButtonRelease-1>", self.update_preview)

        # 行数滑块
        row_scale = tk.Scale(row_frame, from_=1, to=20, resolution=1, orient=tk.HORIZONTAL,
                             variable=self.rows_var, showvalue=0, command=self.on_row_col_change)
        row_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)
        row_scale.bind("<ButtonRelease-1>", self.update_preview)

        # 列数设置
        col_frame = tk.Frame(params_frame)
        col_frame.pack(fill=tk.X, pady=2)
        tk.Label(col_frame, text="列数:").pack(side=tk.LEFT)
        col_spin = tk.Spinbox(col_frame, from_=1, to=100, textvariable=self.cols_var, width=5,
                              command=self.on_row_col_change)
        col_spin.pack(side=tk.LEFT, padx=5)
        col_spin.bind("<KeyRelease>", self.update_preview)
        col_spin.bind("<ButtonRelease-1>", self.update_preview)

        # 列数滑块
        col_scale = tk.Scale(col_frame, from_=1, to=20, orient=tk.HORIZONTAL,
                             variable=self.cols_var, showvalue=0, command=self.on_row_col_change)
        col_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)
        col_scale.bind("<ButtonRelease-1>", self.update_preview)

        # 间隙设置
        gap_frame = tk.Frame(params_frame)
        gap_frame.pack(fill=tk.X, pady=2)
        tk.Label(gap_frame, text="间隙(%):").pack(side=tk.LEFT)
        gap_spin = tk.Spinbox(gap_frame, from_=0, to=20, increment=0.5,
                              textvariable=self.gap_percent_var, width=5)
        gap_spin.pack(side=tk.LEFT, padx=5)
        gap_spin.bind("<KeyRelease>", self.update_preview)
        gap_spin.bind("<ButtonRelease-1>", self.update_preview)

        gap_scale = tk.Scale(gap_frame, from_=0, to=20, resolution=0.5, orient=tk.HORIZONTAL,
                             variable=self.gap_percent_var, showvalue=0)
        gap_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)
        gap_scale.bind("<ButtonRelease-1>", self.update_preview)

        # 线条粗细设置
        line_frame = tk.Frame(params_frame)
        line_frame.pack(fill=tk.X, pady=2)
        tk.Label(line_frame, text="线条粗细:").pack(side=tk.LEFT)
        line_spin = tk.Spinbox(line_frame, from_=1, to=10, textvariable=self.line_thickness_var, width=5)
        line_spin.pack(side=tk.LEFT, padx=5)
        line_spin.bind("<KeyRelease>", self.update_preview)
        line_spin.bind("<ButtonRelease-1>", self.update_preview)

        line_scale = tk.Scale(line_frame, from_=1, to=10, resolution=1, orient=tk.HORIZONTAL,
                              variable=self.line_thickness_var, showvalue=0)
        line_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)
        line_scale.bind("<ButtonRelease-1>", self.update_preview)

        # 自动参数设置
        auto_params_frame = tk.LabelFrame(self.control_frame, text="自动参数控制", padx=5, pady=5)
        auto_params_frame.pack(fill=tk.X, pady=5)

        # 对比度设置
        contrast_frame = tk.Frame(auto_params_frame)
        contrast_frame.pack(fill=tk.X, pady=2)
        tk.Label(contrast_frame, text="对比度:").pack(side=tk.LEFT)
        contrast_spin = tk.Spinbox(contrast_frame, from_=0.1, to=3.0, increment=0.1,
                                   textvariable=self.contrast_var, width=5)
        contrast_spin.pack(side=tk.LEFT, padx=5)

        contrast_scale = tk.Scale(contrast_frame, from_=0.1, to=3.0, resolution=0.1, orient=tk.HORIZONTAL,
                                  variable=self.contrast_var, showvalue=0)
        contrast_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # 最小区块数
        min_block_frame = tk.Frame(auto_params_frame)
        min_block_frame.pack(fill=tk.X, pady=2)
        tk.Label(min_block_frame, text="最小区块数:").pack(side=tk.LEFT)
        min_block_spin = tk.Spinbox(min_block_frame, from_=1, to=50,
                                    textvariable=self.min_block_count_var, width=5)
        min_block_spin.pack(side=tk.LEFT, padx=5)

        # 最大区块数
        max_block_frame = tk.Frame(auto_params_frame)
        max_block_frame.pack(fill=tk.X, pady=2)
        tk.Label(max_block_frame, text="最大区块数:").pack(side=tk.LEFT)
        max_block_spin = tk.Spinbox(max_block_frame, from_=2, to=200,
                                    textvariable=self.max_block_count_var, width=5)
        max_block_spin.pack(side=tk.LEFT, padx=5)

        # 灵敏度设置
        sensitivity_frame = tk.Frame(auto_params_frame)
        sensitivity_frame.pack(fill=tk.X, pady=2)
        tk.Label(sensitivity_frame, text="灵敏度:").pack(side=tk.LEFT)
        sensitivity_spin = tk.Spinbox(sensitivity_frame, from_=0.01, to=1, increment=0.01,
                                      textvariable=self.sensitivity_var, width=5)
        sensitivity_spin.pack(side=tk.LEFT, padx=5)

        sensitivity_scale = tk.Scale(sensitivity_frame, from_=0.01, to=1, resolution=0.01, orient=tk.HORIZONTAL,
                                     variable=self.sensitivity_var, showvalue=0)
        sensitivity_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # 边界忽略百分比
        border_frame = tk.Frame(auto_params_frame)
        border_frame.pack(fill=tk.X, pady=2)
        tk.Label(border_frame, text="边界忽略(%):").pack(side=tk.LEFT)
        border_spin = tk.Spinbox(border_frame, from_=0, to=0.3, increment=0.01,
                                 textvariable=self.border_percent_var, width=5)
        border_spin.pack(side=tk.LEFT, padx=5)

        border_scale = tk.Scale(border_frame, from_=0, to=0.3, resolution=0.01, orient=tk.HORIZONTAL,
                                variable=self.border_percent_var, showvalue=0)
        border_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # 操作按钮
        action_frame = tk.LabelFrame(self.control_frame, text="操作", padx=5, pady=5)
        action_frame.pack(fill=tk.X, pady=5)

        tk.Button(action_frame, text="应用分割 (Space)", command=self.apply_split).pack(fill=tk.X, pady=2)
        tk.Button(action_frame, text="还原配置 (Ctrl+Z)", command=self.restore_config).pack(fill=tk.X, pady=2)
        tk.Button(action_frame, text="重置缩放 (R)", command=self.reset_zoom).pack(fill=tk.X, pady=2)

        # 缩放说明
        zoom_frame = tk.LabelFrame(self.control_frame, text="缩放操作", padx=5, pady=5)
        zoom_frame.pack(fill=tk.X, pady=5)
        tk.Label(zoom_frame, text="鼠标滚轮: 放大/缩小", anchor=tk.W).pack(fill=tk.X)
        tk.Label(zoom_frame, text="按住右键拖动: 平移", anchor=tk.W).pack(fill=tk.X)
        tk.Label(zoom_frame, text="R键: 重置缩放", anchor=tk.W).pack(fill=tk.X)
        tk.Label(zoom_frame, text="D键: 切换调试模式", anchor=tk.W).pack(fill=tk.X)

        # 状态信息
        self.status_var = tk.StringVar(value="就绪")
        status_frame = tk.Frame(self.control_frame)
        status_frame.pack(fill=tk.X, pady=5, side=tk.BOTTOM)
        tk.Label(status_frame, textvariable=self.status_var, anchor=tk.W).pack(fill=tk.X)

        # 右侧图像显示区域
        self.canvas_frame = tk.Frame(self.main_frame)
        self.canvas_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(self.canvas_frame, bg="gray")
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", self.resize_image)
        self.canvas.bind("<Button-1>", self.canvas_click)

        # 鼠标缩放和平移绑定
        self.canvas.bind("<MouseWheel>", self.on_mouse_wheel)  # Windows滚轮
        self.canvas.bind("<Button-4>", self.on_mouse_wheel)    # Linux上滚
        self.canvas.bind("<Button-5>", self.on_mouse_wheel)    # Linux下滚
        self.canvas.bind("<ButtonPress-3>", self.start_pan)    # 右键开始平移
        self.canvas.bind("<B3-Motion>", self.pan_image)        # 右键拖动平移
        self.canvas.bind("<ButtonRelease-3>", self.end_pan)    # 右键释放结束平移

    def on_row_col_change(self, *args) -> None:
        """当行列数手动改变时的回调"""
        # 确保值不超过最大区块数
        max_blocks = self.max_block_count_var.get()

        # 如果当前未启用自动推荐，则应用最大区块数限制
        if not self.auto_recommend_var.get():
            current_rows = self.rows_var.get()
            current_cols = self.cols_var.get()

            if current_rows > max_blocks:
                self.rows_var.set(max_blocks)
                self.status_var.set(f"行数已限制为最大值: {max_blocks}")

            if current_cols > max_blocks:
                self.cols_var.set(max_blocks)
                self.status_var.set(f"列数已限制为最大值: {max_blocks}")

        # 自动更新预览 (不需要额外调用，因为绑定的Spinbox/Scale会触发update_preview)

    def toggle_auto_recommend(self) -> None:
        """切换自动推荐参数开关"""
        if self.auto_recommend_var.get():
            # 保存当前手动参数
            self.manual_params['rows'] = self.rows_var.get()
            self.manual_params['cols'] = self.cols_var.get()
            self.manual_params['gap'] = self.gap_percent_var.get()

            # 启用自动推荐
            self.recommend_params()
        else:
            # 关闭自动推荐，恢复手动参数
            self.rows_var.set(int(self.manual_params['rows']))
            self.cols_var.set(int(self.manual_params['cols']))
            self.gap_percent_var.set(float(self.manual_params['gap']))

            # 确保恢复的值不超过最大区块数
            self.on_row_col_change()
            self.update_preview()

    def recommend_params(self) -> None:
        """基于透视矫正和定向形态学的参数推荐"""
        if self.selected_polygon_idx == -1 or self.current_image is None:
            self.status_var.set("请先选择一个区域")
            return

        try:
            # 获取选中的多边形
            if self.current_labels is None:
                self.status_var.set("未加载标签数据")
                return

            polygon = self.current_labels["shapes"][self.selected_polygon_idx]
            points = np.array(polygon["points"], dtype=np.int32)

            # 创建掩码，只保留多边形内部的区域
            mask = np.zeros(self.current_image.shape[:2], dtype=np.uint8)
            cv2.fillPoly(mask, [points], 255)

            # 提取多边形内部的图像
            masked_image = cv2.bitwise_and(self.current_image, self.current_image, mask=mask)

            # 转为灰度图
            gray = cv2.cvtColor(masked_image, cv2.COLOR_BGR2GRAY)

            # 使用改进的波形分析
            rows, cols = self.analyze_waves_with_perspective_correction(gray, points)

            # 设置推荐参数
            self.rows_var.set(rows)
            self.cols_var.set(cols)

            # 更新预览
            self.update_preview()
            self.status_var.set(f"透视矫正参数推荐: {rows}行 x {cols}列")

        except Exception as e:
            self.status_var.set(f"参数推荐失败: {str(e)}")
            print(f"参数推荐错误: {str(e)}")
            import traceback
            traceback.print_exc()

    def analyze_waves_with_perspective_correction(self, gray_img: np.ndarray, polygon_points: np.ndarray) -> Tuple[
        int, int]:
        """
        改进的波形分析算法，基于平均间隔智能识别边界线
        """
        # 获取当前控制参数
        contrast_factor = self.contrast_var.get()
        min_blocks = self.min_block_count_var.get()
        max_blocks = self.max_block_count_var.get()
        sensitivity = self.sensitivity_var.get()

        try:
            # 1. 透视矫正
            corrected_img = self.apply_perspective_correction(gray_img, polygon_points)
            if corrected_img is None or corrected_img.size == 0:
                print("透视矫正失败，使用原始图像")
                corrected_img = gray_img

            # 2. 预处理
            processed_img = self.preprocess_for_wave_analysis(corrected_img, contrast_factor)

            # 3. 应用定向形态学操作
            h_enhanced, v_enhanced = self.apply_directional_morphology(processed_img)

            # 4. 计算完整投影
            h_proj = np.sum(h_enhanced, axis=1)  # 水平投影
            v_proj = np.sum(v_enhanced, axis=0)  # 垂直投影

            # 5. 归一化和平滑
            h_proj_smooth = self.normalize_and_smooth_projection(h_proj)
            v_proj_smooth = self.normalize_and_smooth_projection(v_proj)

            # 6. 初步识别所有峰值
            h_threshold = self.calculate_adaptive_threshold(h_proj_smooth, sensitivity)
            v_threshold = self.calculate_adaptive_threshold(v_proj_smooth, sensitivity)

            h_all_peaks = self.find_all_peaks(h_proj_smooth, h_threshold)
            v_all_peaks = self.find_all_peaks(v_proj_smooth, v_threshold)

            # 7. 智能分离边界线和内部网格线
            h_internal_peaks, h_boundary_peaks = self.separate_boundary_and_internal_peaks(
                h_all_peaks, len(h_proj_smooth))
            v_internal_peaks, v_boundary_peaks = self.separate_boundary_and_internal_peaks(
                v_all_peaks, len(v_proj_smooth))

            # 8. 调试显示
            if self.debug_mode:
                self.show_debug_waves_with_boundary_separation(
                    h_proj_smooth, v_proj_smooth,
                    h_internal_peaks, v_internal_peaks,
                    h_boundary_peaks, v_boundary_peaks,
                    h_threshold, v_threshold, corrected_img, h_enhanced, v_enhanced)

            # 9. 确定最终行列数（内部网格线数+1=区块数）
            rows = len(h_internal_peaks) + 1
            cols = len(v_internal_peaks) + 1

            # 确保结果在合理范围内
            rows = max(min_blocks, min(max_blocks, rows))
            cols = max(min_blocks, min(max_blocks, cols))

            print(f"智能边界分离结果:")
            print(f"  水平方向: {len(h_internal_peaks)}条内部网格线, {len(h_boundary_peaks)}条边界线")
            print(f"  垂直方向: {len(v_internal_peaks)}条内部网格线, {len(v_boundary_peaks)}条边界线")
            print(f"  推荐: {rows}行 x {cols}列")

            return rows, cols

        except Exception as e:
            print(f"波形分析出错: {str(e)}")
            import traceback
            traceback.print_exc()
            return min_blocks, min_blocks

    def find_all_peaks(self, signal: np.ndarray, threshold: float) -> List[Tuple[int, int]]:
        """
        找到所有超过阈值的峰值区域
        """
        peaks = []
        in_peak = False
        peak_start = 0

        # 动态计算最小峰宽度
        min_peak_width = max(1, len(signal) // 200)

        # 使用滞后比较避免噪声
        high_threshold = threshold * 1.1
        low_threshold = threshold * 0.9

        for i in range(len(signal)):
            if not in_peak and signal[i] > high_threshold:
                in_peak = True
                peak_start = i
            elif in_peak and signal[i] < low_threshold:
                in_peak = False
                if i - peak_start >= min_peak_width:
                    # 找到峰值的中心位置
                    peak_center = peak_start + np.argmax(signal[peak_start:i])
                    peaks.append((peak_start, i, peak_center))

        # 处理最后一个峰值
        if in_peak and len(signal) - peak_start >= min_peak_width:
            peak_center = peak_start + np.argmax(signal[peak_start:])
            peaks.append((peak_start, len(signal), peak_center))

        return peaks

    def separate_boundary_and_internal_peaks(self, all_peaks: List[Tuple[int, int, int]],
                                             signal_length: int) -> Tuple[
        List[Tuple[int, int, int]], List[Tuple[int, int, int]]]:
        """
        基于间隔分析分离边界线和内部网格线
        """
        if len(all_peaks) <= 2:
            # 峰值太少，无法区分边界和内部
            return all_peaks, []

        # 计算所有峰值中心的位置
        peak_centers = [peak[2] for peak in all_peaks]
        peak_centers.sort()

        # 计算相邻峰值的间隔
        intervals = []
        for i in range(1, len(peak_centers)):
            intervals.append(peak_centers[i] - peak_centers[i - 1])

        if not intervals:
            return all_peaks, []

        # 计算间隔的统计信息
        mean_interval = np.mean(intervals)
        std_interval = np.std(intervals)

        print(f"峰值间隔分析: 平均={mean_interval:.1f}, 标准差={std_interval:.1f}")

        # 识别边界峰值的策略：
        # 1. 位置在最边缘的峰值
        # 2. 与其他峰值间隔明显异常的峰值

        boundary_peaks = []
        internal_peaks = []

        # 边界判定阈值
        edge_threshold = signal_length * 0.15  # 距离边缘15%以内认为是边界区域
        interval_threshold = mean_interval * 1.5  # 间隔超过平均值1.5倍认为可能是边界

        for i, peak in enumerate(all_peaks):
            start, end, center = peak
            is_boundary = False

            # 检查是否在边缘区域
            if center < edge_threshold or center > signal_length - edge_threshold:
                is_boundary = True
                print(f"峰值@{center}被识别为边界峰值（位置原因）")

            # 检查间隔是否异常
            elif len(peak_centers) > 2:
                # 找到当前峰值在排序列表中的位置
                center_idx = peak_centers.index(center)

                # 检查左侧间隔
                if center_idx > 0:
                    left_interval = center - peak_centers[center_idx - 1]
                    if left_interval > interval_threshold:
                        is_boundary = True
                        print(f"峰值@{center}被识别为边界峰值（左间隔异常: {left_interval:.1f}）")

                # 检查右侧间隔
                if center_idx < len(peak_centers) - 1 and not is_boundary:
                    right_interval = peak_centers[center_idx + 1] - center
                    if right_interval > interval_threshold:
                        is_boundary = True
                        print(f"峰值@{center}被识别为边界峰值（右间隔异常: {right_interval:.1f}）")

            if is_boundary:
                boundary_peaks.append(peak)
            else:
                internal_peaks.append(peak)

        # 进一步验证：确保边界峰值数量合理（每边最多1个）
        if len(boundary_peaks) > 2:
            # 如果边界峰值过多，只保留最边缘的两个
            boundary_centers = [(peak[2], peak) for peak in boundary_peaks]
            boundary_centers.sort()

            # 保留最左和最右的峰值作为边界
            final_boundary = [boundary_centers[0][1], boundary_centers[-1][1]]

            # 其余的重新归类为内部峰值
            for _, peak in boundary_centers[1:-1]:
                internal_peaks.append(peak)

            boundary_peaks = final_boundary
            print(f"边界峰值过多，重新筛选后保留{len(boundary_peaks)}个")

        return internal_peaks, boundary_peaks

    def show_debug_waves_with_boundary_separation(self, h_proj: np.ndarray, v_proj: np.ndarray,
                                                  h_internal: List[Tuple[int, int, int]],
                                                  v_internal: List[Tuple[int, int, int]],
                                                  h_boundary: List[Tuple[int, int, int]],
                                                  v_boundary: List[Tuple[int, int, int]],
                                                  h_threshold: float, v_threshold: float,
                                                  corrected_img: np.ndarray, h_enhanced: np.ndarray,
                                                  v_enhanced: np.ndarray) -> None:
        """
        显示边界线和内部网格线的分离结果
        """
        if not self.debug_mode or self.debug_window is None:
            return

        self.debug_window.deiconify()
        self.debug_fig.clear()

        # 创建2x3布局
        ax1 = self.debug_fig.add_subplot(2, 3, 1)
        ax2 = self.debug_fig.add_subplot(2, 3, 2)
        ax3 = self.debug_fig.add_subplot(2, 3, 3)
        ax4 = self.debug_fig.add_subplot(2, 3, 4)
        ax5 = self.debug_fig.add_subplot(2, 3, 5)

        # 显示图像
        ax1.imshow(corrected_img, cmap='gray')
        ax1.set_title('透视矫正后图像')
        ax1.axis('off')

        ax2.imshow(h_enhanced, cmap='gray')
        ax2.set_title('水平方向增强')
        ax2.axis('off')

        ax3.imshow(v_enhanced, cmap='gray')
        ax3.set_title('垂直方向增强')
        ax3.axis('off')

        # 绘制水平投影
        x_range = np.arange(len(h_proj))
        ax4.plot(x_range, h_proj, 'b-', alpha=0.7, label='投影')
        ax4.axhline(y=h_threshold, color='r', linestyle='--', alpha=0.7, label="阈值线")

        # 标记内部网格线（绿色）
        for i, (start, end, center) in enumerate(h_internal):
            ax4.axvspan(start, end, color='green', alpha=0.3)
            ax4.text(center, max(h_proj) * 0.9, f"内{i + 1}",
                     horizontalalignment='center', color='green', fontsize=8)

        # 标记边界线（红色）
        for i, (start, end, center) in enumerate(h_boundary):
            ax4.axvspan(start, end, color='red', alpha=0.3)
            ax4.text(center, max(h_proj) * 0.8, f"边{i + 1}",
                     horizontalalignment='center', color='red', fontsize=8)

        ax4.set_title(f"水平投影 (内部:{len(h_internal)}, 边界:{len(h_boundary)})")
        ax4.legend()

        # 绘制垂直投影
        x_range = np.arange(len(v_proj))
        ax5.plot(x_range, v_proj, 'b-', alpha=0.7, label='投影')
        ax5.axhline(y=v_threshold, color='r', linestyle='--', alpha=0.7, label="阈值线")

        # 标记内部网格线（蓝色）
        for i, (start, end, center) in enumerate(v_internal):
            ax5.axvspan(start, end, color='blue', alpha=0.3)
            ax5.text(center, max(v_proj) * 0.9, f"内{i + 1}",
                     horizontalalignment='center', color='blue', fontsize=8)

        # 标记边界线（红色）
        for i, (start, end, center) in enumerate(v_boundary):
            ax5.axvspan(start, end, color='red', alpha=0.3)
            ax5.text(center, max(v_proj) * 0.8, f"边{i + 1}",
                     horizontalalignment='center', color='red', fontsize=8)

        ax5.set_title(f"垂直投影 (内部:{len(v_internal)}, 边界:{len(v_boundary)})")
        ax5.legend()

        self.debug_fig.tight_layout()
        self.debug_canvas.draw()

    def apply_perspective_correction(self, gray_img: np.ndarray, polygon_points: np.ndarray) -> Optional[np.ndarray]:
        """
        应用透视矫正，将倾斜的四边形区域拉伸为标准矩形
        """
        try:
            # 确保多边形点的格式正确
            if len(polygon_points) != 4:
                return None

            # 对四边形点进行排序，确保正确的顺序
            ordered_points = self.order_quadrilateral_points(polygon_points)

            # 计算目标矩形的尺寸
            # 使用四边形对边的平均长度作为矩形的宽度和高度
            width1 = np.linalg.norm(ordered_points[0] - ordered_points[1])
            width2 = np.linalg.norm(ordered_points[2] - ordered_points[3])
            height1 = np.linalg.norm(ordered_points[1] - ordered_points[2])
            height2 = np.linalg.norm(ordered_points[3] - ordered_points[0])

            target_width = int((width1 + width2) / 2)
            target_height = int((height1 + height2) / 2)

            # 确保尺寸至少为1
            target_width = max(1, target_width)
            target_height = max(1, target_height)

            # 定义目标矩形的四个顶点
            dst_points = np.array([
                [0, 0],  # 左上
                [target_width - 1, 0],  # 右上
                [target_width - 1, target_height - 1],  # 右下
                [0, target_height - 1]  # 左下
            ], dtype=np.float32)

            # 源点
            src_points = ordered_points.astype(np.float32)

            # 计算透视变换矩阵
            perspective_matrix = cv2.getPerspectiveTransform(src_points, dst_points)

            # 应用透视变换
            corrected = cv2.warpPerspective(gray_img, perspective_matrix, (target_width, target_height))

            return corrected

        except Exception as e:
            print(f"透视矫正失败: {str(e)}")
            return None

    def order_quadrilateral_points(self, points: np.ndarray) -> np.ndarray:
        """
        对四边形的点进行排序，确保按照左上、右上、右下、左下的顺序
        """
        # 计算质心
        center = np.mean(points, axis=0)

        # 计算每个点相对于质心的角度
        angles = np.arctan2(points[:, 1] - center[1], points[:, 0] - center[0])

        # 按角度排序
        sorted_indices = np.argsort(angles)
        sorted_points = points[sorted_indices]

        # 找到最左上的点作为起始点
        # 最左上的点是x+y最小的点
        sums = sorted_points[:, 0] + sorted_points[:, 1]
        start_idx = np.argmin(sums)

        # 重新排列，使左上角点在第一位
        ordered_points = np.roll(sorted_points, -start_idx, axis=0)

        return ordered_points

    def preprocess_for_wave_analysis(self, img: np.ndarray, contrast_factor: float) -> np.ndarray:
        """
        为波形分析预处理图像
        """
        # 1. 对比度增强
        if contrast_factor != 1.0:
            img = self.adjust_contrast(img, contrast_factor)

        # 2. 高斯模糊去噪
        img = cv2.GaussianBlur(img, (3, 3), 0)

        # 3. 自适应直方图均衡化，增强局部对比度
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        img = clahe.apply(img)

        return img

    def apply_directional_morphology(self, img: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """
        应用定向形态学操作，分别增强水平和垂直方向的线条
        """
        # 边缘检测
        edges = cv2.Canny(img, 50, 150)

        # 创建定向形态学核
        # 水平方向核 - 用于检测垂直边缘（行分割线）
        h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(1, img.shape[0] // 20)))

        # 垂直方向核 - 用于检测水平边缘（列分割线）
        v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(1, img.shape[1] // 20), 1))

        # 应用形态学操作
        # 对于水平投影，我们需要检测垂直方向的边缘
        h_enhanced = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, h_kernel)

        # 对于垂直投影，我们需要检测水平方向的边缘
        v_enhanced = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, v_kernel)

        return h_enhanced, v_enhanced

    def normalize_and_smooth_projection(self, projection: np.ndarray) -> np.ndarray:
        """
        归一化和平滑投影数据
        """
        # 归一化
        if np.max(projection) > 0:
            projection = projection / np.max(projection)

        # 应用更强的平滑
        kernel_size = max(3, len(projection) // 50)
        if kernel_size % 2 == 0:  # 确保核大小为奇数
            kernel_size += 1

        projection = cv2.GaussianBlur(projection.reshape(-1, 1), (1, kernel_size), 0).flatten()

        return projection

    def calculate_adaptive_threshold(self, projection: np.ndarray, sensitivity: float) -> float:
        """
        计算自适应阈值
        """
        # 使用中位数而不是平均值，更robust
        median_value = np.median(projection)
        std_value = np.std(projection)

        # 自适应阈值
        threshold = median_value + std_value * sensitivity * 2

        return threshold

    def identify_waves_improved(self, signal: np.ndarray, threshold: float) -> List[Tuple[int, int]]:
        """
        改进的波形识别算法
        """
        waves = []
        in_wave = False
        wave_start = 0

        # 动态计算最小波宽度
        min_wave_width = max(2, len(signal) // 100)

        # 使用滞后比较，避免在阈值附近的噪声
        high_threshold = threshold * 1.1
        low_threshold = threshold * 0.9

        for i in range(len(signal)):
            if not in_wave and signal[i] > high_threshold:
                # 开始新波
                in_wave = True
                wave_start = i
            elif in_wave and signal[i] < low_threshold:
                # 结束当前波
                in_wave = False
                if i - wave_start >= min_wave_width:
                    waves.append((wave_start, i))

        # 处理最后一个波
        if in_wave and len(signal) - wave_start >= min_wave_width:
            waves.append((wave_start, len(signal)))

        # 合并过近的波
        if len(waves) > 1:
            merged_waves = [waves[0]]
            min_gap = max(2, len(signal) // 100)

            for i in range(1, len(waves)):
                current_start, current_end = waves[i]
                prev_start, prev_end = merged_waves[-1]

                if current_start - prev_end < min_gap:
                    # 合并波形
                    merged_waves[-1] = (prev_start, current_end)
                else:
                    merged_waves.append((current_start, current_end))

            waves = merged_waves

        return waves

    def show_debug_waves_enhanced(self, h_proj: np.ndarray, v_proj: np.ndarray,
                                  h_waves: List[Tuple[int, int]], v_waves: List[Tuple[int, int]],
                                  h_threshold: float, v_threshold: float,
                                  corrected_img: np.ndarray, h_enhanced: np.ndarray, v_enhanced: np.ndarray,
                                  h_excluded_ranges: List[Tuple[int, int]] = None,
                                  v_excluded_ranges: List[Tuple[int, int]] = None) -> None:
        """
        增强的调试显示，显示边界排除信息
        """
        if not self.debug_mode or self.debug_window is None:
            return

        self.debug_window.deiconify()
        self.debug_fig.clear()

        # 创建2x3布局
        ax1 = self.debug_fig.add_subplot(2, 3, 1)
        ax2 = self.debug_fig.add_subplot(2, 3, 2)
        ax3 = self.debug_fig.add_subplot(2, 3, 3)
        ax4 = self.debug_fig.add_subplot(2, 3, 4)
        ax5 = self.debug_fig.add_subplot(2, 3, 5)

        # 显示图像
        ax1.imshow(corrected_img, cmap='gray')
        ax1.set_title('透视矫正后图像')
        ax1.axis('off')

        ax2.imshow(h_enhanced, cmap='gray')
        ax2.set_title('水平方向增强')
        ax2.axis('off')

        ax3.imshow(v_enhanced, cmap='gray')
        ax3.set_title('垂直方向增强')
        ax3.axis('off')

        # 绘制水平投影
        x_range = np.arange(len(h_proj))
        ax4.plot(x_range, h_proj, 'b-', alpha=0.7, label='原始投影')
        ax4.axhline(y=h_threshold, color='r', linestyle='--', alpha=0.7, label="阈值线")

        # 标记排除的边界区域
        if h_excluded_ranges:
            for start, end in h_excluded_ranges:
                ax4.axvspan(start, end, color='red', alpha=0.2, label='边界区域')

        # 标记检测到的网格线
        for i, (start, end) in enumerate(h_waves):
            ax4.axvspan(start, end, color='green', alpha=0.3)
            ax4.text((start + end) / 2, max(h_proj) * 0.9, f"网格{i + 1}",
                     horizontalalignment='center', color='green', fontsize=8)

        ax4.set_title(f"水平投影 (检测到{len(h_waves)}条网格线)")
        ax4.legend()

        # 绘制垂直投影
        x_range = np.arange(len(v_proj))
        ax5.plot(x_range, v_proj, 'b-', alpha=0.7, label='原始投影')
        ax5.axhline(y=v_threshold, color='r', linestyle='--', alpha=0.7, label="阈值线")

        # 标记排除的边界区域
        if v_excluded_ranges:
            for start, end in v_excluded_ranges:
                ax5.axvspan(start, end, color='red', alpha=0.2, label='边界区域')

        # 标记检测到的网格线
        for i, (start, end) in enumerate(v_waves):
            ax5.axvspan(start, end, color='blue', alpha=0.3)
            ax5.text((start + end) / 2, max(v_proj) * 0.9, f"网格{i + 1}",
                     horizontalalignment='center', color='blue', fontsize=8)

        ax5.set_title(f"垂直投影 (检测到{len(v_waves)}条网格线)")
        ax5.legend()

        self.debug_fig.tight_layout()
        self.debug_canvas.draw()

    def adjust_contrast(self, img: np.ndarray, factor: float) -> np.ndarray:
        """调整图像对比度"""
        mean = np.mean(img)
        adjusted = (img - mean) * factor + mean
        return np.clip(adjusted, 0, 255).astype(np.uint8)

    def analyze_waves(self, gray_img: np.ndarray) -> Tuple[int, int]:
        """
        改进的波形分析算法，计算波的数量而非峰值数量
        对于短边波形不明显的情况，基于长边波峰间距截取部分区域进行投影
        """
        # 获取当前控制参数
        contrast_factor = self.contrast_var.get()
        min_blocks = self.min_block_count_var.get()
        max_blocks = self.max_block_count_var.get()
        sensitivity = self.sensitivity_var.get()

        # 增强对比度
        if contrast_factor != 1.0:
            gray_img = self.adjust_contrast(gray_img, contrast_factor)

        # 平滑处理
        gray_img = cv2.GaussianBlur(gray_img, (5, 5), 0)

        # 边缘检测
        edges = cv2.Canny(gray_img, 50, 150)

        # 水平和垂直投影
        h_proj = np.sum(edges, axis=1)  # 水平投影
        v_proj = np.sum(edges, axis=0)  # 垂直投影

        # 归一化投影数据
        if np.max(h_proj) > 0:
            h_proj = h_proj / np.max(h_proj)
        if np.max(v_proj) > 0:
            v_proj = v_proj / np.max(v_proj)

        # 对投影数据进行平滑
        h_proj_smooth = self.smooth_signal(h_proj)
        v_proj_smooth = self.smooth_signal(v_proj)

        # 根据灵敏度设置阈值
        h_threshold = np.mean(h_proj_smooth) * (1 + sensitivity * 5)
        v_threshold = np.mean(v_proj_smooth) * (1 + sensitivity * 5)

        # 计算波形
        h_waves = self.identify_waves(h_proj_smooth, h_threshold)
        v_waves = self.identify_waves(v_proj_smooth, v_threshold)

        # 改进部分：如果一边的波形明显而另一边不明显，则基于明显边的波峰间距截取区域重新分析不明显边
        if len(h_waves) > 1 and len(v_waves) <= 1:
            # 水平波形明显而垂直波形不明显，基于水平波峰间距截取垂直区域
            avg_h_wave_width = np.mean([end-start for start, end in h_waves])
            center_y = gray_img.shape[0] // 2
            roi_height = int(avg_h_wave_width * 0.5)  # 截取波峰间距一半的高度
            roi_start = max(0, center_y - roi_height // 2)
            roi_end = min(gray_img.shape[0], center_y + roi_height // 2)

            # 截取ROI区域重新计算垂直投影
            roi = edges[roi_start:roi_end, :]
            v_proj_roi = np.sum(roi, axis=0)
            if np.max(v_proj_roi) > 0:
                v_proj_roi = v_proj_roi / np.max(v_proj_roi)
            v_proj_smooth_roi = self.smooth_signal(v_proj_roi)
            v_threshold_roi = np.mean(v_proj_smooth_roi) * (1 + sensitivity * 5)
            v_waves = self.identify_waves(v_proj_smooth_roi, v_threshold_roi)

        elif len(v_waves) > 1 and len(h_waves) <= 1:
            # 垂直波形明显而水平波形不明显，基于垂直波峰间距截取水平区域
            avg_v_wave_width = np.mean([end-start for start, end in v_waves])
            center_x = gray_img.shape[1] // 2
            roi_width = int(avg_v_wave_width * 0.5)  # 截取波峰间距一半的宽度
            roi_start = max(0, center_x - roi_width // 2)
            roi_end = min(gray_img.shape[1], center_x + roi_width // 2)

            # 截取ROI区域重新计算水平投影
            roi = edges[:, roi_start:roi_end]
            h_proj_roi = np.sum(roi, axis=1)
            if np.max(h_proj_roi) > 0:
                h_proj_roi = h_proj_roi / np.max(h_proj_roi)
            h_proj_smooth_roi = self.smooth_signal(h_proj_roi)
            h_threshold_roi = np.mean(h_proj_smooth_roi) * (1 + sensitivity * 5)
            h_waves = self.identify_waves(h_proj_smooth_roi, h_threshold_roi)

        # 如果启用了调试模式，显示波形图
        if self.debug_mode:
            self.show_debug_waves(h_proj_smooth, v_proj_smooth, h_waves, v_waves, h_threshold, v_threshold)

        # 波的数量就是区块的数量
        rows = len(h_waves)
        cols = len(v_waves)

        # 确保结果在合理范围内
        rows = max(min_blocks, min(max_blocks, rows))
        cols = max(min_blocks, min(max_blocks, cols))

        # 调试信息
        print(f"波形分析结果: 水平波={len(h_waves)}, 垂直波={len(v_waves)}")
        print(f"推荐: {rows}行 x {cols}列")

        return rows, cols


    def identify_waves(self, signal: np.ndarray, threshold: float) -> List[Tuple[int, int]]:
        """
        识别信号中的波形
        返回一个包含(开始索引, 结束索引)的列表，表示每个波形的位置
        """
        waves = []
        in_wave = False
        wave_start = 0
        min_wave_width = max(1, len(signal) // 50)  # 最小波宽度，避免噪声

        # 遍历信号
        for i in range(len(signal)):
            if signal[i] > threshold and not in_wave:
                # 找到一个新波的开始
                in_wave = True
                wave_start = i
            elif signal[i] <= threshold and in_wave:
                # 找到一个波的结束
                in_wave = False
                if i - wave_start >= min_wave_width:  # 忽略太小的波
                    waves.append((wave_start, i))

        # 处理最后一个可能的波
        if in_wave and len(signal) - wave_start >= min_wave_width:
            waves.append((wave_start, len(signal)))

        # 合并过近的波
        if len(waves) > 1:
            merged_waves = [waves[0]]
            min_gap = max(1, len(signal) // 50)  # 最小间隔

            for i in range(1, len(waves)):
                current_start, current_end = waves[i]
                prev_start, prev_end = merged_waves[-1]

                if current_start - prev_end < min_gap:
                    # 合并这两个波
                    merged_waves[-1] = (prev_start, current_end)
                else:
                    merged_waves.append((current_start, current_end))

            waves = merged_waves

        return waves

    def smooth_signal(self, signal: np.ndarray, window_size: int = 5) -> np.ndarray:
        """平滑信号"""
        kernel = np.ones(window_size) / window_size
        return np.convolve(signal, kernel, mode='same')

    def on_mouse_wheel(self, event: tk.Event) -> None:
        """处理鼠标滚轮事件，实现缩放功能"""
        # 确定缩放方向和大小
        delta = -1 if hasattr(event, 'num') and event.num == 5 else 1
        delta = -1 if hasattr(event, 'delta') and event.delta < 0 else delta

        if delta < 0:  # 向下滚动，缩小
            self.zoom_factor = max(0.1, self.zoom_factor * 0.9)
        else:  # 向上滚动，放大
            self.zoom_factor = min(5.0, self.zoom_factor * 1.1)

        # 更新显示
        self.display_image()

    def start_pan(self, event: tk.Event) -> None:
        """开始平移操作"""
        self.is_panning = True
        self.pan_start_x = event.x
        self.pan_start_y = event.y

    def pan_image(self, event: tk.Event) -> None:
        """平移图像"""
        if not self.is_panning:
            return

        # 计算移动距离
        dx = event.x - self.pan_start_x
        dy = event.y - self.pan_start_y

        # 更新平移起点
        self.pan_start_x = event.x
        self.pan_start_y = event.y

        # 更新偏移量
        self.pan_offset_x += dx
        self.pan_offset_y += dy

        # 重新显示图像
        self.display_image()

    def end_pan(self, event: tk.Event) -> None:
        """结束平移操作"""
        self.is_panning = False

    def reset_zoom(self, event: Optional[tk.Event] = None) -> None:
        """重置缩放和平移"""
        self.zoom_factor = 1.0
        self.pan_offset_x = 0
        self.pan_offset_y = 0
        self.display_image()
        self.status_var.set("已重置缩放")

    def on_file_select(self, event: tk.Event) -> None:
        """文件列表选择事件"""
        if not self.image_files:
            return

        selection = self.file_listbox.curselection()
        if selection:
            self.current_image_idx = selection[0]
            self.load_current_image()

    def select_dataset(self) -> None:
        path = filedialog.askdirectory(title="选择图像目录")
        if path:
            self.dataset_path = path
            self.image_files = sorted([f for f in os.listdir(self.dataset_path)
                                       if f.lower().endswith(('.png', '.jpg', '.jpeg'))])
            if self.image_files:
                self.current_image_idx = 0
                self.status_var.set(f"找到 {len(self.image_files)} 张图像")

                # 更新文件列表
                self.file_listbox.delete(0, tk.END)
                for file in self.image_files:
                    self.file_listbox.insert(tk.END, file)

                self.load_current_image()
            else:
                self.status_var.set("目录中没有找到图像文件")

    def select_label_path(self) -> None:
        path = filedialog.askdirectory(title="选择标注目录")
        if path:
            self.label_path = path
            if self.image_files:
                # 创建备份文件夹
                self.backup_folder = os.path.join(self.label_path, "backups")
                if not os.path.exists(self.backup_folder):
                    os.makedirs(self.backup_folder)

                self.status_var.set("标注目录已设置，备份文件夹已创建")
                self.load_current_labels()

    def load_current_image(self) -> None:
        if not self.image_files:
            return

        image_filename = self.image_files[self.current_image_idx]
        image_path = os.path.join(self.dataset_path, image_filename)

        # 使用PIL读取图片，避免中文路径问题
        try:
            pil_image = Image.open(image_path)
            # 转换为OpenCV格式
            self.current_image = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)

            # 更新界面信息
            self.file_label.config(text=f"当前文件: {image_filename}")
            self.file_idx_label.config(text=f"{self.current_image_idx+1}/{len(self.image_files)}")

            # 更新文件列表选择
            self.file_listbox.selection_clear(0, tk.END)
            self.file_listbox.selection_set(self.current_image_idx)
            self.file_listbox.see(self.current_image_idx)

            # 重置选择状态和缩放状态
            self.selected_polygon_idx = -1
            self.preview_polygons = []
            self.reset_zoom()

            # 加载标注
            if self.label_path:
                self.load_current_labels()

            # 显示图像
            self.display_image()
        except Exception as e:
            self.status_var.set(f"无法加载图像: {str(e)}")
            print(f"图像加载错误: {str(e)}")

    def load_current_labels(self) -> None:
        if not self.image_files or not self.label_path:
            return

        image_filename = self.image_files[self.current_image_idx]
        base_name = os.path.splitext(image_filename)[0]
        label_file = os.path.join(self.label_path, f"{base_name}.json")

        if os.path.exists(label_file):
            try:
                # 使用UTF-8编码打开文件
                with open(label_file, 'r', encoding='utf-8') as f:
                    self.current_labels = json.load(f)
                    # 保存原始配置
                    self.original_config = json.loads(json.dumps(self.current_labels))
                self.display_image()  # 重新显示带标注的图像
            except Exception as e:
                self.current_labels = None
                self.status_var.set(f"无法加载标注文件: {str(e)}")
                print(f"标注加载错误: {str(e)}")
        else:
            self.current_labels = None
            self.status_var.set(f"未找到对应标注文件: {base_name}.json")

    def display_image(self) -> None:
        if self.current_image is None:
            return

        # 创建副本用于绘制
        display_img = self.current_image.copy()

        # 获取线条粗细
        line_thickness = self.line_thickness_var.get()

        # 绘制标注
        if self.current_labels:
            for i, shape in enumerate(self.current_labels.get("shapes", [])):
                if shape["shape_type"] == "polygon":
                    points = np.array(shape["points"], dtype=np.int32)
                    # 选中的多边形用不同颜色
                    color = (0, 255, 0) if i == self.selected_polygon_idx else (0, 0, 255)
                    cv2.polylines(display_img, [points], True, color, max(1, line_thickness))

        # 绘制预览多边形
        for poly in self.preview_polygons:
            points = np.array(poly["points"], dtype=np.int32)
            cv2.polylines(display_img, [points], True, (255, 165, 0), max(1, line_thickness-1))  # 橙色

        # 调整图像大小以适应画布，并考虑缩放和平移
        self.display_scaled_image(display_img)

    def display_scaled_image(self, img: np.ndarray) -> None:
        canvas_width = self.canvas.winfo_width()
        canvas_height = self.canvas.winfo_height()

        if canvas_width <= 1 or canvas_height <= 1:  # 画布尚未完全初始化
            self.root.after(100, lambda: self.display_scaled_image(img))
            return

        # 计算基础缩放比例
        img_height, img_width = img.shape[:2]
        base_scale = min(canvas_width/img_width, canvas_height/img_height)

        # 应用用户缩放
        scale = base_scale * self.zoom_factor

        # 调整图像大小
        new_width = int(img_width * scale)
        new_height = int(img_height * scale)
        resized_img = cv2.resize(img, (new_width, new_height))

        # 创建一个灰色背景图像
        background = np.ones((canvas_height, canvas_width, 3), dtype=np.uint8) * 200

        # 计算图像在画布上的位置，考虑平移
        offset_x = (canvas_width - new_width) // 2 + self.pan_offset_x
        offset_y = (canvas_height - new_height) // 2 + self.pan_offset_y

        # 确保图像不会完全移出画布
        if offset_x > canvas_width:
            offset_x = canvas_width
        elif offset_x + new_width < 0:
            offset_x = -new_width

        if offset_y > canvas_height:
            offset_y = canvas_height
        elif offset_y + new_height < 0:
            offset_y = -new_height

        # 将调整大小的图像放到背景中
        x1 = max(0, offset_x)
        y1 = max(0, offset_y)
        x2 = min(canvas_width, offset_x + new_width)
        y2 = min(canvas_height, offset_y + new_height)

        # 计算需要从原图中裁剪的区域
        img_x1 = max(0, -offset_x)
        img_y1 = max(0, -offset_y)
        img_x2 = img_x1 + (x2 - x1)
        img_y2 = img_y1 + (y2 - y1)

        # 确保裁剪区域不超出图像范围
        if img_x2 > new_width:
            img_x2 = new_width
            x2 = x1 + (img_x2 - img_x1)
        if img_y2 > new_height:
            img_y2 = new_height
            y2 = y1 + (img_y2 - img_y1)

        if x1 < x2 and y1 < y2 and img_x1 < img_x2 and img_y1 < img_y2:
            try:
                background[y1:y2, x1:x2] = resized_img[img_y1:img_y2, img_x1:img_x2]
            except ValueError:
                # 处理可能的大小不匹配问题
                pass

        # 转换为PIL格式以在Tkinter中显示
        self.tk_image = ImageTk.PhotoImage(image=Image.fromarray(cv2.cvtColor(background, cv2.COLOR_BGR2RGB)))

        # 清除画布并显示图像
        self.canvas.delete("all")
        self.canvas.create_image(canvas_width//2, canvas_height//2, image=self.tk_image)

        # 保存缩放比例和偏移量，用于坐标转换
        self.scale_factor = scale
        self.offset_x = offset_x
        self.offset_y = offset_y

    def resize_image(self, event: Optional[tk.Event] = None) -> None:
        if self.current_image is not None:
            self.display_image()

    def prev_image(self) -> None:
        if self.image_files and self.current_image_idx > 0:
            self.current_image_idx -= 1
            self.load_current_image()

    def next_image(self) -> None:
        if self.image_files and self.current_image_idx < len(self.image_files) - 1:
            self.current_image_idx += 1
            self.load_current_image()

    def canvas_click(self, event: tk.Event) -> None:
        """处理画布上的点击事件，用于选择多边形"""
        if not self.current_labels:
            return

        # 转换画布坐标到图像坐标，考虑缩放和平移
        img_x = (event.x - self.offset_x) / self.scale_factor
        img_y = (event.y - self.offset_y) / self.scale_factor

        # 检查点击是否在某个多边形内
        selected = False
        for i, shape in enumerate(self.current_labels.get("shapes", [])):
            if shape["shape_type"] == "polygon":
                points = np.array(shape["points"], dtype=np.int32)
                if cv2.pointPolygonTest(points, (img_x, img_y), False) >= 0:
                    # 点击在多边形内部
                    if self.selected_polygon_idx != i:  # 如果选择了新多边形
                        self.selected_polygon_idx = i
                        self.status_var.set(f"已选择区域: {shape['label']}")

                        # 如果启用了自动推荐，更新参数
                        if self.auto_recommend_var.get():
                            self.recommend_params()
                        else:
                            self.update_preview()  # 实时更新预览
                    selected = True
                    break

        if not selected and self.selected_polygon_idx != -1:
            # 未点击任何多边形，清除选择
            self.selected_polygon_idx = -1
            self.preview_polygons = []
            self.status_var.set("未选择任何区域")
            self.display_image()

    def update_preview(self, *args) -> None:
        """根据当前参数更新分割预览"""
        if self.selected_polygon_idx == -1 or self.current_labels is None:
            return

        # 获取选中的多边形
        polygon = self.current_labels["shapes"][self.selected_polygon_idx]

        # 获取当前参数
        rows = self.rows_var.get()
        cols = self.cols_var.get()
        gap = self.gap_percent_var.get() / 100.0

        # 执行分割
        try:
            self.preview_polygons = self.split_polygon(polygon, rows, cols, gap)
            # 更新显示
            self.display_image()
            self.status_var.set(f"预览分割: {rows}行 x {cols}列")
        except Exception as e:
            self.status_var.set(f"分割预览失败: {str(e)}")
            print(f"分割错误: {str(e)}")

    def split_polygon(self, polygon: Dict[str, Any], rows: int, cols: int, gap_ratio: float = 0.05) -> List[Dict[str, Any]]:
        """将一个四边形分割成rows×cols个四边形，考虑间隙"""
        points = np.array(polygon["points"], dtype=np.float32)

        # 确保是四边形
        if len(points) != 4:
            raise ValueError("只支持四边形区域分割")

        # 使用更简单的方法来确定点的顺序
        # 我们计算质心，然后计算每个点相对于质心的角度
        center = np.mean(points, axis=0)

        # 计算相对坐标
        rel_points = points - center

        # 计算角度 (0-2π)
        angles = np.arctan2(rel_points[:, 1], rel_points[:, 0])

        # 按角度排序
        sorted_indices = np.argsort(angles)
        ordered_points = points[sorted_indices]

        # 现在点应该是按顺时针或逆时针顺序排列的
        # 我们需要从左上角开始，并确保顺序是顺时针或逆时针
        # 寻找最接近左上角的点 (x和y都较小)
        distances = np.sqrt(np.sum(np.square(ordered_points), axis=1))
        top_left_idx = np.argmin(distances)

        # 重新排列使左上角点在首位
        ordered_points = np.roll(ordered_points, -top_left_idx, axis=0)

        # 应用透视变换，将四边形变换为矩形，便于均匀分割
        width = int(max(np.linalg.norm(ordered_points[0] - ordered_points[1]),
                        np.linalg.norm(ordered_points[2] - ordered_points[3])))
        height = int(max(np.linalg.norm(ordered_points[0] - ordered_points[3]),
                         np.linalg.norm(ordered_points[1] - ordered_points[2])))

        # 确保宽度和高度至少为1
        width = max(1, width)
        height = max(1, height)

        src_pts = np.array(ordered_points, dtype=np.float32)
        dst_pts = np.array([[0, 0], [width, 0], [width, height], [0, height]], dtype=np.float32)

        # 计算透视变换矩阵
        perspective_matrix = cv2.getPerspectiveTransform(src_pts, dst_pts)
        inverse_matrix = cv2.getPerspectiveTransform(dst_pts, src_pts)

        # 创建新的多边形数组
        new_polygons: List[Dict[str, Any]] = []

        # 计算间隙
        gap_x = width * gap_ratio / (cols + 1)
        gap_y = height * gap_ratio / (rows + 1)

        # 调整单元格大小以适应间隙
        cell_width = (width - (cols + 1) * gap_x) / cols
        cell_height = (height - (rows + 1) * gap_y) / rows

        # 生成每个单元格
        for r in range(rows):
            for c in range(cols):
                # 计算单元格在矩形空间中的位置
                x1 = gap_x + c * (cell_width + gap_x)
                y1 = gap_y + r * (cell_height + gap_y)
                x2 = x1 + cell_width
                y2 = y1 + cell_height

                # 单元格的四个角点
                rect_points = np.array([
                    [x1, y1],  # 左上
                    [x2, y1],  # 右上
                    [x2, y2],  # 右下
                    [x1, y2]   # 左下
                ], dtype=np.float32)

                # 将这些点变换回原始图像空间
                original_points = cv2.perspectiveTransform(rect_points.reshape(-1, 1, 2), inverse_matrix)
                original_points = original_points.reshape(-1, 2)

                # 创建新的多边形，保持原标签不变
                new_poly = polygon.copy()
                new_poly["points"] = original_points.tolist()
                new_polygons.append(new_poly)

        return new_polygons

    def apply_split(self) -> None:
        """应用分割结果到标注文件"""
        if not self.preview_polygons:
            self.status_var.set("没有预览分割结果可应用")
            return

        if not self.current_labels:
            self.status_var.set("没有标注数据可修改")
            return

        # 移除原多边形
        if self.selected_polygon_idx != -1:
            # 备份当前状态到原始配置
            if not self.original_config:
                self.original_config = json.loads(json.dumps(self.current_labels))

            self.current_labels["shapes"].pop(self.selected_polygon_idx)

            # 添加新的多边形
            for poly in self.preview_polygons:
                self.current_labels["shapes"].append(poly)

            # 保存更新后的标注文件
            self.save_labels()

            # 重置状态
            self.selected_polygon_idx = -1
            self.preview_polygons = []

            # 刷新显示
            self.display_image()
            self.status_var.set("分割已应用并保存")
        else:
            self.status_var.set("未选择区域，无法应用分割")

    def save_labels(self) -> None:
        """保存更新后的标注文件"""
        if not self.current_labels or not self.label_path or not self.image_files:
            return

        image_filename = self.image_files[self.current_image_idx]
        base_name = os.path.splitext(image_filename)[0]
        label_file = os.path.join(self.label_path, f"{base_name}.json")

        # 备份原文件到专属备份文件夹
        if os.path.exists(label_file):
            timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
            backup_file = os.path.join(self.backup_folder, f"{base_name}_{timestamp}.json")
            shutil.copy2(label_file, backup_file)

        # 保存更新后的文件
        try:
            with open(label_file, 'w', encoding='utf-8') as f:
                json.dump(self.current_labels, f, indent=2, ensure_ascii=False)

            self.status_var.set("标注文件已更新并备份")
        except Exception as e:
            self.status_var.set(f"保存标注文件失败: {str(e)}")
            print(f"保存文件错误: {str(e)}")

    def restore_config(self) -> None:
        """还原到初始配置"""
        if self.original_config:
            confirm = messagebox.askyesno("确认还原", "确定要还原到初始配置吗？")
            if confirm:
                self.current_labels = json.loads(json.dumps(self.original_config))
                self.selected_polygon_idx = -1
                self.preview_polygons = []
                self.display_image()
                self.status_var.set("已还原到初始配置")
        else:
            self.status_var.set("没有可还原的配置")

if __name__ == "__main__":
    import argparse

    # 解析命令行参数
    parser = argparse.ArgumentParser(description='阵列分割标注工具')
    parser.add_argument('--debug', action='store_true', help='启用调试模式，显示波形分析图')
    args = parser.parse_args()

    root = tk.Tk()
    app = MatrixSplitTool(root, debug_mode=args.debug)
    root.mainloop()
