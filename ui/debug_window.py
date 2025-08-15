# ui/debug_window.py
import tkinter as tk
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import numpy as np
from typing import List, Dict, Any, Optional


class DebugWindow:
    """调试窗口类 - 修复版，显示严格边界过滤结果"""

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
        self.window.title("波形分析调试窗口 - 严格边界过滤")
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
        tk.Radiobutton(mode_frame, text="边界检测", variable=self.display_mode,
                       value="boundary", command=self.refresh_display).pack(side=tk.LEFT)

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
                              border_margin: int = 10) -> None:
        """
        修复版：显示波形分析结果，包含严格边界过滤信息
        """
        if not self.is_visible or self.figure is None:
            return

        # 保存当前数据
        self.current_data = {
            'h_proj': h_proj, 'v_proj': v_proj,
            'h_internal_peaks': h_internal_peaks, 'v_internal_peaks': v_internal_peaks,
            'h_boundary_peaks': h_boundary_peaks, 'v_boundary_peaks': v_boundary_peaks,
            'corrected_img': corrected_img, 'h_enhanced': h_enhanced,
            'v_enhanced': v_enhanced, 'wave_data': wave_data,
            'border_margin': border_margin
        }

        self.refresh_display()

    def refresh_display(self) -> None:
        """刷新显示"""
        if not self.current_data or not self.figure:
            return

        mode = self.display_mode.get()

        if mode == "enhanced":
            self._display_enhanced_mode()
        elif mode == "boundary":
            self._display_boundary_mode()
        else:
            self._display_simple_mode()

        self.canvas.draw()

    def _display_enhanced_mode(self) -> None:
        """完整分析模式 - 显示所有处理步骤"""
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

        # 显示水平投影和严格边界过滤
        self._plot_projection_with_strict_boundary_filter(ax4, data['h_proj'],
                                                          data['h_internal_peaks'],
                                                          data['h_boundary_peaks'],
                                                          data.get('border_margin', 10),
                                                          "水平投影", "green")

        # 显示垂直投影和严格边界过滤
        self._plot_projection_with_strict_boundary_filter(ax5, data['v_proj'],
                                                          data['v_internal_peaks'],
                                                          data['v_boundary_peaks'],
                                                          data.get('border_margin', 10),
                                                          "垂直投影", "blue")

        # 显示分割结果概览
        self._plot_split_overview(ax6, data['wave_data'])

        self.figure.tight_layout()

    def _display_boundary_mode(self) -> None:
        """边界检测专用模式"""
        self.figure.clear()

        data = self.current_data

        # 创建2x2的子图布局
        ax1 = self.figure.add_subplot(2, 2, 1)
        ax2 = self.figure.add_subplot(2, 2, 2)
        ax3 = self.figure.add_subplot(2, 2, 3)
        ax4 = self.figure.add_subplot(2, 2, 4)

        # 矫正图像上叠加检测结果
        self._plot_image_with_detected_lines(ax1, data)

        # 详细的水平投影边界分析
        self._plot_detailed_strict_boundary_analysis(ax2, data['h_proj'],
                                                     data['h_internal_peaks'],
                                                     data['h_boundary_peaks'],
                                                     data.get('border_margin', 10),
                                                     "水平投影严格边界分析", "green")

        # 详细的垂直投影边界分析
        self._plot_detailed_strict_boundary_analysis(ax3, data['v_proj'],
                                                     data['v_internal_peaks'],
                                                     data['v_boundary_peaks'],
                                                     data.get('border_margin', 10),
                                                     "垂直投影严格边界分析", "blue")

        # 统计信息
        self._plot_detection_statistics(ax4, data)

        self.figure.tight_layout()

    def _display_simple_mode(self) -> None:
        """简化显示模式 - 只显示关键信息"""
        self.figure.clear()

        data = self.current_data

        # 创建1x2的子图布局
        ax1 = self.figure.add_subplot(1, 2, 1)
        ax2 = self.figure.add_subplot(1, 2, 2)

        # 显示水平投影和波峰
        self._plot_projection_with_strict_boundary_filter(ax1, data['h_proj'],
                                                          data['h_internal_peaks'],
                                                          data['h_boundary_peaks'],
                                                          data.get('border_margin', 10),
                                                          "水平投影分析", "green")

        # 显示垂直投影和波峰
        self._plot_projection_with_strict_boundary_filter(ax2, data['v_proj'],
                                                          data['v_internal_peaks'],
                                                          data['v_boundary_peaks'],
                                                          data.get('border_margin', 10),
                                                          "垂直投影分析", "blue")

        self.figure.tight_layout()

    def _plot_projection_with_strict_boundary_filter(self, ax, projection: np.ndarray,
                                                     internal_peaks: List[Dict],
                                                     boundary_peaks: List[Dict],
                                                     border_margin: int,
                                                     title: str, color: str) -> None:
        """修复版：绘制投影和严格边界过滤结果"""
        x_range = np.arange(len(projection))
        ax.plot(x_range, projection, 'b-', alpha=0.7, linewidth=1, label='投影信号')

        # 严格标记边界区域（完全排除）
        ax.axvspan(0, border_margin, color='red', alpha=0.2, label=f'禁止区域({border_margin}px)')
        ax.axvspan(len(projection) - border_margin, len(projection), color='red', alpha=0.2)

        # 标记有效内部区域
        ax.axvspan(border_margin, len(projection) - border_margin, color='lightgreen', alpha=0.1,
                   label='有效内部区域')

        # 绘制边界线
        ax.axvline(x=border_margin, color='red', linestyle='--', alpha=0.8, linewidth=2)
        ax.axvline(x=len(projection) - border_margin, color='red', linestyle='--', alpha=0.8, linewidth=2)

        # **修复：添加根据灵敏度设定的判定线**
        if len(internal_peaks) > 0 or len(boundary_peaks) > 0:
            # 计算阈值（使用与波峰检测相同的方法）
            threshold = self._calculate_display_threshold(projection, internal_peaks, boundary_peaks)
            ax.axhline(y=threshold, color='purple', linestyle=':', alpha=0.8,
                       linewidth=2, label=f'检测阈值 ({threshold:.3f})')

        # 标记内部网格线（只有在有效区域内的）
        for i, peak in enumerate(internal_peaks):
            pos = peak['position']
            height = peak['height']
            start = peak.get('start', pos)
            end = peak.get('end', pos)

            # 标记波峰位置
            ax.axvline(x=pos, color=color, linestyle='-', alpha=0.8, linewidth=2)
            ax.plot(pos, height, 'o', color=color, markersize=8)

            # **修复：只有在有效内部区域的才标记为内部区域**
            if border_margin <= pos <= len(projection) - border_margin:
                ax.axvspan(start, end, color=color, alpha=0.3)

            # 添加标签
            ax.text(pos, height + max(projection) * 0.05, f'内{i + 1}',
                    horizontalalignment='center', color=color, fontsize=8, fontweight='bold')

        # 标记边界线（被排除的波峰）
        for i, peak in enumerate(boundary_peaks):
            pos = peak['position']
            height = peak['height']
            start = peak.get('start', pos)
            end = peak.get('end', pos)

            # 标记波峰位置（用X标记表示被排除）
            ax.axvline(x=pos, color='red', linestyle=':', alpha=0.6, linewidth=1)
            ax.plot(pos, height, 'x', color='red', markersize=8, markeredgewidth=2)

            # **修复：边界区域不显示区域标记，只显示排除标记**
            # 添加标签
            ax.text(pos, height + max(projection) * 0.15, f'排除{i + 1}',
                    horizontalalignment='center', color='red', fontsize=7, fontweight='bold')

        total_internal = len(internal_peaks)
        total_boundary = len(boundary_peaks)
        rows_or_cols = total_internal + 1

        ax.set_title(
            f"{title}\n严格过滤: {total_internal}条内部线, {total_boundary}条被排除 → {rows_or_cols}行/列\n边界: {border_margin}px (严格执行)")
        ax.set_xlabel('位置')
        ax.set_ylabel('强度')
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)

    def _calculate_display_threshold(self, projection: np.ndarray,
                                     internal_peaks: List[Dict],
                                     boundary_peaks: List[Dict]) -> float:
        """计算显示用的阈值线"""
        all_peaks = internal_peaks + boundary_peaks
        if not all_peaks:
            return np.median(projection)

        # 取最小的峰值高度作为阈值的近似值
        min_peak_height = min(peak['height'] for peak in all_peaks)
        return min_peak_height * 0.9  # 稍微低一点以便可视化

    def _plot_detailed_strict_boundary_analysis(self, ax, projection: np.ndarray,
                                                internal_peaks: List[Dict],
                                                boundary_peaks: List[Dict],
                                                border_margin: int,
                                                title: str, color: str) -> None:
        """修复版：绘制详细的严格边界分析"""
        x_range = np.arange(len(projection))
        ax.plot(x_range, projection, 'b-', alpha=0.5, label='原始信号')

        # 严格边界线
        ax.axvline(x=border_margin, color='red', linestyle='--', alpha=0.8, linewidth=2,
                   label=f'严格边界({border_margin}px)')
        ax.axvline(x=len(projection) - border_margin, color='red', linestyle='--', alpha=0.8, linewidth=2)

        # 标记禁止区域
        ax.axvspan(0, border_margin, color='red', alpha=0.2)
        ax.axvspan(len(projection) - border_margin, len(projection), color='red', alpha=0.2)

        # 绘制所有峰值的分类结果
        all_peaks = internal_peaks + boundary_peaks

        for peak in all_peaks:
            pos = peak['position']
            height = peak['height']

            if peak in internal_peaks:
                ax.plot(pos, height, 'o', color=color, markersize=10,
                        label='有效内部线' if peak == internal_peaks[0] else "")
                ax.text(pos, height + max(projection) * 0.1, f'{pos}✓',
                        horizontalalignment='center', color=color, fontsize=8, fontweight='bold')
            else:
                ax.plot(pos, height, 'x', color='red', markersize=10, markeredgewidth=2,
                        label='被排除' if peak == boundary_peaks[0] else "")
                ax.text(pos, height + max(projection) * 0.1, f'{pos}✗',
                        horizontalalignment='center', color='red', fontsize=8, fontweight='bold')

        ax.set_title(f"{title}")
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)

    def _plot_image_with_detected_lines(self, ax, data: Dict) -> None:
        """在图像上叠加检测到的线条"""
        img = data['corrected_img']
        ax.imshow(img, cmap='gray')

        # 绘制检测到的水平线（仅内部网格线）
        for peak in data['h_internal_peaks']:
            y = peak['position']
            ax.axhline(y=y, color='green', linewidth=2, alpha=0.8)
            ax.text(img.shape[1] * 0.02, y, f'H{peak["position"]}',
                    color='green', fontsize=8, fontweight='bold')

        # 绘制检测到的垂直线（仅内部网格线）
        for peak in data['v_internal_peaks']:
            x = peak['position']
            ax.axvline(x=x, color='blue', linewidth=2, alpha=0.8)
            ax.text(x, img.shape[0] * 0.02, f'V{peak["position"]}',
                    color='blue', fontsize=8, fontweight='bold', rotation=90)

        # 显示被排除的边界线（虚线）
        for peak in data['h_boundary_peaks']:
            y = peak['position']
            ax.axhline(y=y, color='red', linewidth=1, alpha=0.4, linestyle=':')
            ax.text(img.shape[1] * 0.95, y, f'排除',
                    color='red', fontsize=6, horizontalalignment='right')

        for peak in data['v_boundary_peaks']:
            x = peak['position']
            ax.axvline(x=x, color='red', linewidth=1, alpha=0.4, linestyle=':')
            ax.text(x, img.shape[0] * 0.95, f'排除',
                    color='red', fontsize=6, rotation=90, verticalalignment='top')

        # 显示边界区域
        border_margin = data.get('border_margin', 10)
        ax.axhspan(0, border_margin, color='red', alpha=0.15)
        ax.axhspan(img.shape[0] - border_margin, img.shape[0], color='red', alpha=0.15)
        ax.axvspan(0, border_margin, color='red', alpha=0.15)
        ax.axvspan(img.shape[1] - border_margin, img.shape[1], color='red', alpha=0.15)

        ax.set_title(f'检测结果: 严格边界过滤\n边距: {border_margin}px (红色区域完全排除)')
        ax.axis('off')

    def _plot_detection_statistics(self, ax, data: Dict) -> None:
        """绘制检测统计信息"""
        ax.axis('off')

        h_internal = len(data['h_internal_peaks'])
        h_boundary = len(data['h_boundary_peaks'])
        v_internal = len(data['v_internal_peaks'])
        v_boundary = len(data['v_boundary_peaks'])
        border_margin = data.get('border_margin', 10)

        rows = h_internal + 1
        cols = v_internal + 1

        # 计算有效区域
        img_shape = data['corrected_img'].shape
        h_effective_area = f"[{border_margin}, {img_shape[0] - border_margin}]"
        v_effective_area = f"[{border_margin}, {img_shape[1] - border_margin}]"

        stats_text = f"""严格边界过滤统计:

边界设置:
  • 严格边距: {border_margin} 像素
  • 完全排除边界区域内的所有波峰

有效检测区域:
  • 水平方向: {h_effective_area}
  • 垂直方向: {v_effective_area}

水平方向:
  • 有效内部线: {h_internal} 条
  • 被排除波峰: {h_boundary} 条
  • 推荐行数: {rows}

垂直方向:
  • 有效内部线: {v_internal} 条  
  • 被排除波峰: {v_boundary} 条
  • 推荐列数: {cols}

最终分割:
  • {rows} 行 × {cols} 列
  • 总计: {rows * cols} 个区块

严格执行原则:
  ✓ 边界区域内波峰完全排除
  ✓ 只计算有效区域内的网格线
  ✓ 确保边界设置有实际效果
"""

        ax.text(0.05, 0.95, stats_text, transform=ax.transAxes, fontsize=9,
                verticalalignment='top', fontfamily='monospace',
                bbox=dict(boxstyle="round,pad=0.5", facecolor="lightblue", alpha=0.8))

        ax.set_title('严格边界过滤统计')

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

        ax.set_title(f'严格过滤后的分割网格\n{rows}行 × {cols}列 = {rows * cols}个区块')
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
