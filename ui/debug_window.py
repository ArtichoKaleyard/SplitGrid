# ui/debug_window.py
import tkinter as tk
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import numpy as np
from typing import List, Dict, Any, Optional, Tuple


class DebugWindow:
    """调试窗口类 - 修复阈值显示和波形宽度计算"""

    def __init__(self, parent_window: tk.Tk):
        self.parent = parent_window
        self.window: Optional[tk.Toplevel] = None
        self.canvas: Optional[FigureCanvasTkAgg] = None
        self.figure: Optional[Figure] = None
        self.is_visible = False

    def create_window(self) -> None:
        """创建调试窗口"""
        if self.window is not None:
            return

        self.window = tk.Toplevel(self.parent)
        self.window.title("波形分析调试窗口 - 阈值与波形宽度修复版")
        self.window.geometry("1200x800")

        # 创建Figure和Canvas
        self.figure = Figure(figsize=(12, 8), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.figure, master=self.window)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        # 创建控制面板
        self._create_control_panel()

        # 设置关闭事件
        self.window.protocol("WM_DELETE_WINDOW", self.hide)

        # 初始化为隐藏状态
        self.window.withdraw()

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
        tk.Radiobutton(mode_frame, text="阈值分析", variable=self.display_mode,
                       value="threshold", command=self.refresh_display).pack(side=tk.LEFT)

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
                              border_margin: int = 10, sensitivity: float = 0.5) -> None:
        """
        修复版：显示波形分析结果，包含正确的阈值和波形宽度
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
            'border_margin': border_margin, 'sensitivity': sensitivity
        }

        self.refresh_display()

    def refresh_display(self) -> None:
        """刷新显示"""
        if not self.current_data or not self.figure:
            return

        mode = self.display_mode.get()

        if mode == "enhanced":
            self._display_enhanced_mode()
        elif mode == "threshold":
            self._display_threshold_mode()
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

        # 显示水平投影和修正的阈值
        self._plot_projection_with_corrected_threshold(ax4, data['h_proj'],
                                                       data['h_internal_peaks'],
                                                       data['h_boundary_peaks'],
                                                       data.get('border_margin', 10),
                                                       data.get('sensitivity', 0.5),
                                                       "水平投影", "green")

        # 显示垂直投影和修正的阈值
        self._plot_projection_with_corrected_threshold(ax5, data['v_proj'],
                                                       data['v_internal_peaks'],
                                                       data['v_boundary_peaks'],
                                                       data.get('border_margin', 10),
                                                       data.get('sensitivity', 0.5),
                                                       "垂直投影", "blue")

        # 显示分割结果概览
        self._plot_split_overview(ax6, data['wave_data'])

        self.figure.tight_layout()

    def _display_threshold_mode(self) -> None:
        """阈值分析专用模式"""
        self.figure.clear()
        data = self.current_data

        # 创建2x2的子图布局
        ax1 = self.figure.add_subplot(2, 2, 1)
        ax2 = self.figure.add_subplot(2, 2, 2)
        ax3 = self.figure.add_subplot(2, 2, 3)
        ax4 = self.figure.add_subplot(2, 2, 4)

        # 水平投影详细阈值分析
        self._plot_detailed_threshold_analysis(ax1, data['h_proj'],
                                               data['h_internal_peaks'],
                                               data['h_boundary_peaks'],
                                               data.get('sensitivity', 0.5),
                                               "水平投影阈值分析", "green")

        # 垂直投影详细阈值分析
        self._plot_detailed_threshold_analysis(ax2, data['v_proj'],
                                               data['v_internal_peaks'],
                                               data['v_boundary_peaks'],
                                               data.get('sensitivity', 0.5),
                                               "垂直投影阈值分析", "blue")

        # 波形宽度分析
        self._plot_waveform_width_analysis(ax3, data['h_proj'],
                                           data['h_internal_peaks'],
                                           data.get('sensitivity', 0.5),
                                           "水平方向波形宽度", "green")

        self._plot_waveform_width_analysis(ax4, data['v_proj'],
                                           data['v_internal_peaks'],
                                           data.get('sensitivity', 0.5),
                                           "垂直方向波形宽度", "blue")

        self.figure.tight_layout()

    def _display_simple_mode(self) -> None:
        """简化显示模式"""
        self.figure.clear()
        data = self.current_data

        # 创建1x2的子图布局
        ax1 = self.figure.add_subplot(1, 2, 1)
        ax2 = self.figure.add_subplot(1, 2, 2)

        # 显示水平投影
        self._plot_projection_with_corrected_threshold(ax1, data['h_proj'],
                                                       data['h_internal_peaks'],
                                                       data['h_boundary_peaks'],
                                                       data.get('border_margin', 10),
                                                       data.get('sensitivity', 0.5),
                                                       "水平投影分析", "green")

        # 显示垂直投影
        self._plot_projection_with_corrected_threshold(ax2, data['v_proj'],
                                                       data['v_internal_peaks'],
                                                       data['v_boundary_peaks'],
                                                       data.get('border_margin', 10),
                                                       data.get('sensitivity', 0.5),
                                                       "垂直投影分析", "blue")

        self.figure.tight_layout()

    def _calculate_threshold_from_sensitivity(self, projection: np.ndarray, sensitivity: float) -> float:
        """根据设定的灵敏度参数计算阈值（与wave_analyzer中的方法一致）"""
        median_value = np.median(projection)
        std_value = np.std(projection)
        threshold = median_value + std_value * sensitivity * 2
        return threshold

    def _find_threshold_intersections(self, projection: np.ndarray, peak_pos: int, threshold: float) -> Tuple[int, int]:
        """找到波形与阈值线的交点，确定波形区域宽度"""
        start_pos = peak_pos
        end_pos = peak_pos

        # 向左寻找与阈值的交点
        while start_pos > 0 and projection[start_pos] > threshold:
            start_pos -= 1

        # 向右寻找与阈值的交点
        while end_pos < len(projection) - 1 and projection[end_pos] > threshold:
            end_pos += 1

        return start_pos, end_pos

    def _plot_projection_with_corrected_threshold(self, ax, projection: np.ndarray,
                                                  internal_peaks: List[Dict],
                                                  boundary_peaks: List[Dict],
                                                  border_margin: int,
                                                  sensitivity: float,
                                                  title: str, color: str) -> None:
        """修复版：绘制投影和正确的阈值线"""
        x_range = np.arange(len(projection))
        ax.plot(x_range, projection, 'b-', alpha=0.7, linewidth=1, label='投影信号')

        # 计算正确的阈值
        threshold = self._calculate_threshold_from_sensitivity(projection, sensitivity)
        ax.axhline(y=threshold, color='purple', linestyle=':', alpha=0.8,
                   linewidth=2, label=f'检测阈值 (灵敏度={sensitivity})')

        # 标记边界区域
        ax.axvspan(0, border_margin, color='red', alpha=0.2, label=f'禁止区域({border_margin}px)')
        ax.axvspan(len(projection) - border_margin, len(projection), color='red', alpha=0.2)

        # 标记有效内部区域
        ax.axvspan(border_margin, len(projection) - border_margin, color='lightgreen', alpha=0.1,
                   label='有效内部区域')

        # 绘制边界线
        ax.axvline(x=border_margin, color='red', linestyle='--', alpha=0.8, linewidth=2)
        ax.axvline(x=len(projection) - border_margin, color='red', linestyle='--', alpha=0.8, linewidth=2)

        # 标记内部网格线并绘制正确的波形宽度
        for i, peak in enumerate(internal_peaks):
            pos = peak['position']
            height = peak['height']

            # 根据阈值交点计算正确的波形宽度
            start, end = self._find_threshold_intersections(projection, pos, threshold)

            # 标记波峰位置
            ax.axvline(x=pos, color=color, linestyle='-', alpha=0.8, linewidth=2)
            ax.plot(pos, height, 'o', color=color, markersize=8)

            # 绘制波形区域（基于阈值交点）
            ax.axvspan(start, end, color=color, alpha=0.3)

            # 添加标签
            ax.text(pos, height + max(projection) * 0.05, f'内{i + 1}\n宽度:{end - start}',
                    horizontalalignment='center', color=color, fontsize=8, fontweight='bold')

        # 标记边界线（被排除的波峰）
        for i, peak in enumerate(boundary_peaks):
            pos = peak['position']
            height = peak['height']

            # 标记波峰位置（用X标记表示被排除）
            ax.axvline(x=pos, color='red', linestyle=':', alpha=0.6, linewidth=1)
            ax.plot(pos, height, 'x', color='red', markersize=8, markeredgewidth=2)

            # 添加标签
            ax.text(pos, height + max(projection) * 0.15, f'排除{i + 1}',
                    horizontalalignment='center', color='red', fontsize=7, fontweight='bold')

        total_internal = len(internal_peaks)
        total_boundary = len(boundary_peaks)
        rows_or_cols = total_internal + 1

        ax.set_title(
            f"{title}\n灵敏度: {sensitivity}, 阈值: {threshold:.3f}\n{total_internal}条内部线, {total_boundary}条被排除 → {rows_or_cols}行/列")
        ax.set_xlabel('位置')
        ax.set_ylabel('强度')
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)

    def _plot_detailed_threshold_analysis(self, ax, projection: np.ndarray,
                                          internal_peaks: List[Dict],
                                          boundary_peaks: List[Dict],
                                          sensitivity: float,
                                          title: str, color: str) -> None:
        """详细的阈值分析"""
        x_range = np.arange(len(projection))
        ax.plot(x_range, projection, 'b-', alpha=0.7, linewidth=1, label='投影信号')

        # 计算阈值
        threshold = self._calculate_threshold_from_sensitivity(projection, sensitivity)
        median_value = np.median(projection)
        std_value = np.std(projection)

        # 绘制统计线
        ax.axhline(y=median_value, color='orange', linestyle='--', alpha=0.6,
                   label=f'中位数: {median_value:.3f}')
        ax.axhline(y=median_value + std_value, color='yellow', linestyle='--', alpha=0.6,
                   label=f'+1σ: {median_value + std_value:.3f}')
        ax.axhline(y=median_value + std_value * 2, color='cyan', linestyle='--', alpha=0.6,
                   label=f'+2σ: {median_value + std_value * 2:.3f}')
        ax.axhline(y=threshold, color='purple', linestyle='-', alpha=0.8, linewidth=2,
                   label=f'检测阈值: {threshold:.3f}')

        # 标记波峰
        all_peaks = internal_peaks + boundary_peaks
        for peak in all_peaks:
            pos = peak['position']
            height = peak['height']

            if peak in internal_peaks:
                ax.plot(pos, height, 'o', color=color, markersize=8,
                        label='有效峰值' if peak == internal_peaks[0] else "")
            else:
                ax.plot(pos, height, 'x', color='red', markersize=8, markeredgewidth=2,
                        label='被排除峰值' if peak == boundary_peaks[0] else "")

        ax.set_title(f"{title}\n灵敏度={sensitivity}, 计算公式: 中位数 + 标准差 × 灵敏度 × 2")
        ax.legend(fontsize=7)
        ax.grid(True, alpha=0.3)

    def _plot_waveform_width_analysis(self, ax, projection: np.ndarray,
                                      internal_peaks: List[Dict],
                                      sensitivity: float,
                                      title: str, color: str) -> None:
        """波形宽度分析"""
        x_range = np.arange(len(projection))
        ax.plot(x_range, projection, 'b-', alpha=0.5, linewidth=1, label='投影信号')

        threshold = self._calculate_threshold_from_sensitivity(projection, sensitivity)
        ax.axhline(y=threshold, color='purple', linestyle=':', alpha=0.8, linewidth=2,
                   label=f'阈值: {threshold:.3f}')

        # 分析每个波峰的宽度
        width_info = []
        for i, peak in enumerate(internal_peaks):
            pos = peak['position']
            height = peak['height']

            # 计算基于阈值交点的正确宽度
            start, end = self._find_threshold_intersections(projection, pos, threshold)
            width = end - start

            # 绘制波形区域
            ax.axvspan(start, end, color=color, alpha=0.3)
            ax.axvline(x=pos, color=color, linestyle='-', alpha=0.8, linewidth=2)
            ax.plot(pos, height, 'o', color=color, markersize=8)

            # 标记宽度信息
            ax.annotate('', xy=(start, threshold * 0.8), xytext=(end, threshold * 0.8),
                        arrowprops=dict(arrowstyle='<->', color=color, lw=2))
            ax.text((start + end) / 2, threshold * 0.7, f'{width}px',
                    horizontalalignment='center', color=color, fontweight='bold')

            width_info.append(f"峰{i + 1}: {width}px")

        # 显示宽度统计
        if width_info:
            stats_text = "\n".join(width_info)
            ax.text(0.02, 0.98, f"波形宽度 (阈值交点距离):\n{stats_text}",
                    transform=ax.transAxes, fontsize=8, verticalalignment='top',
                    bbox=dict(boxstyle="round,pad=0.3", facecolor="lightyellow", alpha=0.8))

        ax.set_title(f"{title}\n基于阈值交点的精确宽度测量")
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

        ax.set_title(f'修正后的分割网格\n{rows}行 × {cols}列 = {rows * cols}个区块')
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
