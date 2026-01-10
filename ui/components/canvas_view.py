# ui/components/canvas_view.py
from PyQt6.QtWidgets import (QGraphicsView, QGraphicsScene, QGraphicsPixmapItem,
                             QGraphicsPolygonItem)
from PyQt6.QtCore import Qt, pyqtSignal, QPointF, QRectF
from PyQt6.QtGui import QPixmap, QImage, QPen, QColor, QPolygonF, QBrush, QPainter
import numpy as np
import cv2
from typing import List, Dict, Optional


class CanvasView(QGraphicsView):
    """画布视图 - 使用 QGraphicsView 实现高性能绘制"""

    polygon_clicked = pyqtSignal(int)
    batch_selection_changed = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)

        # 场景
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)

        # 配置
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)

        # 数据
        self.image_item: Optional[QGraphicsPixmapItem] = None
        self.labels: Optional[Dict] = None
        self.selected_polygon_idx: int = -1
        self.selected_polygon_indices: List[int] = []
        self.preview_polygons: List[Dict] = []
        self.batch_preview_results: List[List[Dict]] = []
        self.batch_preview_indices: List[int] = []

        # 绘制项缓存
        self.polygon_items: List[QGraphicsPolygonItem] = []
        self.preview_items: List[QGraphicsPolygonItem] = []

        # 交互状态
        self.is_shift_pressed = False
        self.selection_rect_item: Optional[QGraphicsPolygonItem] = None
        self.selection_start: Optional[QPointF] = None

    def set_image(self, image: np.ndarray):
        """设置图像"""
        # 转换为 QPixmap
        height, width, channel = image.shape
        bytes_per_line = 3 * width

        # BGR -> RGB
        rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        q_image = QImage(rgb_image.data, width, height, bytes_per_line, QImage.Format.Format_RGB888)
        pixmap = QPixmap.fromImage(q_image)

        # 添加到场景
        if self.image_item:
            self.scene.removeItem(self.image_item)

        self.image_item = QGraphicsPixmapItem(pixmap)
        self.scene.addItem(self.image_item)

        # 适应视图
        self.fitInView(self.image_item, Qt.AspectRatioMode.KeepAspectRatio)

    def set_labels(self, labels: Dict):
        """设置标注数据"""
        self.labels = labels
        self._redraw_polygons()

    def set_selected_polygon(self, idx: int):
        """设置选中的多边形"""
        self.selected_polygon_idx = idx
        self.selected_polygon_indices.clear()
        self._redraw_polygons()

    def set_batch_selection(self, indices: List[int]):
        """设置批量选择"""
        self.selected_polygon_indices = indices
        self.selected_polygon_idx = -1
        self._redraw_polygons()

    def set_preview_polygons(self, polygons: List[Dict]):
        """设置预览多边形（单选模式）"""
        self.preview_polygons = polygons
        self._redraw_previews()

    def set_batch_preview(self, results: List[List[Dict]], indices: List[int]):
        """设置批量预览"""
        self.batch_preview_results = results
        self.batch_preview_indices = indices
        self._redraw_previews()

    def _redraw_polygons(self):
        """重绘所有多边形"""
        # 清除旧的
        for item in self.polygon_items:
            self.scene.removeItem(item)
        self.polygon_items.clear()

        if not self.labels:
            return

        # 绘制每个多边形
        for i, shape in enumerate(self.labels.get("shapes", [])):
            if shape["shape_type"] != "polygon":
                continue

            points = shape["points"]
            polygon = QPolygonF([QPointF(p[0], p[1]) for p in points])

            # 确定颜色
            if i == self.selected_polygon_idx:
                color = QColor(0, 255, 0)  # 绿色：单选
            elif i in self.selected_polygon_indices:
                color = QColor(0, 255, 0)  # 绿色：批量选中
            else:
                color = QColor(0, 0, 255)  # 蓝色：未选中

            pen = QPen(color, 2)
            item = self.scene.addPolygon(polygon, pen)
            item.setData(0, i)  # 存储索引
            self.polygon_items.append(item)

    def _redraw_previews(self):
        """重绘预览"""
        # 清除旧的
        for item in self.preview_items:
            self.scene.removeItem(item)
        self.preview_items.clear()

        # 单选预览（橙色）
        if self.preview_polygons:
            for poly in self.preview_polygons:
                points = poly["points"]
                polygon = QPolygonF([QPointF(p[0], p[1]) for p in points])

                pen = QPen(QColor(255, 165, 0), 2)  # 橙色
                item = self.scene.addPolygon(polygon, pen)
                self.preview_items.append(item)

        # 批量预览（紫色）
        if self.batch_preview_results:
            for result in self.batch_preview_results:
                for poly in result:
                    points = poly["points"]
                    polygon = QPolygonF([QPointF(p[0], p[1]) for p in points])

                    pen = QPen(QColor(156, 39, 176), 2)  # 紫色
                    item = self.scene.addPolygon(polygon, pen)
                    self.preview_items.append(item)

    def wheelEvent(self, event):
        """鼠标滚轮缩放"""
        factor = 1.15
        if event.angleDelta().y() > 0:
            self.scale(factor, factor)
        else:
            self.scale(1 / factor, 1 / factor)

    def mousePressEvent(self, event):
        """鼠标按下"""
        if event.button() == Qt.MouseButton.LeftButton:
            # 转换到场景坐标
            scene_pos = self.mapToScene(event.pos())

            # 检查点击的项
            item = self.scene.itemAt(scene_pos, self.transform())

            if item and item in self.polygon_items:
                idx = item.data(0)

                if self.is_shift_pressed:
                    # 批量选择模式
                    if idx in self.selected_polygon_indices:
                        self.selected_polygon_indices.remove(idx)
                    else:
                        self.selected_polygon_indices.append(idx)

                    self.batch_selection_changed.emit(self.selected_polygon_indices)
                else:
                    # 单选模式
                    self.polygon_clicked.emit(idx)
            else:
                # 点击空白处
                if self.is_shift_pressed:
                    # 开始框选
                    self.selection_start = scene_pos
                else:
                    # 清除选择
                    self.selected_polygon_idx = -1
                    self.selected_polygon_indices.clear()
                    self.polygon_clicked.emit(-1)

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        """鼠标移动（框选）"""
        if self.selection_start:
            scene_pos = self.mapToScene(event.pos())

            # 绘制选择框
            if self.selection_rect_item:
                self.scene.removeItem(self.selection_rect_item)

            rect = QRectF(self.selection_start, scene_pos).normalized()
            pen = QPen(QColor(255, 255, 0), 2, Qt.PenStyle.DashLine)
            self.selection_rect_item = self.scene.addRect(rect, pen)

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        """鼠标释放（完成框选）"""
        if self.selection_start:
            scene_pos = self.mapToScene(event.pos())
            rect = QRectF(self.selection_start, scene_pos).normalized()

            # 检查框内的多边形
            for item in self.polygon_items:
                if rect.contains(item.boundingRect()):
                    idx = item.data(0)
                    if idx not in self.selected_polygon_indices:
                        self.selected_polygon_indices.append(idx)

            self.batch_selection_changed.emit(self.selected_polygon_indices)

            # 清除选择框
            if self.selection_rect_item:
                self.scene.removeItem(self.selection_rect_item)
                self.selection_rect_item = None

            self.selection_start = None

        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        """按键按下"""
        if event.key() == Qt.Key.Key_Shift:
            self.is_shift_pressed = True

        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        """按键释放"""
        if event.key() == Qt.Key.Key_Shift:
            self.is_shift_pressed = False

        super().keyReleaseEvent(event)
