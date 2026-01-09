# ui/debug_window.py
import tkinter as tk
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import numpy as np
from typing import List, Dict, Any, Optional, Tuple, Callable


class DebugWindow:
    """调试窗口类 - 适配prominence检测和等间距优化，支持交互式阈值设置"""

    def __init__(self, parent_window: tk.Tk):
        self.parent = parent_window
        self.window: Optional[tk.Toplevel] = None
        self.canvas: Optional[FigureCanvasTkAgg] = None
        self.figure: Optional[Figure] = None
        self.is_visible = False
        self.threshold_click_callback: Optional[Callable] = None  # 阈值点击回调

    def create_window(self) -> None:
        """创建调试窗口"""
        if self.window is not None:
            return

        self.window = tk.Toplevel(self.parent)
        self.window.title("波形分析调试窗口 - Prominence检测 & 等间距优化 (点击图表设置阈值)")
        self.window.geometry("1400x900")

        # 创建Figure和Canvas
        self.figure = Figure(figsize=(14, 9), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.figure, master=self.window)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        # 绑定鼠标点击事件
        self.canvas.mpl_connect('button_press_event', self._on_canvas_click)

        # 创建控制面板
        self._create_control_panel()

        # 设置关闭事件
        self.window.protocol("WM_DELETE_WINDOW", self.hide)

        # 初始化为隐藏状态
        self.window.withdraw()

    def set_threshold_click_callback(self, callback: Callable) -> None:
        """设置阈值点击回调函数"""
        self.threshold_click_callback = callback

    def _on_canvas_click(self, event) -> None:
        """处理canvas点击事件，用于交互式设置阈值 - 修复版"""
        # 必须点击在子图内
        if event.inaxes is None:
            return

        # 获取点击位置的y坐标（即阈值）
        clicked_threshold = event.ydata

        # 过滤无效点击
        if clicked_threshold is None:
            return

        # === 核心修改：移除缩放限制 ===
        # 限制点击范围在 0.001 ~ 0.999 之间即可
        real_threshold = max(0.001, min(0.999, clicked_threshold))

        # 反向计算灵敏度：Sensitivity = 1.0 - Threshold
        # 点击 Y=0.8 -> Threshold=0.8 -> Sensitivity=0.2
        sensitivity = 1.0 - real_threshold

        # 确保灵敏度在有效范围内
        sensitivity = max(0.01, min(0.99, sensitivity))
        # === 修改结束 ===

        # 判断点击的是哪个子图
        ax = event.inaxes
        direction = None

        # 根据子图标题或位置判断方向
        title = ax.get_title().lower()
        if '水平' in title or 'horizontal' in title.lower():
            direction = 'horizontal'
        elif '垂直' in title or 'vertical' in title.lower():
            direction = 'vertical'

        if direction and self.threshold_click_callback:
            print(f"调试交互: 点击Y={clicked_threshold:.3f} -> 实际阈值={real_threshold:.3f} -> 设置灵敏度={sensitivity:.2f}")
            self.threshold_click_callback(direction, sensitivity)


    def _create_control_panel(self) -> None:
        """创建控制面板"""
        control_frame = tk.Frame(self.window)
        control_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=5, pady=5)

        # 显示模式选择
        tk.Label(control_frame, text="显示模式:").pack(side=tk.LEFT)

        self.display_mode = tk.StringVar(value="enhanced")
        mode_frame = tk.Frame(control_frame)
        mode_frame.pack(side=tk.LEFT, padx=10)

        tk.Radiobutton(mode_frame, text="完整分析", variable=self.display_mode,
                       value="enhanced", command=self.refresh_display).pack(side=tk.LEFT)
        tk.Radiobutton(mode_frame, text="投影分析", variable=self.display_mode,
                       value="simple", command=self.refresh_display).pack(side=tk.LEFT)
        tk.Radiobutton(mode_frame, text="Prominence分析", variable=self.display_mode,
                       value="prominence", command=self.refresh_display).pack(side=tk.LEFT)
        tk.Radiobutton(mode_frame, text="优化对比", variable=self.display_mode,
                       value="optimization", command=self.refresh_display).pack(side=tk.LEFT)

        # 交互提示
        tk.Label(control_frame, text="| 提示: 点击投影图设置阈值",
                fg="blue", font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=10)

        # 导出按钮
        tk.Button(control_frame, text="导出图像", command=self.export_figure).pack(side=tk.RIGHT, padx=5)
        tk.Button(control_frame, text="清除显示", command=self.clear_display).pack(side=tk.RIGHT, padx=5)

        # 当前数据存储
        self.current_data = None

    def show(self) -> None:
        """显示调试窗口"""
        if self.window is None:
            self.create_window()

        self.window.deiconify()
        self.window.lift()
        self.is_visible = True

    def hide(self) -> None:
        """隐藏调试窗口"""
        if self.window:
            self.window.withdraw()
        self.is_visible = False

    def toggle(self) -> None:
        """切换显示状态"""
        if self.is_visible:
            self.hide()
        else:
            self.show()

    def display_wave_analysis(self, h_proj: np.ndarray, v_proj: np.ndarray,
                              h_internal_peaks: List[Dict], v_internal_peaks: List[Dict],
                              h_boundary_peaks: List[Dict], v_boundary_peaks: List[Dict],
                              corrected_img: np.ndarray, h_enhanced: np.ndarray,
                              v_enhanced: np.ndarray, wave_data: Optional[Dict] = None,
                              border_margin: int = 10,
                              sensitivity_h: float = 0.5,
                              sensitivity_v: float = 0.5) -> None:
        """
        显示波形分析结果，适配新的prominence检测（支持行列独立灵敏度）
        """
        if not self.is_visible or self.figure is None:
            return

        # 保存当前数据，包含灵敏度参数
        self.current_data = {
            'h_proj': h_proj, 'v_proj': v_proj,
            'h_internal_peaks': h_internal_peaks, 'v_internal_peaks': v_internal_peaks,
            'h_boundary_peaks': h_boundary_peaks, 'v_boundary_peaks': v_boundary_peaks,
            'corrected_img': corrected_img, 'h_enhanced': h_enhanced,
            'v_enhanced': v_enhanced, 'wave_data': wave_data,
            'border_margin': border_margin,
            'sensitivity_h': sensitivity_h,
            'sensitivity_v': sensitivity_v
        }

        self.refresh_display()

    def refresh_display(self) -> None:
        """刷新显示"""
        if not self.current_data or not self.figure:
            return

        mode = self.display_mode.get()

        if mode == "enhanced":
            self._display_enhanced_mode()
        elif mode == "prominence":
            self._display_prominence_mode()
        elif mode == "optimization":
            self._display_optimization_mode()
        else:
            self._display_simple_mode()

        self.canvas.draw()

    def _display_enhanced_mode(self) -> None:
        """完整分析模式"""
        self.figure.clear()
        data = self.current_data

        # 创建2x3的子图布局
        ax1 = self.figure.add_subplot(2, 3, 1)
        ax2 = self.figure.add_subplot(2, 3, 2)
        ax3 = self.figure.add_subplot(2, 3, 3)
        ax4 = self.figure.add_subplot(2, 3, 4)
        ax5 = self.figure.add_subplot(2, 3, 5)
        ax6 = self.figure.add_subplot(2, 3, 6)

        # 显示原始矫正图像
        ax1.imshow(data['corrected_img'], cmap='gray')
        ax1.set_title('透视矫正后图像')
        ax1.axis('off')

        # 显示水平增强图像
        ax2.imshow(data['h_enhanced'], cmap='gray')
        ax2.set_title('水平方向增强')
        ax2.axis('off')

        # 显示垂直增强图像
        ax3.imshow(data['v_enhanced'], cmap='gray')
        ax3.set_title('垂直方向增强')
        ax3.axis('off')

        # 显示水平投影和prominence检测
        self._plot_projection_with_prominence(ax4, data['h_proj'],
                                              data['h_internal_peaks'],
                                              data['h_boundary_peaks'],
                                              data.get('border_margin', 10),
                                              data.get('sensitivity_h', 0.5),
                                              "水平投影 (Prominence检测)", "green")

        # 显示垂直投影和prominence检测
        self._plot_projection_with_prominence(ax5, data['v_proj'],
                                              data['v_internal_peaks'],
                                              data['v_boundary_peaks'],
                                              data.get('border_margin', 10),
                                              data.get('sensitivity_v', 0.5),
                                              "垂直投影 (Prominence检测)", "blue")

        # 显示分割结果概览
        self._plot_split_overview(ax6, data['wave_data'])

        self.figure.tight_layout()

    def _display_prominence_mode(self) -> None:
        """Prominence分析专用模式"""
        self.figure.clear()
        data = self.current_data

        # 创建2x2的子图布局
        ax1 = self.figure.add_subplot(2, 2, 1)
        ax2 = self.figure.add_subplot(2, 2, 2)
        ax3 = self.figure.add_subplot(2, 2, 3)
        ax4 = self.figure.add_subplot(2, 2, 4)

        # 水平投影详细prominence分析
        self._plot_detailed_prominence_analysis(ax1, data['h_proj'],
                                                data['h_internal_peaks'],
                                                data['h_boundary_peaks'],
                                                data.get('sensitivity_h', 0.5),
                                                "水平投影 Prominence 分析", "green")

        # 垂直投影详细prominence分析
        self._plot_detailed_prominence_analysis(ax2, data['v_proj'],
                                                data['v_internal_peaks'],
                                                data['v_boundary_peaks'],
                                                data.get('sensitivity_v', 0.5),
                                                "垂直投影 Prominence 分析", "blue")

        # 波形宽度分析
        self._plot_waveform_width_analysis(ax3, data['h_proj'],
                                           data['h_internal_peaks'],
                                           data.get('sensitivity_h', 0.5),
                                           "水平方向波形宽度", "green")

        self._plot_waveform_width_analysis(ax4, data['v_proj'],
                                           data['v_internal_peaks'],
                                           data.get('sensitivity_v', 0.5),
                                           "垂直方向波形宽度", "blue")

        self.figure.tight_layout()

    def _display_optimization_mode(self) -> None:
        """优化对比模式：展示等间距优化前后的对比"""
        self.figure.clear()
        data = self.current_data

        # 创建2x2的子图布局
        ax1 = self.figure.add_subplot(2, 2, 1)
        ax2 = self.figure.add_subplot(2, 2, 2)
        ax3 = self.figure.add_subplot(2, 2, 3)
        ax4 = self.figure.add_subplot(2, 2, 4)

        # 水平方向：间距分布分析
        self._plot_spacing_distribution(ax1, data['h_internal_peaks'],
                                       "水平方向间距分布", "green")

        # 垂直方向：间距分布分析
        self._plot_spacing_distribution(ax2, data['v_internal_peaks'],
                                       "垂直方向间距分布", "blue")

        # 水平方向：优化标记
        self._plot_optimization_markers(ax3, data['h_proj'], data['h_internal_peaks'],
                                       "水平方向优化标记", "green")

        # 垂直方向：优化标记
        self._plot_optimization_markers(ax4, data['v_proj'], data['v_internal_peaks'],
                                       "垂直方向优化标记", "blue")

        self.figure.tight_layout()

    def _display_simple_mode(self) -> None:
        """简化显示模式"""
        self.figure.clear()
        data = self.current_data

        # 创建1x2的子图布局
        ax1 = self.figure.add_subplot(1, 2, 1)
        ax2 = self.figure.add_subplot(1, 2, 2)

        # 显示水平投影
        self._plot_projection_with_prominence(ax1, data['h_proj'],
                                              data['h_internal_peaks'],
                                              data['h_boundary_peaks'],
                                              data.get('border_margin', 10),
                                              data.get('sensitivity_h', 0.5),
                                              "水平投影分析", "green")

        # 显示垂直投影
        self._plot_projection_with_prominence(ax2, data['v_proj'],
                                              data['v_internal_peaks'],
                                              data['v_boundary_peaks'],
                                              data.get('border_margin', 10),
                                              data.get('sensitivity_v', 0.5),
                                              "垂直投影分析", "blue")

        self.figure.tight_layout()

    def _calculate_prominence_threshold(self, sensitivity: float) -> float:
        """计算prominence阈值（与wave_analyzer保持一致）"""
        return max(0.005, 1.0 - sensitivity)

    def _plot_projection_with_prominence(self, ax, projection: np.ndarray,
                                         internal_peaks: List[Dict],
                                         boundary_peaks: List[Dict],
                                         border_margin: int,
                                         sensitivity: float,
                                         title: str, color: str) -> None:
        """绘制投影和prominence检测结果"""
        x_range = np.arange(len(projection))
        ax.plot(x_range, projection, 'b-', alpha=0.7, linewidth=1, label='投影信号')

        # 计算prominence阈值
        prominence_threshold = self._calculate_prominence_threshold(sensitivity)

        # === 修改：绘制阈值线 ===
        # 这条线直观展示了用户点击的位置，或者当前灵敏度对应的截止高度
        ax.axhline(y=prominence_threshold, color='purple', linestyle='--', linewidth=2, alpha=0.8,
                   label=f'过滤阈值: {prominence_threshold:.3f}')

        # 在线旁边标注
        ax.text(len(projection) * 0.02, prominence_threshold + 0.02,
                " ↑ 保留区域", color='purple', fontsize=8, fontweight='bold')
        # =======================

        # 标记边界区域
        ax.axvspan(0, border_margin, color='red', alpha=0.2, label=f'禁止区域({border_margin}px)')
        ax.axvspan(len(projection) - border_margin, len(projection), color='red', alpha=0.2)

        # 标记有效内部区域
        ax.axvspan(border_margin, len(projection) - border_margin, color='lightgreen', alpha=0.1,
                   label='有效内部区域')

        # 绘制边界线
        ax.axvline(x=border_margin, color='red', linestyle='--', alpha=0.8, linewidth=2)
        ax.axvline(x=len(projection) - border_margin, color='red', linestyle='--', alpha=0.8, linewidth=2)

        # 标记内部网格线
        for i, peak in enumerate(internal_peaks):
            pos = peak['position']
            height = peak['height']
            prominence = peak.get('prominence', 0)
            is_complete = peak.get('is_complete', False)

            # 标记波峰位置
            ax.axvline(x=pos, color=color, linestyle='-', alpha=0.8, linewidth=2)

            # 根据是否补全使用不同标记
            if is_complete:
                ax.plot(pos, height, 's', color='orange', markersize=10,
                       markeredgewidth=2, markeredgecolor=color, label='补全峰值' if i == 0 else "")
            else:
                ax.plot(pos, height, 'o', color=color, markersize=8)

            # 绘制prominence区域（从峰值向下）
            base_height = height - prominence
            ax.plot([pos, pos], [base_height, height], color=color, linewidth=3, alpha=0.5)

            # 添加标签
            label_text = f'内{i + 1}\nP:{prominence:.3f}'
            if is_complete:
                label_text += '\n(补全)'
            ax.text(pos, height + max(projection) * 0.05, label_text,
                    horizontalalignment='center', color='orange' if is_complete else color,
                    fontsize=7, fontweight='bold')

        # 标记边界线（被排除的波峰）
        for i, peak in enumerate(boundary_peaks):
            pos = peak['position']
            height = peak['height']
            prominence = peak.get('prominence', 0)

            # 标记波峰位置（用X标记表示被排除）
            ax.axvline(x=pos, color='red', linestyle=':', alpha=0.6, linewidth=1)
            ax.plot(pos, height, 'x', color='red', markersize=8, markeredgewidth=2)

            # 添加标签
            ax.text(pos, height + max(projection) * 0.15, f'排除{i + 1}\nP:{prominence:.3f}',
                   horizontalalignment='center', color='red', fontsize=7, fontweight='bold')

        total_internal = len(internal_peaks)
        total_boundary = len(boundary_peaks)
        complete_count = sum(1 for p in internal_peaks if p.get('is_complete', False))
        rows_or_cols = total_internal + 1

        title_text = f"{title}\n"
        title_text += f"灵敏度: {sensitivity:.2f} | 阈值: {prominence_threshold:.3f}\n"
        title_text += f"{total_internal}条内部线({complete_count}条补全), {total_boundary}条被排除\n"
        title_text += "【点击图表设置阈值】"

        ax.set_title(title_text, fontsize=9)
        ax.set_xlabel('位置')
        ax.set_ylabel('强度')
        ax.legend(fontsize=7, loc='upper right')
        ax.grid(True, alpha=0.3)

    def _plot_detailed_prominence_analysis(self, ax, projection: np.ndarray,
                                           internal_peaks: List[Dict],
                                           boundary_peaks: List[Dict],
                                           sensitivity: float,
                                           title: str, color: str) -> None:
        """详细的prominence分析"""
        x_range = np.arange(len(projection))
        ax.plot(x_range, projection, 'b-', alpha=0.7, linewidth=1, label='投影信号')

        prominence_threshold = self._calculate_prominence_threshold(sensitivity)

        # 绘制所有波峰的prominence
        all_peaks = internal_peaks + boundary_peaks
        for i, peak in enumerate(all_peaks):
            pos = peak['position']
            height = peak['height']
            prominence = peak.get('prominence', 0)
            is_internal = peak in internal_peaks
            is_complete = peak.get('is_complete', False)

            # 绘制prominence线段
            base = height - prominence
            line_color = 'orange' if is_complete else (color if is_internal else 'red')
            ax.plot([pos, pos], [base, height], color=line_color, linewidth=4, alpha=0.6)

            # 标记峰值点
            if is_complete:
                ax.plot(pos, height, 's', color='orange', markersize=10, markeredgewidth=2)
            elif is_internal:
                ax.plot(pos, height, 'o', color=color, markersize=8)
            else:
                ax.plot(pos, height, 'x', color='red', markersize=8, markeredgewidth=2)

            # 添加prominence数值标注
            ax.text(pos, (height + base) / 2, f'{prominence:.3f}',
                   rotation=90, verticalalignment='center',
                   color=line_color, fontsize=7, fontweight='bold',
                   bbox=dict(boxstyle='round,pad=0.2', facecolor='white', alpha=0.7))

        # 绘制prominence阈值参考线
        median_prom = np.median([p.get('prominence', 0) for p in all_peaks]) if all_peaks else 0
        ax.axhline(y=median_prom, color='purple', linestyle='--', alpha=0.5,
                  label=f'中位Prominence: {median_prom:.3f}')

        ax.set_title(f"{title}\n阈值={prominence_threshold:.3f} (公式: (1-灵敏度)×0.5)\n【点击图表设置阈值】", fontsize=9)
        ax.legend(fontsize=7)
        ax.grid(True, alpha=0.3)

    def _plot_waveform_width_analysis(self, ax, projection: np.ndarray,
                                      internal_peaks: List[Dict],
                                      sensitivity: float,
                                      title: str, color: str) -> None:
        """波形宽度分析"""
        x_range = np.arange(len(projection))
        ax.plot(x_range, projection, 'b-', alpha=0.5, linewidth=1, label='投影信号')

        # 分析每个波峰的宽度
        width_info = []
        for i, peak in enumerate(internal_peaks):
            pos = peak['position']
            height = peak['height']
            width = peak.get('width', 0)
            start = peak.get('start', pos)
            end = peak.get('end', pos)
            is_complete = peak.get('is_complete', False)

            # 绘制波形区域
            peak_color = 'orange' if is_complete else color
            ax.axvspan(start, end, color=peak_color, alpha=0.3)
            ax.axvline(x=pos, color=peak_color, linestyle='-', alpha=0.8, linewidth=2)

            if is_complete:
                ax.plot(pos, height, 's', color='orange', markersize=10, markeredgewidth=2)
            else:
                ax.plot(pos, height, 'o', color=color, markersize=8)

            # 标记宽度信息
            rel_threshold = peak.get('threshold', 0)
            if width > 0:
                ax.annotate('', xy=(start, rel_threshold * 0.8), xytext=(end, rel_threshold * 0.8),
                           arrowprops=dict(arrowstyle='<->', color=peak_color, lw=2))
                label = f'{width}px'
                if is_complete:
                    label += '(补全)'
                ax.text((start + end) / 2, rel_threshold * 0.7, label,
                       horizontalalignment='center', color=peak_color, fontweight='bold', fontsize=8)

            width_info.append(f"峰{i + 1}: {width}px" + (" (补全)" if is_complete else ""))

        # 显示宽度统计
        if width_info:
            stats_text = "\n".join(width_info[:8])  # 最多显示8个
            if len(width_info) > 8:
                stats_text += f"\n... (共{len(width_info)}个)"
            ax.text(0.02, 0.98, f"波形宽度:\n{stats_text}",
                   transform=ax.transAxes, fontsize=7, verticalalignment='top',
                   bbox=dict(boxstyle="round,pad=0.3", facecolor="lightyellow", alpha=0.8))

        ax.set_title(f"{title}\n基于相对阈值的宽度测量", fontsize=9)
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)

    def _plot_spacing_distribution(self, ax, internal_peaks: List[Dict],
                                   title: str, color: str) -> None:
        """绘制间距分布直方图"""
        if len(internal_peaks) < 2:
            ax.text(0.5, 0.5, '波峰数量不足', ha='center', va='center', transform=ax.transAxes)
            ax.set_title(title)
            return

        # 计算间距
        positions = [p['position'] for p in internal_peaks]
        gaps = [positions[i+1] - positions[i] for i in range(len(positions) - 1)]

        if not gaps:
            ax.text(0.5, 0.5, '无间距数据', ha='center', va='center', transform=ax.transAxes)
            ax.set_title(title)
            return

        # 统计信息
        median_gap = np.median(gaps)
        mean_gap = np.mean(gaps)
        std_gap = np.std(gaps)
        cv = (std_gap / mean_gap * 100) if mean_gap > 0 else 0  # 变异系数

        # 绘制直方图
        ax.hist(gaps, bins=max(5, len(gaps) // 2), color=color, alpha=0.6, edgecolor='black')

        # 绘制统计线
        ax.axvline(x=median_gap, color='red', linestyle='--', linewidth=2, label=f'中位数: {median_gap:.1f}')
        ax.axvline(x=mean_gap, color='orange', linestyle='--', linewidth=2, label=f'均值: {mean_gap:.1f}')

        # 标注异常值范围
        ax.axvspan(0, median_gap * 0.3, color='red', alpha=0.2, label='异常近(剔除)')
        ax.axvspan(median_gap * 1.8, median_gap * 2.2, color='orange', alpha=0.2, label='可能缺失(补全)')

        # 显示统计信息
        stats_text = f"间距统计:\n"
        stats_text += f"中位数: {median_gap:.1f}px\n"
        stats_text += f"均值: {mean_gap:.1f}px\n"
        stats_text += f"标准差: {std_gap:.1f}px\n"
        stats_text += f"变异系数: {cv:.1f}%\n"
        stats_text += f"范围: [{min(gaps):.0f}, {max(gaps):.0f}]"

        ax.text(0.98, 0.98, stats_text, transform=ax.transAxes,
               fontsize=8, verticalalignment='top', horizontalalignment='right',
               bbox=dict(boxstyle='round,pad=0.5', facecolor='lightyellow', alpha=0.8))

        ax.set_title(f"{title}\n变异系数={cv:.1f}% (越小越规则)", fontsize=9)
        ax.set_xlabel('间距 (像素)')
        ax.set_ylabel('频数')
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3, axis='y')

    def _plot_optimization_markers(self, ax, projection: np.ndarray,
                                   internal_peaks: List[Dict],
                                   title: str, color: str) -> None:
        """绘制优化标记：显示哪些峰被合并、补全"""
        x_range = np.arange(len(projection))
        ax.plot(x_range, projection, 'b-', alpha=0.5, linewidth=1, label='投影信号')

        if not internal_peaks:
            ax.text(0.5, 0.5, '无波峰数据', ha='center', va='center', transform=ax.transAxes)
            ax.set_title(title)
            return

        # 分类统计
        original_peaks = [p for p in internal_peaks if not p.get('is_complete', False)]
        complete_peaks = [p for p in internal_peaks if p.get('is_complete', False)]

        # 绘制原始波峰
        for i, peak in enumerate(original_peaks):
            pos = peak['position']
            height = peak['height']
            ax.axvline(x=pos, color=color, linestyle='-', alpha=0.8, linewidth=2)
            ax.plot(pos, height, 'o', color=color, markersize=8, label='原始波峰' if i == 0 else "")

        # 绘制补全波峰
        for i, peak in enumerate(complete_peaks):
            pos = peak['position']
            height = peak['height']
            ax.axvline(x=pos, color='orange', linestyle='--', alpha=0.8, linewidth=2)
            ax.plot(pos, height, 's', color='orange', markersize=10,
                   markeredgewidth=2, label='补全波峰' if i == 0 else "")
            ax.text(pos, height + max(projection) * 0.05, f'补全#{i+1}',
                   horizontalalignment='center', color='orange', fontsize=8, fontweight='bold')

        # 统计信息
        stats_text = f"优化统计:\n"
        stats_text += f"原始波峰: {len(original_peaks)}个\n"
        stats_text += f"补全波峰: {len(complete_peaks)}个\n"
        stats_text += f"总计: {len(internal_peaks)}个"

        ax.text(0.02, 0.98, stats_text, transform=ax.transAxes,
               fontsize=9, verticalalignment='top',
               bbox=dict(boxstyle='round,pad=0.5', facecolor='lightblue', alpha=0.8))

        ax.set_title(title, fontsize=9)
        ax.set_xlabel('位置')
        ax.set_ylabel('强度')
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)

    def _plot_split_overview(self, ax, wave_data: Optional[Dict]) -> None:
        """绘制分割结果概览"""
        if not wave_data:
            ax.text(0.5, 0.5, '无波峰数据', ha='center', va='center', transform=ax.transAxes)
            ax.set_title('分割概览')
            return

        h_lines = wave_data.get('h_split_lines', [])
        v_lines = wave_data.get('v_split_lines', [])
        shape = wave_data.get('corrected_shape', (100, 100))

        # 绘制网格
        height, width = shape[:2]

        # 绘制水平分割线
        for line_pos in h_lines:
            ax.axhline(y=line_pos, color='green', linestyle='-', alpha=0.7, linewidth=2)

        # 绘制垂直分割线
        for line_pos in v_lines:
            ax.axvline(x=line_pos, color='blue', linestyle='-', alpha=0.7, linewidth=2)

        # 设置坐标轴
        ax.set_xlim(0, width)
        ax.set_ylim(height, 0)  # 翻转Y轴以匹配图像坐标
        ax.set_aspect('equal')

        rows = len(h_lines) + 1
        cols = len(v_lines) + 1

        ax.set_title(f'分割网格 (Prominence检测)\n{rows}行 × {cols}列 = {rows * cols}个区块', fontsize=9)
        ax.set_xlabel('宽度')
        ax.set_ylabel('高度')
        ax.grid(True, alpha=0.3)

    def clear_display(self) -> None:
        """清除显示"""
        if self.figure:
            self.figure.clear()
            self.canvas.draw()
        self.current_data = None

    def export_figure(self) -> None:
        """导出当前图像"""
        if not self.figure or not self.current_data:
            return

        from tkinter import filedialog
        import os

        filename = filedialog.asksaveasfilename(
            title="导出调试图像",
            defaultextension=".png",
            filetypes=[("PNG files", "*.png"), ("PDF files", "*.pdf"), ("All files", "*.*")]
        )

        if filename:
            try:
                self.figure.savefig(filename, dpi=300, bbox_inches='tight')
                print(f"调试图像已导出到: {filename}")
            except Exception as e:
                print(f"导出失败: {str(e)}")
