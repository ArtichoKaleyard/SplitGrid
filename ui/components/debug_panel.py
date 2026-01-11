# ui/components/debug_panel.py
import numpy as np
from typing import Dict, Any, List, Optional
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QScrollArea, QGridLayout, QSizePolicy)
from PyQt6.QtCore import pyqtSignal, Qt, QPointF, QRectF
from PyQt6.QtGui import (QPainter, QPen, QColor, QPainterPath, QBrush,
                         QImage, QPixmap, QFontMetrics, QLinearGradient)

from qfluentwidgets import (CardWidget, PushButton, ComboBox, InfoBar,
                            InfoBarPosition, ScrollArea, isDarkTheme, themeColor)


class GraphBase(CardWidget):
    """图表基类，处理通用样式和主题"""

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.title = title
        self.setMinimumSize(400, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def _get_colors(self):
        """获取适应当前主题的颜色配置"""
        is_dark = isDarkTheme()
        return {
            'bg': QColor(32, 32, 32) if is_dark else QColor(255, 255, 255),
            'text': QColor(255, 255, 255) if is_dark else QColor(0, 0, 0),
            'grid': QColor(60, 60, 60) if is_dark else QColor(220, 220, 220),
            'axis': QColor(100, 100, 100) if is_dark else QColor(150, 150, 150),
            'primary': themeColor(),
            'threshold': QColor(255, 0, 255),  # 紫色
            'peak_internal': themeColor(),  # 主题色
            'peak_boundary': QColor(255, 80, 80),  # 红色
            'peak_complete': QColor(255, 165, 0)  # 橙色
        }

    def paintEvent(self, event):
        super().paintEvent(event)  # 绘制 CardWidget 的背景和圆角

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 绘制标题
        colors = self._get_colors()
        painter.setPen(colors['text'])
        font = painter.font()
        font.setBold(True)
        font.setPointSize(10)
        painter.setFont(font)

        rect = self.contentsRect()
        # 标题区域
        title_rect = QRectF(rect.x() + 15, rect.y() + 10, rect.width() - 30, 25)
        painter.drawText(title_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.title)


class ImageGraph(GraphBase):
    """用于显示灰度图像的组件"""

    def __init__(self, title: str, image_data: np.ndarray, parent=None):
        super().__init__(title, parent)
        self.image_data = image_data

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.image_data is None:
            return

        painter = QPainter(self)
        rect = self.contentsRect()
        # 留出标题空间
        draw_rect = rect.adjusted(10, 40, -10, -10)

        # 将 numpy 数组转换为 QImage
        img = self.image_data
        if img.dtype != np.uint8:
            img = (img * 255).astype(np.uint8)

        height, width = img.shape
        bytes_per_line = width
        q_img = QImage(img.data, width, height, bytes_per_line, QImage.Format.Format_Grayscale8)

        # 保持比例缩放绘制
        # 修正：draw_rect.size() 已经是 QSize，无需调用 toSize()
        scaled_pixmap = QPixmap.fromImage(q_img).scaled(
            draw_rect.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )

        # 居中绘制
        x = draw_rect.x() + (draw_rect.width() - scaled_pixmap.width()) / 2
        y = draw_rect.y() + (draw_rect.height() - scaled_pixmap.height()) / 2
        painter.drawPixmap(int(x), int(y), scaled_pixmap)


class WaveformGraph(GraphBase):
    """
    波形分析图表组件 (专业版)
    核心特性：
    1. 动态Y轴范围：根据信号强度和阈值自动缩放
    2. 交互式阈值反算：点击Y轴位置 -> 反算出对应的灵敏度(Sensitivity)
    3. 所见即所得：点击哪里，阈值线就设在哪里
    """
    threshold_clicked = pyqtSignal(str, float)  # (direction, sensitivity)

    def __init__(self, title: str, projection: np.ndarray,
                 info_data: Dict[str, Any], direction: str, parent=None):
        super().__init__(title, parent)
        self.projection = projection
        self.info = info_data
        self.direction = direction
        self.setMouseTracking(True)
        self.hover_pos: Optional[QPointF] = None

        # 提取关键数据
        key_prefix = 'h_' if direction == 'horizontal' else 'v_'
        self.internal_peaks = info_data.get(f'{key_prefix}internal_peaks', [])
        self.boundary_peaks = info_data.get(f'{key_prefix}boundary_peaks', [])
        self.border_margin = info_data.get('border_margin', 10)

        # 获取当前实际阈值和灵敏度
        self.actual_threshold = info_data.get('wave_data', {}).get(f'{key_prefix}actual_threshold', 0.5)
        self.sensitivity = info_data.get(f'sensitivity_{"h" if direction == "horizontal" else "v"}', 0.5)

        # === 1. 预计算统计数据 (用于动态范围和反算) ===
        self._calculate_stats()

    def _calculate_stats(self):
        """计算信号统计特征，用于确定Y轴范围和反算灵敏度"""
        data = self.projection
        if data is None or len(data) == 0:
            self.y_min, self.y_max = 0.0, 1.0
            self.noise_floor = 0.0
            return

        # 1. 计算底噪 (去除边缘)
        margin = max(5, int(len(data) * 0.05))
        valid_signal = data[margin:-margin] if len(data) > 2 * margin else data
        if len(valid_signal) == 0: valid_signal = data

        self.noise_floor = float(np.median(valid_signal))
        signal_max = float(np.max(valid_signal))
        signal_min = float(np.min(valid_signal))

        # 2. 收集所有需要显示的Y值，确定动态范围
        y_values = [self.actual_threshold, self.noise_floor, signal_min, signal_max]
        y_values.extend(data[::10])  # 采样添加部分数据点

        # 添加峰值高度
        for peak in self.internal_peaks + self.boundary_peaks:
            y_values.append(peak['height'])
            if 'prominence' in peak:
                y_values.append(peak['height'] - peak['prominence'])

        # 计算显示范围 (留出padding)
        self.y_min = max(0.0, min(y_values) - 0.08)
        self.y_max = min(1.0, max(y_values) + 0.12)

        # 确保最小显示范围，防止直线时缩放过大
        if self.y_max - self.y_min < 0.2:
            center = (self.y_max + self.y_min) / 2
            self.y_min = max(0.0, center - 0.15)
            self.y_max = min(1.0, center + 0.15)

    def _val_to_y(self, val, rect_height, rect_top):
        """数值 -> 像素Y坐标"""
        if self.y_max == self.y_min: return rect_top
        ratio = (val - self.y_min) / (self.y_max - self.y_min)
        # Y轴向下增长，所以是用 bottom - height * ratio
        return (rect_top + rect_height) - (ratio * rect_height)

    def _y_to_val(self, y_px, rect_height, rect_top):
        """像素Y坐标 -> 数值"""
        if rect_height == 0: return 0.0
        # 反算: ratio = (bottom - y) / height
        rect_bottom = rect_top + rect_height
        ratio = (rect_bottom - y_px) / rect_height
        val = self.y_min + ratio * (self.y_max - self.y_min)
        return val

    def mousePressEvent(self, event):
        """处理点击：反算灵敏度"""
        rect = self.contentsRect()
        graph_rect = rect.adjusted(40, 40, -20, -30)

        if graph_rect.contains(event.position().toPoint()):
            # 1. 获取点击处的实际数值 (Threshold)
            click_y_px = event.position().y()
            clicked_threshold = self._y_to_val(click_y_px, graph_rect.height(), graph_rect.top())

            # 限制点击有效范围
            clicked_threshold = max(0.001, min(0.999, clicked_threshold))

            # 2. 反算灵敏度 (参考 Tkinter _on_canvas_click 逻辑)
            # 正向公式: T = 0.98 - S * (0.98 - threshold_min)
            # 反向公式: S = (0.98 - T) / (0.98 - threshold_min)

            # 阈值下限 (底噪 - 0.1)
            threshold_min = max(0.0, self.noise_floor - 0.1)
            threshold_max = 0.98
            threshold_range = threshold_max - threshold_min

            sensitivity = 0.5  # 默认

            if threshold_range > 0.01:
                sensitivity = (threshold_max - clicked_threshold) / threshold_range
            else:
                # 退化情况
                sensitivity = 1.0 - clicked_threshold

            # 约束范围
            sensitivity = max(0.01, min(0.99, sensitivity))

            # 发射信号
            self.threshold_clicked.emit(self.direction, sensitivity)

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        rect = self.contentsRect()
        graph_rect = rect.adjusted(40, 40, -20, -30)
        if graph_rect.contains(event.position().toPoint()):
            self.hover_pos = event.position()
            self.update()
        else:
            if self.hover_pos:
                self.hover_pos = None
                self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.hover_pos = None
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        colors = self._get_colors()
        rect = self.contentsRect()
        graph_rect = rect.adjusted(40, 40, -20, -30)  # 左下右上

        if self.projection is None or len(self.projection) < 2:
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "无数据")
            return

        data_len = len(self.projection)

        # 辅助转换函数 (闭包)
        def val_to_y(v):
            return self._val_to_y(v, graph_rect.height(), graph_rect.top())

        def idx_to_x(i):
            return graph_rect.left() + (i / (data_len - 1)) * graph_rect.width()

        # === 1. 绘制背景区域 (禁止区) ===
        margin_px = self.border_margin * (graph_rect.width() / data_len)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 80, 80, 20))  # 淡红
        painter.drawRect(QRectF(graph_rect.left(), graph_rect.top(), margin_px, graph_rect.height()))
        painter.drawRect(QRectF(graph_rect.right() - margin_px, graph_rect.top(), margin_px, graph_rect.height()))

        # === 2. 绘制参考线 (底噪 & 阈值) ===

        # 底噪线 (灰色虚线)
        noise_y = val_to_y(self.noise_floor)
        if graph_rect.top() <= noise_y <= graph_rect.bottom():
            painter.setPen(QPen(QColor(150, 150, 150), 1, Qt.PenStyle.DotLine))
            painter.drawLine(QPointF(graph_rect.left(), noise_y), QPointF(graph_rect.right(), noise_y))
            painter.drawText(QPointF(graph_rect.left() + 5, noise_y - 2), "Noise")

        # 阈值线 (紫色虚线 - 核心交互线)
        thresh_y = val_to_y(self.actual_threshold)
        if graph_rect.top() <= thresh_y <= graph_rect.bottom():
            painter.setPen(QPen(colors['threshold'], 2, Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(graph_rect.left(), thresh_y), QPointF(graph_rect.right(), thresh_y))
            # 阈值标签
            painter.drawText(QPointF(graph_rect.right() - 45, thresh_y - 5), f"T:{self.actual_threshold:.3f}")

        # === 3. 绘制波形 (动态范围) ===
        path = QPainterPath()
        start_y = val_to_y(self.projection[0])
        path.moveTo(idx_to_x(0), start_y)

        # 简化绘图点数以提升性能 (如果点太多)
        step = 1 if data_len < 2000 else 2
        for i in range(1, data_len, step):
            # 限制Y在绘图区内 (虽然clip可以做，但计算一下更好)
            y = val_to_y(self.projection[i])
            path.lineTo(idx_to_x(i), y)

        painter.setPen(QPen(colors['primary'], 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)

        # 使用 Clip 防止波形画出界
        painter.save()
        painter.setClipRect(graph_rect)
        painter.drawPath(path)

        # 填充波形下方
        fill_path = QPainterPath(path)
        # 需要闭合到底部 (注意这里的底部是 val_to_y(self.y_min))
        bottom_y = val_to_y(self.y_min)
        fill_path.lineTo(idx_to_x(data_len - 1), bottom_y)
        fill_path.lineTo(idx_to_x(0), bottom_y)
        fill_path.closeSubpath()

        fill_color = QColor(colors['primary'])
        fill_color.setAlpha(30)
        painter.setBrush(fill_color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(fill_path)
        painter.restore()

        # === 4. 绘制波峰标记 ===
        def draw_peak(peak, color, shape):
            idx = peak['position']
            h = peak['height']
            prom = peak.get('prominence', 0)

            px, py = idx_to_x(idx), val_to_y(h)
            base_y = val_to_y(h - prom)

            # 仅在范围内绘制
            if not (graph_rect.left() <= px <= graph_rect.right()): return

            painter.setPen(QPen(color, 2))
            painter.drawLine(QPointF(px, base_y), QPointF(px, py))  # Prominence 线

            painter.setBrush(colors['bg'])
            if shape == 'rect':
                painter.drawRect(QRectF(px - 4, py - 4, 8, 8))
            elif shape == 'x':
                painter.drawLine(QPointF(px - 3, py - 3), QPointF(px + 3, py + 3))
                painter.drawLine(QPointF(px - 3, py + 3), QPointF(px + 3, py - 3))
            else:
                painter.drawEllipse(QPointF(px, py), 4, 4)

        painter.save()
        painter.setClipRect(graph_rect.adjusted(-5, -5, 5, 5))  # 稍微放宽一点 clip 防止标记被切

        c_internal, c_complete = 0, 0
        for p in self.internal_peaks:
            if p.get('is_complete'):
                c_complete += 1
                draw_peak(p, colors['peak_complete'], 'rect')
            else:
                c_internal += 1
                draw_peak(p, colors['peak_internal'], 'circle')

        for p in self.boundary_peaks:
            draw_peak(p, colors['peak_boundary'], 'x')

        painter.restore()

        # === 5. 十字光标 (交互反馈) ===
        if self.hover_pos:
            mx = max(graph_rect.left(), min(graph_rect.right(), self.hover_pos.x()))
            my = max(graph_rect.top(), min(graph_rect.bottom(), self.hover_pos.y()))

            # 计算数据值
            cursor_val = self._y_to_val(my, graph_rect.height(), graph_rect.top())

            # 计算X索引
            ratio_x = (mx - graph_rect.left()) / graph_rect.width()
            idx = int(ratio_x * (data_len - 1))
            idx = max(0, min(data_len - 1, idx))
            real_hx = idx_to_x(idx)
            wave_val = self.projection[idx]

            # 绘制十字线
            painter.setPen(QPen(colors['text'], 1, Qt.PenStyle.DotLine))
            painter.drawLine(QPointF(real_hx, graph_rect.top()), QPointF(real_hx, graph_rect.bottom()))
            painter.drawLine(QPointF(graph_rect.left(), my), QPointF(graph_rect.right(), my))

            # 交点 (光标位置)
            painter.setBrush(colors['bg'])
            painter.setPen(QPen(colors['threshold'], 2))  # 用阈值色暗示这是设定点
            painter.drawEllipse(QPointF(real_hx, my), 4, 4)

            # Tooltip
            tooltip = f"Pos: {idx}\nClick T: {cursor_val:.3f}\nSignal: {wave_val:.3f}"

            fm = QFontMetrics(painter.font())
            tw = fm.horizontalAdvance("Click T: 0.000") + 20
            th = fm.height() * 3 + 15

            tip_x, tip_y = real_hx + 10, my - th - 10
            if tip_x + tw > graph_rect.right(): tip_x = real_hx - tw - 10
            if tip_y < graph_rect.top(): tip_y = my + 10

            painter.setBrush(QColor(0, 0, 0, 180))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(QRectF(tip_x, tip_y, tw, th), 4, 4)
            painter.setPen(Qt.GlobalColor.white)
            painter.drawText(QRectF(tip_x, tip_y, tw, th), Qt.AlignmentFlag.AlignCenter, tooltip)

        # === 6. 图例 (右上角) ===
        info_w, info_h = 170, 95
        info_rect = QRectF(graph_rect.right() - info_w, graph_rect.top(), info_w, info_h)
        painter.setPen(QPen(colors['grid'], 1))
        bg = QColor(colors['bg']);
        bg.setAlpha(220)
        painter.setBrush(bg)
        painter.drawRoundedRect(info_rect, 5, 5)

        painter.setPen(colors['text'])
        ix, iy = info_rect.left() + 10, info_rect.top() + 18
        lh = 17

        painter.drawText(QPointF(ix, iy), f"灵敏度: {self.sensitivity:.2f}")
        painter.drawText(QPointF(ix, iy + lh), f"阈值: {self.actual_threshold:.3f}")

        # 图例点
        def draw_leg(y, col, txt):
            painter.setBrush(col);
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(ix + 5, y - 4), 4, 4)
            painter.setPen(colors['text'])
            painter.drawText(QPointF(ix + 15, y), txt)

        draw_leg(iy + lh * 2 + 5, colors['peak_internal'], f"有效: {c_internal}")
        draw_leg(iy + lh * 3 + 5, colors['peak_complete'], f"补全: {c_complete}")
        draw_leg(iy + lh * 4 + 5, colors['peak_boundary'], f"排除: {len(self.boundary_peaks)}")

        # === 7. 坐标轴刻度 (基于动态范围) ===
        painter.setPen(colors['axis'])
        # Y轴 (Top, Bottom)
        painter.drawText(QRectF(0, graph_rect.top() - 5, 35, 20), Qt.AlignmentFlag.AlignRight, f"{self.y_max:.2f}")
        painter.drawText(QRectF(0, graph_rect.bottom() - 15, 35, 20), Qt.AlignmentFlag.AlignRight, f"{self.y_min:.2f}")
        # X轴
        painter.drawText(QRectF(graph_rect.left(), rect.height() - 25, 50, 20), Qt.AlignmentFlag.AlignLeft, "0")
        painter.drawText(QRectF(graph_rect.right() - 50, rect.height() - 25, 50, 20), Qt.AlignmentFlag.AlignRight,
                         str(data_len))


class GridOverviewGraph(GraphBase):
    """
    分割网格概览组件
    显示最终计算出的切割线位置 (模拟右下角的网格图)
    """

    def __init__(self, wave_data: Dict[str, Any], parent=None):
        # 预先计算行列数以设置标题
        h_lines = wave_data.get('h_split_lines', [])
        v_lines = wave_data.get('v_split_lines', [])
        self.rows = len(h_lines) + 1 if h_lines else 0
        self.cols = len(v_lines) + 1

        # 仅保留主标题，统计信息移至绘制阶段处理
        title = "修正后的分割网格"
        self.stats_text = f"{self.rows}行 × {self.cols}列 = {self.rows * self.cols}个区块"

        super().__init__(title, parent)

        self.wave_data = wave_data

    def paintEvent(self, event):
        """绘制分割网格概览"""
        super().paintEvent(event) # 绘制背景和左侧标题

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        colors = self._get_colors()
        rect = self.contentsRect()

        # --- 0. 绘制右对齐的统计信息 (与标题在同一行) ---
        # 字体稍微调小一点，颜色使用主题色或醒目颜色
        info_font = painter.font()
        info_font.setPointSize(9)
        # info_font.setBold(True)
        painter.setFont(info_font)
        painter.setPen(colors['text']) # 使用高亮文本色

        # 标题区域通常在 y+10 到 y+35 之间
        header_rect = QRectF(rect.x() + 15, rect.y() + 10, rect.width() - 30, 25)
        painter.drawText(header_rect, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.stats_text)

        # --- 1. 准备绘图区域 (关键修改) ---
        # 左侧留60px(给高度字)，上方留50px(给标题)
        # 右侧留30px，下方留60px (原为40，增加到60以容纳宽度标签)
        graph_rect = rect.adjusted(60, 50, -30, -60)

        # 获取原始图像尺寸
        img_shape = self.wave_data.get('corrected_shape', (1000, 1000)) # (h, w)
        img_h, img_w = img_shape[0], img_shape[1]

        if img_w == 0 or img_h == 0:
            return

        # 计算统一缩放比例以保持宽高比
        # 计算宽和高的缩放因子，取较小值以适应容器
        scale_x = graph_rect.width() / img_w
        scale_y = graph_rect.height() / img_h
        scale = min(scale_x, scale_y)

        # 计算实际绘制区域的宽高
        draw_w = img_w * scale
        draw_h = img_h * scale

        # 计算居中偏移量
        offset_x = graph_rect.left() + (graph_rect.width() - draw_w) / 2
        offset_y = graph_rect.top() + (graph_rect.height() - draw_h) / 2

        # 定义实际内容的显示区域 (用于裁剪或绘制边框)
        display_rect = QRectF(offset_x, offset_y, draw_w, draw_h)

        # --- 2. 绘制图像外框 (增强可见度) ---
        # 使用文本色作为边框色，比 axis 颜色更亮
        box_pen = QPen(colors['text'], 2)
        painter.setPen(box_pen)
        painter.setBrush(QColor(0, 0, 0, 0)) # 透明填充
        painter.drawRect(display_rect)

        # --- 3. 绘制分割线 ---
        # 水平分割线 (绿色)
        painter.setPen(QPen(QColor(0, 255, 0), 1)) # 亮绿色
        h_lines = self.wave_data.get('h_split_lines', [])
        for y in h_lines:
            py = offset_y + y * scale
            if display_rect.top() <= py <= display_rect.bottom():
                painter.drawLine(QPointF(display_rect.left(), py), QPointF(display_rect.right(), py))

        # 垂直分割线 (蓝色)
        painter.setPen(QPen(QColor(60, 100, 255), 1)) # 亮蓝色
        v_lines = self.wave_data.get('v_split_lines', [])
        for x in v_lines:
            px = offset_x + x * scale
            if display_rect.left() <= px <= display_rect.right():
                painter.drawLine(QPointF(px, display_rect.top()), QPointF(px, display_rect.bottom()))

        # --- 4. 绘制坐标文字 (增强可见度) ---
        # 使用文本色，并确保字体清晰
        painter.setPen(colors['text'])
        font = painter.font()
        font.setPointSize(8)
        painter.setFont(font)

        # 0点 (左上角)
        painter.drawText(QRectF(display_rect.left()-45, display_rect.top()-10, 40, 20),
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "0")

        # 宽度 (右下角X轴)
        painter.drawText(QRectF(display_rect.right()-50, display_rect.bottom()+5, 50, 20),
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, f"{img_w}")

        # 高度 (左下角Y轴)
        painter.drawText(QRectF(display_rect.left()-65, display_rect.bottom()-10, 60, 20),
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{img_h}")

        # --- 5. 绘制轴标签 (防止越界) ---
        # 宽度标签 (底部居中)
        width_label_pos = QRectF(display_rect.left(), display_rect.bottom() + 25, display_rect.width(), 20)
        painter.drawText(width_label_pos, Qt.AlignmentFlag.AlignCenter, "宽度 (Width)")

        # 高度标签 (左侧旋转)
        painter.save()
        # 移动坐标系到左侧中心附近
        # 修正位置：更靠左，避免重叠
        trans_x = display_rect.left() - 45
        trans_y = display_rect.center().y()
        painter.translate(trans_x, trans_y)
        painter.rotate(-90)
        # 此时 (0,0) 是中心点，绘制文字居中
        painter.drawText(QRectF(-100, -10, 200, 20), Qt.AlignmentFlag.AlignCenter, "高度 (Height)")
        painter.restore()


class DebugPanel(CardWidget):
    """
    PyQt6 + Fluent Widgets 版本的调试面板
    完全重构，移除 Matplotlib，使用自定义绘图组件
    """

    # 信号：用户点击图表设置阈值 (转发给主控制器)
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
            "优化对比": "optimization"
        }

        self._setup_ui()

    def _setup_ui(self):
        """构建 UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)

        # === 顶部控制栏 ===
        control_bar = self._create_control_bar()
        layout.addWidget(control_bar)

        # === 内容区域 (ScrollArea) ===
        self.scroll_area = ScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("background-color: transparent; border: none;")

        # 容器 Widget 用于存放网格布局
        self.content_widget = QWidget()
        self.grid_layout = QGridLayout(self.content_widget)
        self.grid_layout.setSpacing(20)
        self.grid_layout.setContentsMargins(10, 10, 10, 10)

        self.scroll_area.setWidget(self.content_widget)
        layout.addWidget(self.scroll_area, stretch=1)

        # === 底部提示栏 ===
        hint_label = QLabel("💡 提示: 点击投影图直接调整灵敏度阈值 | 使用下拉菜单切换视图")
        hint_label.setObjectName("hintLabel")
        # 适配深色/浅色模式的颜色通过 qss 或 逻辑处理，这里简单给个通用色
        hint_label.setStyleSheet("color: #0078D4; font-size: 12px; padding: 5px;")
        layout.addWidget(hint_label)

    def _create_control_bar(self) -> QWidget:
        """创建顶部控制栏"""
        bar = QWidget()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(0, 0, 0, 10)

        layout.addWidget(QLabel("显示模式:"))

        self.mode_combo = ComboBox()
        self.mode_combo.addItems(list(self.display_modes.keys()))
        self.mode_combo.setCurrentText("完整分析")
        self.mode_combo.currentTextChanged.connect(self._on_mode_changed)
        layout.addWidget(self.mode_combo)

        layout.addStretch()

        # 导出按钮 (简单截图)
        export_btn = PushButton("导出视图")
        export_btn.clicked.connect(self._export_view)
        layout.addWidget(export_btn)

        # 清除按钮
        clear_btn = PushButton("清除显示")
        clear_btn.clicked.connect(self._clear_display)
        layout.addWidget(clear_btn)

        return bar

    def update_display(self, debug_data: Dict[str, Any]):
        """更新显示"""
        self.current_data = debug_data
        self._refresh_display()

    def _refresh_display(self):
        """刷新布局内容"""
        # 清空当前布局
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        if not self.current_data:
            return

        mode = self.display_modes[self.mode_combo.currentText()]
        data = self.current_data

        # 辅助函数：连接信号 (避免重复代码)
        def connect_graph(graph):
            graph.threshold_clicked.connect(self._handle_graph_feedback)
            return graph

        # 根据模式添加组件
        if mode == "enhanced":
            # === 第一行：图像 (3列) ===
            self.grid_layout.addWidget(ImageGraph("透视矫正图像", data.get('corrected_img')), 0, 0)
            self.grid_layout.addWidget(ImageGraph("水平增强信号", data.get('h_enhanced')), 0, 1)
            self.grid_layout.addWidget(ImageGraph("垂直增强信号", data.get('v_enhanced')), 0, 2)

            # === 第二行：分析图表 (3列) ===
            # 1. 水平波形
            h_graph = connect_graph(WaveformGraph("水平投影分析", data.get('h_proj'), data, 'horizontal'))
            self.grid_layout.addWidget(h_graph, 1, 0)

            # 2. 垂直波形
            v_graph = connect_graph(WaveformGraph("垂直投影分析", data.get('v_proj'), data, 'vertical'))
            self.grid_layout.addWidget(v_graph, 1, 1)

            # 3. 分割网格概览 (新增补回)
            # 注意：分割线数据通常在 wave_data 字典中
            wave_data = data.get('wave_data', {})
            grid_graph = GridOverviewGraph(wave_data)
            self.grid_layout.addWidget(grid_graph, 1, 2)

        elif mode == "simple":
            h_graph = connect_graph(WaveformGraph("水平投影分析", data.get('h_proj'), data, 'horizontal'))
            v_graph = connect_graph(WaveformGraph("垂直投影分析", data.get('v_proj'), data, 'vertical'))
            self.grid_layout.addWidget(h_graph, 0, 0)
            self.grid_layout.addWidget(v_graph, 0, 1)

        elif mode == "optimization":
            h_graph = connect_graph(WaveformGraph("水平优化视图", data.get('h_proj'), data, 'horizontal'))
            v_graph = connect_graph(WaveformGraph("垂直优化视图", data.get('v_proj'), data, 'vertical'))
            self.grid_layout.addWidget(h_graph, 0, 0)
            self.grid_layout.addWidget(v_graph, 1, 0)

    def _on_mode_changed(self, text: str):
        """模式切换"""
        self._refresh_display()

    def _handle_graph_feedback(self, direction: str, sensitivity: float):
        """
        处理来自图表的反馈
        Args:
            direction: 方向
            sensitivity: 已经是计算好的灵敏度值 (由 WaveformGraph 计算)
        """
        # 直接转发信号，不再进行 1.0 - value 的反转
        self.threshold_clicked.emit(direction, sensitivity)

        # 显示反馈 UI
        InfoBar.success(
            title="灵敏度已更新",
            content=f"{'水平' if direction == 'horizontal' else '垂直'}方向灵敏度设为 {sensitivity:.3f}",
            position=InfoBarPosition.TOP_RIGHT,
            parent=self,
            duration=2000
        )

    def _export_view(self):
        """导出当前界面截图"""
        from PyQt6.QtWidgets import QFileDialog

        filename, _ = QFileDialog.getSaveFileName(
            self, "导出图像", "debug_view.png", "Images (*.png)"
        )
        if filename:
            # 抓取 content_widget 的内容
            pixmap = self.content_widget.grab()
            pixmap.save(filename)
            InfoBar.success("导出成功", f"已保存到 {filename}", parent=self)

    def _clear_display(self):
        """清除当前显示内容"""
        self.current_data = None
        # 清空布局
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()