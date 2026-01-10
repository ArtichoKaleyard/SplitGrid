# ui/components/debug_panel.py
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                             QLabel, QComboBox, QScrollArea)
from PyQt6.QtCore import pyqtSignal, Qt
from qfluentwidgets import (CardWidget, PushButton, ComboBox, InfoBar,
                            InfoBarPosition, ScrollArea)
import numpy as np
from typing import Dict, Any, List, Optional
import matplotlib

matplotlib.use('QtAgg')  # 强制使用 Qt 后端
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure


class DebugPanel(CardWidget):
    """
    PyQt6 版本的调试面板
    完全替代原 Tkinter 版本，使用 Fluent Design
    """

    # 信号：用户点击图表设置阈值
    threshold_clicked = pyqtSignal(str, float)  # (direction, sensitivity)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("波形分析调试面板")

        # 当前数据缓存
        self.current_data: Optional[Dict[str, Any]] = None

        # 显示模式
        self.display_modes = {
            "完整分析": "enhanced",
            "投影分析": "simple",
            "Prominence分析": "prominence",
            "优化对比": "optimization"
        }

        self._setup_ui()

    def _setup_ui(self):
        """构建 UI"""
        layout = QVBoxLayout(self)

        # === 顶部控制栏 ===
        control_bar = self._create_control_bar()
        layout.addWidget(control_bar)

        # === Matplotlib 画布（使用 QScrollArea 包裹）===
        scroll_area = ScrollArea(self)
        scroll_area.setWidgetResizable(True)

        # 创建 Figure
        self.figure = Figure(figsize=(14, 9), dpi=100)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setMinimumSize(1400, 900)

        # 绑定鼠标点击事件
        self.canvas.mpl_connect('button_press_event', self._on_canvas_click)

        scroll_area.setWidget(self.canvas)
        layout.addWidget(scroll_area, stretch=1)

        # === 底部提示栏 ===
        hint_label = QLabel("💡 提示: 点击投影图设置阈值 | 使用下拉菜单切换视图")
        hint_label.setStyleSheet("color: #0078D4; font-size: 10pt; padding: 5px;")
        layout.addWidget(hint_label)

    def _create_control_bar(self) -> QWidget:
        """创建顶部控制栏"""
        bar = QWidget()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(10, 5, 10, 5)

        # 显示模式选择
        QLabel("显示模式:", parent=bar).setParent(bar)
        layout.addWidget(QLabel("显示模式:"))

        self.mode_combo = ComboBox()
        self.mode_combo.addItems(list(self.display_modes.keys()))
        self.mode_combo.setCurrentText("完整分析")
        self.mode_combo.currentTextChanged.connect(self._on_mode_changed)
        layout.addWidget(self.mode_combo)

        layout.addStretch()

        # 导出按钮
        export_btn = PushButton("导出图像")
        export_btn.clicked.connect(self._export_figure)
        layout.addWidget(export_btn)

        # 清除按钮
        clear_btn = PushButton("清除显示")
        clear_btn.clicked.connect(self._clear_display)
        layout.addWidget(clear_btn)

        return bar

    def update_display(self, debug_data: Dict[str, Any]):
        """
        更新显示（核心接口）

        Args:
            debug_data: 来自 WaveAnalyzer 的调试数据字典
        """
        self.current_data = debug_data
        self._refresh_display()

    def _refresh_display(self):
        """根据当前模式刷新显示"""
        if not self.current_data:
            return

        mode = self.display_modes[self.mode_combo.currentText()]

        self.figure.clear()

        if mode == "enhanced":
            self._display_enhanced_mode()
        elif mode == "prominence":
            self._display_prominence_mode()
        elif mode == "optimization":
            self._display_optimization_mode()
        else:
            self._display_simple_mode()

        self.canvas.draw()

    def _on_mode_changed(self, text: str):
        """模式切换"""
        self._refresh_display()

    def _on_canvas_click(self, event):
        """处理图表点击事件（交互式设置阈值）"""
        if event.inaxes is None or not self.current_data:
            return

        clicked_threshold = event.ydata
        if clicked_threshold is None:
            return

        # 限制范围
        real_threshold = max(0.001, min(0.999, clicked_threshold))

        # 判断点击的是哪个子图
        ax = event.inaxes
        title = ax.get_title().lower()

        direction = None
        current_signal = None

        if '水平' in title or 'horizontal' in title.lower():
            direction = 'horizontal'
            current_signal = self.current_data.get('h_proj')
        elif '垂直' in title or 'vertical' in title.lower():
            direction = 'vertical'
            current_signal = self.current_data.get('v_proj')

        if direction and current_signal is not None:
            # 反向计算灵敏度
            margin = max(5, int(len(current_signal) * 0.05))
            valid_signal = current_signal[margin:-margin] if len(current_signal) > 2 * margin else current_signal
            if len(valid_signal) == 0:
                valid_signal = current_signal

            noise_floor = np.median(valid_signal)
            threshold_min = max(0.0, noise_floor - 0.1)
            threshold_max = 0.98

            threshold_range = threshold_max - threshold_min
            if threshold_range > 0.01:
                sensitivity = (threshold_max - clicked_threshold) / threshold_range
            else:
                sensitivity = 1.0 - clicked_threshold

            sensitivity = max(0.0, min(1.0, sensitivity))

            # 发射信号
            self.threshold_clicked.emit(direction, sensitivity)

            # 显示提示
            InfoBar.success(
                title="阈值已更新",
                content=f"{direction}方向灵敏度设置为 {sensitivity:.2f}",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                position=InfoBarPosition.TOP_RIGHT,
                duration=2000,
                parent=self
            )

    # ==================== 绘图方法 ====================

    def _display_enhanced_mode(self):
        """完整分析模式（2x3 布局）"""
        data = self.current_data

        ax1 = self.figure.add_subplot(2, 3, 1)
        ax2 = self.figure.add_subplot(2, 3, 2)
        ax3 = self.figure.add_subplot(2, 3, 3)
        ax4 = self.figure.add_subplot(2, 3, 4)
        ax5 = self.figure.add_subplot(2, 3, 5)
        ax6 = self.figure.add_subplot(2, 3, 6)

        # 显示图像
        ax1.imshow(data['corrected_img'], cmap='gray')
        ax1.set_title('透视矫正后图像')
        ax1.axis('off')

        ax2.imshow(data['h_enhanced'], cmap='gray')
        ax2.set_title('水平方向增强')
        ax2.axis('off')

        ax3.imshow(data['v_enhanced'], cmap='gray')
        ax3.set_title('垂直方向增强')
        ax3.axis('off')

        # 投影分析
        self._plot_projection_with_peaks(ax4, data, 'horizontal', "水平投影", "green")
        self._plot_projection_with_peaks(ax5, data, 'vertical', "垂直投影", "blue")

        # 分割概览
        self._plot_split_overview(ax6, data.get('wave_data'))

        self.figure.tight_layout()

    def _display_simple_mode(self):
        """简化模式（1x2 布局）"""
        data = self.current_data

        ax1 = self.figure.add_subplot(1, 2, 1)
        ax2 = self.figure.add_subplot(1, 2, 2)

        self._plot_projection_with_peaks(ax1, data, 'horizontal', "水平投影分析", "green")
        self._plot_projection_with_peaks(ax2, data, 'vertical', "垂直投影分析", "blue")

        self.figure.tight_layout()

    def _display_prominence_mode(self):
        """Prominence 分析模式（2x2 布局）"""
        data = self.current_data

        ax1 = self.figure.add_subplot(2, 2, 1)
        ax2 = self.figure.add_subplot(2, 2, 2)
        ax3 = self.figure.add_subplot(2, 2, 3)
        ax4 = self.figure.add_subplot(2, 2, 4)

        # 详细 prominence 分析
        self._plot_detailed_prominence(ax1, data, 'horizontal', "水平 Prominence", "green")
        self._plot_detailed_prominence(ax2, data, 'vertical', "垂直 Prominence", "blue")

        # 波形宽度分析
        self._plot_waveform_width(ax3, data, 'horizontal', "水平波形宽度", "green")
        self._plot_waveform_width(ax4, data, 'vertical', "垂直波形宽度", "blue")

        self.figure.tight_layout()

    def _display_optimization_mode(self):
        """优化对比模式（2x2 布局）"""
        data = self.current_data

        ax1 = self.figure.add_subplot(2, 2, 1)
        ax2 = self.figure.add_subplot(2, 2, 2)
        ax3 = self.figure.add_subplot(2, 2, 3)
        ax4 = self.figure.add_subplot(2, 2, 4)

        # 间距分布
        self._plot_spacing_distribution(ax1, data['h_internal_peaks'], "水平间距分布", "green")
        self._plot_spacing_distribution(ax2, data['v_internal_peaks'], "垂直间距分布", "blue")

        # 优化标记
        self._plot_optimization_markers(ax3, data, 'horizontal', "水平优化标记", "green")
        self._plot_optimization_markers(ax4, data, 'vertical', "垂直优化标记", "blue")

        self.figure.tight_layout()

    # ==================== 辅助绘图方法 ====================

    def _plot_projection_with_peaks(self, ax, data: Dict, direction: str, title: str, color: str):
        """绘制投影和波峰"""
        if direction == 'horizontal':
            projection = data['h_proj']
            internal_peaks = data['h_internal_peaks']
            boundary_peaks = data['h_boundary_peaks']
            sensitivity = data['sensitivity_h']
            threshold = data['wave_data'].get('h_actual_threshold', 0.5)
        else:
            projection = data['v_proj']
            internal_peaks = data['v_internal_peaks']
            boundary_peaks = data['v_boundary_peaks']
            sensitivity = data['sensitivity_v']
            threshold = data['wave_data'].get('v_actual_threshold', 0.5)

        border_margin = data['border_margin']

        x_range = np.arange(len(projection))
        ax.plot(x_range, projection, 'b-', alpha=0.7, linewidth=1, label='投影信号')

        # 底噪和阈值线
        margin = max(5, int(len(projection) * 0.05))
        valid_signal = projection[margin:-margin] if len(projection) > 2 * margin else projection
        noise_floor = np.median(valid_signal)

        ax.axhline(y=noise_floor, color='gray', linestyle=':', linewidth=1.5, alpha=0.6,
                   label=f'底噪: {noise_floor:.3f}')
        ax.axhline(y=threshold, color='purple', linestyle='--', linewidth=2.5, alpha=0.9,
                   label=f'截断阈值: {threshold:.3f}')

        # 边界区域
        ax.axvspan(0, border_margin, color='red', alpha=0.2, label=f'禁止区域')
        ax.axvspan(len(projection) - border_margin, len(projection), color='red', alpha=0.2)
        ax.axvspan(border_margin, len(projection) - border_margin, color='lightgreen',
                   alpha=0.1, label='有效区域')

        # 绘制波峰
        for i, peak in enumerate(internal_peaks):
            pos = peak['position']
            height = peak['height']
            prominence = peak.get('prominence', 0)
            is_complete = peak.get('is_complete', False)

            peak_color = 'orange' if is_complete else color

            ax.axvline(x=pos, color=peak_color, linestyle='-', alpha=0.8, linewidth=2)

            if is_complete:
                ax.plot(pos, height, 's', color='orange', markersize=10, markeredgewidth=2)
            else:
                ax.plot(pos, height, 'o', color=color, markersize=8)

            # Prominence 线段
            base_height = height - prominence
            ax.plot([pos, pos], [base_height, height], color=peak_color, linewidth=3, alpha=0.5)

            # 标签
            label_text = f'内{i + 1}\nH:{height:.2f}\nP:{prominence:.3f}'
            if is_complete:
                label_text += '\n(补全)'

            ax.text(pos, height + 0.06, label_text,
                    horizontalalignment='center', color=peak_color,
                    fontsize=6, fontweight='bold',
                    bbox=dict(boxstyle='round,pad=0.3', facecolor='white', alpha=0.7))

        # 边界峰
        for i, peak in enumerate(boundary_peaks):
            pos = peak['position']
            height = peak['height']
            ax.axvline(x=pos, color='red', linestyle=':', alpha=0.6, linewidth=1)
            ax.plot(pos, height, 'x', color='red', markersize=8, markeredgewidth=2)
            ax.text(pos, height + 0.08, f'排除{i + 1}',
                    horizontalalignment='center', color='red', fontsize=6, fontweight='bold')

        title_text = f"{title}\n灵敏度: {sensitivity:.2f} | 阈值: {threshold:.3f}\n"
        title_text += f"{len(internal_peaks)}条内部线, {len(boundary_peaks)}条排除\n"
        title_text += "【点击设置阈值】"

        ax.set_title(title_text, fontsize=9)
        ax.set_xlabel('位置')
        ax.set_ylabel('强度')
        ax.legend(fontsize=6, loc='upper right')
        ax.grid(True, alpha=0.3)

    def _plot_detailed_prominence(self, ax, data: Dict, direction: str, title: str, color: str):
        """详细 Prominence 分析"""
        if direction == 'horizontal':
            projection = data['h_proj']
            internal_peaks = data['h_internal_peaks']
            boundary_peaks = data['h_boundary_peaks']
        else:
            projection = data['v_proj']
            internal_peaks = data['v_internal_peaks']
            boundary_peaks = data['v_boundary_peaks']

        x_range = np.arange(len(projection))
        ax.plot(x_range, projection, 'b-', alpha=0.7, linewidth=1, label='投影信号')

        all_peaks = internal_peaks + boundary_peaks
        for peak in all_peaks:
            pos = peak['position']
            height = peak['height']
            prominence = peak.get('prominence', 0)
            is_internal = peak in internal_peaks
            is_complete = peak.get('is_complete', False)

            line_color = 'orange' if is_complete else (color if is_internal else 'red')
            base = height - prominence

            ax.plot([pos, pos], [base, height], color=line_color, linewidth=4, alpha=0.6)

            if is_complete:
                ax.plot(pos, height, 's', color='orange', markersize=10, markeredgewidth=2)
            elif is_internal:
                ax.plot(pos, height, 'o', color=color, markersize=8)
            else:
                ax.plot(pos, height, 'x', color='red', markersize=8, markeredgewidth=2)

            text_y = (height + base) / 2
            ax.text(pos, text_y, f'{prominence:.3f}',
                    rotation=90, verticalalignment='center',
                    color=line_color, fontsize=7, fontweight='bold',
                    bbox=dict(boxstyle='round,pad=0.2', facecolor='white', alpha=0.7))

        ax.set_title(f"{title}\n【点击设置阈值】", fontsize=9)
        ax.legend(fontsize=7)
        ax.grid(True, alpha=0.3)

    def _plot_waveform_width(self, ax, data: Dict, direction: str, title: str, color: str):
        """波形宽度分析"""
        if direction == 'horizontal':
            projection = data['h_proj']
            internal_peaks = data['h_internal_peaks']
        else:
            projection = data['v_proj']
            internal_peaks = data['v_internal_peaks']

        x_range = np.arange(len(projection))
        ax.plot(x_range, projection, 'b-', alpha=0.5, linewidth=1, label='投影信号')

        for i, peak in enumerate(internal_peaks):
            pos = peak['position']
            height = peak['height']
            width = peak.get('width', 0)
            start = peak.get('start', pos)
            end = peak.get('end', pos)
            is_complete = peak.get('is_complete', False)

            peak_color = 'orange' if is_complete else color

            ax.axvspan(start, end, color=peak_color, alpha=0.3)
            ax.axvline(x=pos, color=peak_color, linestyle='-', alpha=0.8, linewidth=2)

            if is_complete:
                ax.plot(pos, height, 's', color='orange', markersize=10, markeredgewidth=2)
            else:
                ax.plot(pos, height, 'o', color=color, markersize=8)

            label = f'{width}px'
            if is_complete:
                label += '(补全)'

            ax.text((start + end) / 2, height * 0.9, label,
                    horizontalalignment='center', color=peak_color,
                    fontweight='bold', fontsize=8)

        ax.set_title(title, fontsize=9)
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)

    def _plot_spacing_distribution(self, ax, internal_peaks: List[Dict], title: str, color: str):
        """间距分布直方图"""
        if len(internal_peaks) < 2:
            ax.text(0.5, 0.5, '波峰数量不足', ha='center', va='center', transform=ax.transAxes)
            ax.set_title(title)
            return

        positions = [p['position'] for p in internal_peaks]
        gaps = [positions[i + 1] - positions[i] for i in range(len(positions) - 1)]

        if not gaps:
            ax.text(0.5, 0.5, '无间距数据', ha='center', va='center', transform=ax.transAxes)
            ax.set_title(title)
            return

        median_gap = np.median(gaps)
        mean_gap = np.mean(gaps)
        std_gap = np.std(gaps)
        cv = (std_gap / mean_gap * 100) if mean_gap > 0 else 0

        ax.hist(gaps, bins=max(5, len(gaps) // 2), color=color, alpha=0.6, edgecolor='black')

        ax.axvline(x=median_gap, color='red', linestyle='--', linewidth=2,
                   label=f'中位数: {median_gap:.1f}')
        ax.axvline(x=mean_gap, color='orange', linestyle='--', linewidth=2,
                   label=f'均值: {mean_gap:.1f}')

        ax.axvspan(0, median_gap * 0.3, color='red', alpha=0.2, label='异常近')
        ax.axvspan(median_gap * 1.8, median_gap * 2.2, color='orange', alpha=0.2, label='可能缺失')

        stats_text = f"间距统计:\n中位数: {median_gap:.1f}px\n均值: {mean_gap:.1f}px\n"
        stats_text += f"标准差: {std_gap:.1f}px\n变异系数: {cv:.1f}%"

        ax.text(0.98, 0.98, stats_text, transform=ax.transAxes,
                fontsize=8, verticalalignment='top', horizontalalignment='right',
                bbox=dict(boxstyle='round,pad=0.5', facecolor='lightyellow', alpha=0.8))

        ax.set_title(f"{title}\n变异系数={cv:.1f}%", fontsize=9)
        ax.set_xlabel('间距 (像素)')
        ax.set_ylabel('频数')
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3, axis='y')

    def _plot_optimization_markers(self, ax, data: Dict, direction: str, title: str, color: str):
        """优化标记"""
        if direction == 'horizontal':
            projection = data['h_proj']
            internal_peaks = data['h_internal_peaks']
        else:
            projection = data['v_proj']
            internal_peaks = data['v_internal_peaks']

        x_range = np.arange(len(projection))
        ax.plot(x_range, projection, 'b-', alpha=0.5, linewidth=1, label='投影信号')

        if not internal_peaks:
            ax.text(0.5, 0.5, '无波峰数据', ha='center', va='center', transform=ax.transAxes)
            ax.set_title(title)
            return

        original_peaks = [p for p in internal_peaks if not p.get('is_complete', False)]
        complete_peaks = [p for p in internal_peaks if p.get('is_complete', False)]

        for i, peak in enumerate(original_peaks):
            pos = peak['position']
            height = peak['height']
            ax.axvline(x=pos, color=color, linestyle='-', alpha=0.8, linewidth=2)
            ax.plot(pos, height, 'o', color=color, markersize=8,
                    label='原始波峰' if i == 0 else "")

        for i, peak in enumerate(complete_peaks):
            pos = peak['position']
            height = peak['height']
            ax.axvline(x=pos, color='orange', linestyle='--', alpha=0.8, linewidth=2)
            ax.plot(pos, height, 's', color='orange', markersize=10, markeredgewidth=2,
                    label='补全波峰' if i == 0 else "")
            ax.text(pos, height + max(projection) * 0.05, f'补全#{i + 1}',
                    horizontalalignment='center', color='orange',
                    fontsize=8, fontweight='bold')

        stats_text = f"优化统计:\n原始: {len(original_peaks)}个\n补全: {len(complete_peaks)}个\n"
        stats_text += f"总计: {len(internal_peaks)}个"

        ax.text(0.02, 0.98, stats_text, transform=ax.transAxes,
                fontsize=9, verticalalignment='top',
                bbox=dict(boxstyle='round,pad=0.5', facecolor='lightblue', alpha=0.8))

        ax.set_title(title, fontsize=9)
        ax.set_xlabel('位置')
        ax.set_ylabel('强度')
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)

    def _plot_split_overview(self, ax, wave_data: Optional[Dict]):
        """分割结果概览"""
        if not wave_data:
            ax.text(0.5, 0.5, '无波峰数据', ha='center', va='center', transform=ax.transAxes)
            ax.set_title('分割概览')
            return

        h_lines = wave_data.get('h_split_lines', [])
        v_lines = wave_data.get('v_split_lines', [])
        shape = wave_data.get('corrected_shape', (100, 100))

        height, width = shape[:2]

        for line_pos in h_lines:
            ax.axhline(y=line_pos, color='green', linestyle='-', alpha=0.7, linewidth=2)

        for line_pos in v_lines:
            ax.axvline(x=line_pos, color='blue', linestyle='-', alpha=0.7, linewidth=2)

        ax.set_xlim(0, width)
        ax.set_ylim(height, 0)
        ax.set_aspect('equal')

        rows = len(h_lines) + 1
        cols = len(v_lines) + 1

        ax.set_title(f'分割网格\n{rows}行 × {cols}列 = {rows * cols}个区块', fontsize=9)
        ax.set_xlabel('宽度')
        ax.set_ylabel('高度')
        ax.grid(True, alpha=0.3)

    # ==================== 工具方法 ====================

    def _export_figure(self):
        """导出当前图像"""
        if not self.current_data:
            InfoBar.warning(
                title="无法导出",
                content="没有可导出的数据",
                parent=self
            )
            return

        from PyQt6.QtWidgets import QFileDialog

        filename, _ = QFileDialog.getSaveFileName(
            self,
            "导出调试图像",
            "",
            "PNG Files (*.png);;PDF Files (*.pdf);;All Files (*)"
        )

        if filename:
            try:
                self.figure.savefig(filename, dpi=300, bbox_inches='tight')
                InfoBar.success(
                    title="导出成功",
                    content=f"已保存到 {filename}",
                    parent=self
                )
            except Exception as e:
                InfoBar.error(
                    title="导出失败",
                    content=str(e),
                    parent=self
                )

    def _clear_display(self):
        """清除显示"""
        self.figure.clear()
        self.canvas.draw()
        self.current_data = None

        InfoBar.info(
            title="已清除",
            content="调试面板已清空",
            parent=self
        )
