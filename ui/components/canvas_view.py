# ui/components/canvas_view.py
from PyQt6.QtWidgets import (QGraphicsView, QGraphicsScene, QGraphicsPixmapItem,
                             QGraphicsPolygonItem)
from PyQt6.QtCore import Qt, pyqtSignal, QPointF, QRectF
from PyQt6.QtGui import QPixmap, QImage, QPen, QColor, QPolygonF, QBrush, QPainter
import numpy as np
import cv2
from typing import List, Dict, Optional


class CanvasView(QGraphicsView):
    """画布视图 - 支持高级框选交互 (反转/剔除/强制添加)"""

    polygon_clicked = pyqtSignal(int)
    batch_selection_changed = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)

        # 场景
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)

        # 配置
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        # 默认设置为拖拽模式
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
        self.selection_rect_item: Optional[QGraphicsPolygonItem] = None
        self.selection_start: Optional[QPointF] = None
        self.selection_mode: str = 'none'  # 'invert', 'subtract', 'add'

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

            # 颜色逻辑
            if i == self.selected_polygon_idx:
                color = QColor(0, 255, 0)  # 绿色：单选
            elif i in self.selected_polygon_indices:
                color = QColor(0, 255, 0)  # 绿色：批量选中
            else:
                color = QColor(0, 0, 255)  # 蓝色：未选中

            pen = QPen(color, 2)
            item = self.scene.addPolygon(polygon, pen)
            item.setData(0, i)  # 存储索引

            # 增加一点透明填充，方便看清选中状态
            if color == QColor(0, 255, 0):
                brush_color = QColor(0, 255, 0, 50)
                item.setBrush(QBrush(brush_color))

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
                pen = QPen(QColor(255, 165, 0), 2)
                self.preview_items.append(self.scene.addPolygon(polygon, pen))

        if self.batch_preview_results:
            for result in self.batch_preview_results:
                for poly in result:
                    points = poly["points"]
                    polygon = QPolygonF([QPointF(p[0], p[1]) for p in points])
                    pen = QPen(QColor(156, 39, 176), 2)
                    self.preview_items.append(self.scene.addPolygon(polygon, pen))

    def wheelEvent(self, event):
        """鼠标滚轮缩放"""
        factor = 1.15
        if event.angleDelta().y() > 0:
            self.scale(factor, factor)
        else:
            self.scale(1 / factor, 1 / factor)

    # ==================== 核心交互修改 ====================

    def _update_drag_mode_state(self, modifiers):
        """根据按键状态决定是否允许画布拖拽"""
        is_ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
        is_shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)

        # 如果按下了 Shift 或 Ctrl，进入操作模式，禁用画布拖拽
        if is_ctrl or is_shift:
            if self.dragMode() != QGraphicsView.DragMode.NoDrag:
                self.setDragMode(QGraphicsView.DragMode.NoDrag)
        else:
            # 没有任何修饰键，恢复画布拖拽
            if self.dragMode() != QGraphicsView.DragMode.ScrollHandDrag:
                self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)

    def keyPressEvent(self, event):
        """按键按下：临时禁用画布拖拽"""
        if event.key() in (Qt.Key.Key_Shift, Qt.Key.Key_Control):
            self._update_drag_mode_state(event.modifiers() | {
                Qt.Key.Key_Shift: Qt.KeyboardModifier.ShiftModifier,
                Qt.Key.Key_Control: Qt.KeyboardModifier.ControlModifier
            }.get(event.key(), Qt.KeyboardModifier.NoModifier))
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        """按键松开：恢复画布拖拽"""
        if event.key() in (Qt.Key.Key_Shift, Qt.Key.Key_Control):
            # 获取实时修饰键状态（去掉刚刚释放的键）
            self._update_drag_mode_state(event.modifiers())

            # 异常处理：如果在框选过程中松开按键，强制结束框选并清理
            if self.selection_start:
                self._finish_selection(event.pos())

        super().keyReleaseEvent(event)

    def mousePressEvent(self, event):
        """鼠标按下（开始框选或单击选择）"""
        modifiers = event.modifiers()
        is_ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
        is_shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        is_left_btn = event.button() == Qt.MouseButton.LeftButton
        is_right_btn = event.button() == Qt.MouseButton.RightButton

        # 获取点击位置的项
        scene_pos = self.mapToScene(event.pos())
        item = self.scene.itemAt(scene_pos, self.transform())

        # =========================================================
        # 优先级 1: 如果点击的是多边形，优先处理点击交互 (点选/反选)
        # =========================================================
        if is_left_btn and item and item in self.polygon_items:
            idx = item.data(0)

            # 1. Ctrl + Shift + Click = 强制添加
            if is_ctrl and is_shift:
                if idx not in self.selected_polygon_indices:
                    self.selected_polygon_indices.append(idx)
                    self.batch_selection_changed.emit(self.selected_polygon_indices)
                    self._redraw_polygons()

            # 2. Shift + Click = 反转 (Toggle) - 最常用的批量操作
            elif is_shift:
                if idx in self.selected_polygon_indices:
                    self.selected_polygon_indices.remove(idx)
                else:
                    self.selected_polygon_indices.append(idx)
                self.batch_selection_changed.emit(self.selected_polygon_indices)
                self._redraw_polygons()

            # 3. Ctrl + Click = 剔除 (Subtract)
            elif is_ctrl:
                if idx in self.selected_polygon_indices:
                    self.selected_polygon_indices.remove(idx)
                    self.batch_selection_changed.emit(self.selected_polygon_indices)
                    self._redraw_polygons()

            # 4. 普通点击 = 单选
            else:
                self.polygon_clicked.emit(idx)

            # 既然处理了点击对象，就不要继续处理框选了
            return

        # =========================================================
        # 优先级 2: 点击了空白处，判定是否开始框选
        # =========================================================
        start_selection = False

        # 1. Ctrl + Shift + 左键 = 强制添加 (Add)
        if is_ctrl and is_shift and is_left_btn:
            self.selection_mode = 'add'
            start_selection = True

        # 2. Ctrl + 左键 = 剔除 (Subtract)
        elif is_ctrl and not is_shift and is_left_btn:
            self.selection_mode = 'subtract'
            start_selection = True

        # 3. Shift + 右键 = 剔除 (Subtract) - 辅助操作
        elif is_shift and is_right_btn:
            self.selection_mode = 'subtract'
            start_selection = True

        # 4. Shift + 左键 = 反转 (Invert/Toggle)
        elif is_shift and not is_ctrl and is_left_btn:
            self.selection_mode = 'invert'
            start_selection = True

        if start_selection:
            self.selection_start = self.mapToScene(event.pos())
            # 阻止事件冒泡，避免触发右键菜单或底层拖拽
            event.accept()
            return

        # =========================================================
        # 优先级 3: 普通点击空白处 -> 清除选择
        # =========================================================
        if is_left_btn and not self.selection_start:
            # 点击空白处清除选择
            if self.selected_polygon_idx != -1 or self.selected_polygon_indices:
                self.selected_polygon_idx = -1
                self.selected_polygon_indices.clear()
                self.polygon_clicked.emit(-1)
                self._redraw_polygons()

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        """鼠标移动（框选）"""
        if self.selection_start:
            scene_pos = self.mapToScene(event.pos())

            # 清除旧框
            if self.selection_rect_item:
                self.scene.removeItem(self.selection_rect_item)

            rect = QRectF(self.selection_start, scene_pos).normalized()

            # 根据模式设置选框样式
            # 剔除模式使用红色虚线，其他使用黄色虚线
            if self.selection_mode == 'subtract':
                pen = QPen(QColor(255, 50, 50), 2, Qt.PenStyle.DashLine) # 红
            else:
                pen = QPen(QColor(255, 255, 0), 2, Qt.PenStyle.DashLine) # 黄

            self.selection_rect_item = self.scene.addRect(rect, pen)

            # 框选时不调用 super，避免触发场景移动
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        """鼠标释放（完成框选）"""
        if self.selection_start:
            self._finish_selection(event.pos())
        else:
            super().mouseReleaseEvent(event)

    def _finish_selection(self, pos):
        """完成框选并计算逻辑"""
        if not self.selection_start:
            return

        scene_pos = self.mapToScene(pos)
        rect = QRectF(self.selection_start, scene_pos).normalized()

        # 找出框内的所有多边形索引
        boxed_indices = set()
        for item in self.polygon_items:
            if rect.intersects(item.boundingRect()):
                # 更精确的碰撞检测
                poly_path = item.mapToScene(item.shape())
                if poly_path.intersects(rect):
                    boxed_indices.add(item.data(0))

        current_set = set(self.selected_polygon_indices)

        # 根据模式应用集合运算
        if self.selection_mode == 'invert':
            # 反转：异或运算 (A ^ B) - 相同为假(剔除)，不同为真(保留/添加)
            # 这实现了：选中的变未选，未选的变选中
            new_selection = current_set ^ boxed_indices

        elif self.selection_mode == 'subtract':
            # 剔除：差集运算 (A - B)
            new_selection = current_set - boxed_indices

        elif self.selection_mode == 'add':
            # 强制添加：并集运算 (A | B)
            new_selection = current_set | boxed_indices

        else:
            new_selection = current_set

        # 更新状态
        self.selected_polygon_indices = list(new_selection)
        self.batch_selection_changed.emit(self.selected_polygon_indices)
        self._redraw_polygons()

        # 清理
        if self.selection_rect_item:
            self.scene.removeItem(self.selection_rect_item)
            self.selection_rect_item = None
        self.selection_start = None
        self.selection_mode = 'none'