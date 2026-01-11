# ui/components/canvas_view.py
from PyQt6.QtWidgets import (QGraphicsView, QGraphicsScene, QGraphicsPixmapItem,
                             QGraphicsPolygonItem, QWidget, QGraphicsOpacityEffect)
from PyQt6.QtCore import (Qt, pyqtSignal, QPointF, QRectF, QSize, QPropertyAnimation,
                          QEasingCurve, QTimer, QPoint)
from PyQt6.QtGui import (QPixmap, QImage, QPen, QColor, QPolygonF, QBrush,
                         QPainter, QPaintEvent, QMouseEvent)
import numpy as np
import cv2
from typing import List, Dict, Optional

class MinimapWidget(QWidget):
    """
    悬浮总览图
    1. 动态透明度：操作时清晰，闲置时半透明
    2. 交互导航：点击或拖动直接定位视图
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(260, 180)  # 稍微加大一点尺寸

        # 样式：深色背景，圆角，白色边框
        self.setStyleSheet("""
            background-color: rgb(20, 20, 20); 
            border: 1px solid #666; 
            border-radius: 6px;
        """)

        # 数据
        self.pixmap: Optional[QPixmap] = None
        self.viewport_rect: QRectF = QRectF()
        self.scene_rect: QRectF = QRectF()

        # 绘图偏移量 (用于居中图片)
        self.draw_offset_x = 0
        self.draw_offset_y = 0
        self.draw_scale = 1.0

        # ===== 动画与透明度效果 =====
        self.opacity_effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity_effect)

        # 动画对象
        self.anim = QPropertyAnimation(self.opacity_effect, b"opacity")
        self.anim.setDuration(400) # 渐变时长 400ms
        self.anim.setEasingCurve(QEasingCurve.Type.OutQuad)

        # 闲置计时器
        self.idle_timer = QTimer(self)
        self.idle_timer.setInterval(2000) # 2000ms 无操作后变淡
        self.idle_timer.setSingleShot(True)
        self.idle_timer.timeout.connect(self.fade_out)

        # 初始状态：隐藏且透明
        self.opacity_effect.setOpacity(0.0)
        self.hide()

        # 交互状态
        self.is_dragging = False

    def set_image(self, image: np.ndarray):
        """设置缩略图"""
        if image is None:
            self.pixmap = None
            self.hide()
            return

        # 生成缩略图 (保持比例，填满宽度或高度)
        h, w = image.shape[:2]
        # BGR -> RGB
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        qimg = QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888)
        full_pixmap = QPixmap.fromImage(qimg)

        # 缩放图片以适应控件 (保持比例)
        self.pixmap = full_pixmap.scaled(
            self.size() - QSize(10, 10), # 留出内边距
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )

        # 计算居中偏移
        self.draw_offset_x = (self.width() - self.pixmap.width()) / 2
        self.draw_offset_y = (self.height() - self.pixmap.height()) / 2

        self.show()
        self.activate() # 设置图片后立即显示一下
        self.update()

    def update_view(self, visible_rect: QRectF, scene_rect: QRectF):
        """更新可视区域框"""
        self.viewport_rect = visible_rect
        self.scene_rect = scene_rect
        self.update()

    # ===== 动画逻辑 =====

    def activate(self):
        """激活状态：高不透明度"""
        # 如果正在进行淡入动画或已经是不透明状态，重置闲置计时器即可
        if self.opacity_effect.opacity() < 0.8:
            self.anim.stop()
            self.anim.setStartValue(self.opacity_effect.opacity())
            self.anim.setEndValue(0.9) # 激活时不完全不透明，保留一点质感
            self.anim.start()

        # 重置闲置倒计时
        self.idle_timer.start()

    def fade_out(self):
        """闲置状态：低不透明度"""
        # 鼠标悬停时不淡出
        if self.underMouse():
            self.idle_timer.start()
            return

        self.anim.stop()
        self.anim.setStartValue(self.opacity_effect.opacity())
        self.anim.setEndValue(0.5) # 闲置时很淡
        self.anim.start()

    # ===== 事件处理 =====

    def enterEvent(self, event):
        """鼠标进入：立即激活"""
        self.activate()
        super().enterEvent(event)

    def leaveEvent(self, event):
        """鼠标离开：启动倒计时"""
        self.idle_timer.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent):
        """鼠标按下：跳转视图"""
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_dragging = True
            self._move_canvas_to_pos(event.pos())
            self.activate()

    def mouseMoveEvent(self, event: QMouseEvent):
        """鼠标拖拽：连续移动视图"""
        if self.is_dragging:
            self._move_canvas_to_pos(event.pos())
            self.activate()

    def mouseReleaseEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_dragging = False

    def _move_canvas_to_pos(self, widget_pos: QPoint):
        """将控件坐标映射到场景坐标并移动画布中心"""
        if not self.scene_rect.isValid() or not self.pixmap:
            return

        # 1. 去除偏移量，获取在图片内的相对坐标
        rel_x = widget_pos.x() - self.draw_offset_x
        rel_y = widget_pos.y() - self.draw_offset_y

        # 2. 计算比例 (Scene / Pixmap)
        scale_x = self.scene_rect.width() / self.pixmap.width()
        scale_y = self.scene_rect.height() / self.pixmap.height()

        # 3. 映射到场景坐标
        scene_x = rel_x * scale_x
        scene_y = rel_y * scale_y

        # 4. 移动 CanvasView 中心
        # 注意：这里需要调用 parent (CanvasView) 的 centerOn 方法
        view: 'CanvasView' = self.parent()
        if view:
            view.centerOn(scene_x, scene_y)

    def paintEvent(self, event: QPaintEvent):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 1. 绘制背景图
        if self.pixmap:
            # 绘制图片
            painter.drawPixmap(int(self.draw_offset_x), int(self.draw_offset_y), self.pixmap)

            # 2. 计算视野框
            if self.scene_rect.isValid() and self.scene_rect.width() > 0:
                # 计算缩放比例 (Minimap / Scene)
                scale_x = self.pixmap.width() / self.scene_rect.width()
                scale_y = self.pixmap.height() / self.scene_rect.height()

                # 视口在 Minimap 中的位置
                rect_x = (self.viewport_rect.x() - self.scene_rect.x()) * scale_x + self.draw_offset_x
                rect_y = (self.viewport_rect.y() - self.scene_rect.y()) * scale_y + self.draw_offset_y
                rect_w = self.viewport_rect.width() * scale_x
                rect_h = self.viewport_rect.height() * scale_y

                # 绘制红框 (带填充，增强可视性)
                pen = QPen(QColor(255, 60, 60), 1.5)
                painter.setPen(pen)
                # 填充稍微明显一点，表示当前区域
                painter.setBrush(QColor(255, 255, 255, 40))
                painter.drawRect(QRectF(rect_x, rect_y, rect_w, rect_h))


class CanvasView(QGraphicsView):
    """画布视图 - 支持高级框选交互与总览图"""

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
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)

        # 隐藏滚动条 (可选，根据喜好，这里保留滚动条但用Minimap导航)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)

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
        self.selection_mode: str = 'none'

        # 非交互预览模式（用于批量调整）
        self.non_interactive_preview_mode = False

        # ===== 初始化总览图 (Minimap) =====
        self.minimap = MinimapWidget(self)
        self.minimap.move(20, 20) # 初始位置，会被 resizeEvent 覆盖

    def resizeEvent(self, event):
        """窗口大小改变时调整 Minimap 位置"""
        super().resizeEvent(event)
        # 将 Minimap 放置在右下角，留出滚动条的空间
        m_w = self.minimap.width()
        m_h = self.minimap.height()
        # 减去滚动条宽度大概 20px，再加点边距
        x = self.width() - m_w - 25
        y = self.height() - m_h - 25
        self.minimap.move(x, y)
        self._update_minimap()

    def scrollContentsBy(self, dx, dy):
        """滚动时更新 Minimap"""
        super().scrollContentsBy(dx, dy)
        self._update_minimap()
        # 滚动时激活总览图显示
        self.minimap.activate()

    def _update_minimap(self):
        """计算视野并更新 Minimap"""
        if not self.image_item:
            return

        # 获取视口在场景中的矩形
        viewport_rect = self.mapToScene(self.viewport().rect()).boundingRect()
        scene_rect = self.scene.sceneRect()

        self.minimap.update_view(viewport_rect, scene_rect)

    def fit_to_window(self):
        """适应窗口显示 (重置视图)"""
        if self.image_item:
            # 确保场景矩形正确
            self.scene.setSceneRect(self.image_item.boundingRect())
            # 适应视图
            self.fitInView(self.image_item, Qt.AspectRatioMode.KeepAspectRatio)
            # 刷新 Minimap
            self._update_minimap()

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

        # 关键：设置 Scene 的范围，这对滚动条和 fitInView 很重要
        self.scene.setSceneRect(0, 0, width, height)

        # 适应视图
        self.fit_to_window()

        # 更新 Minimap 图像
        self.minimap.set_image(image)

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
        self.non_interactive_preview_mode = False
        self._redraw_previews()

    def set_batch_preview(self, results: List[List[Dict]], indices: List[int]):
        """设置批量预览"""
        self.batch_preview_results = results
        self.batch_preview_indices = indices
        self.non_interactive_preview_mode = False
        self._redraw_previews()

    def set_batch_preview_non_interactive(self, preview_polygons: List[Dict], indices: List[int]):
        """设置批量预览（非交互模式 - 用于调整）"""
        self.batch_preview_results = [preview_polygons]
        self.batch_preview_indices = indices
        self.non_interactive_preview_mode = True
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

        # 批量预览
        if self.batch_preview_results:
            for result in self.batch_preview_results:
                for poly in result:
                    points = poly["points"]
                    polygon = QPolygonF([QPointF(p[0], p[1]) for p in points])
                    # 非交互模式使用半透明紫色，表示预览
                    if self.non_interactive_preview_mode:
                        pen = QPen(QColor(156, 39, 176, 150), 1, Qt.PenStyle.DashLine)
                    else:
                        pen = QPen(QColor(156, 39, 176), 2)
                    self.preview_items.append(self.scene.addPolygon(polygon, pen))

    def wheelEvent(self, event):
        """鼠标滚轮缩放"""
        factor = 1.15
        if event.angleDelta().y() > 0:
            self.scale(factor, factor)
        else:
            self.scale(1 / factor, 1 / factor)

        # 缩放后更新 Minimap
        self._update_minimap()
        # [新增] 缩放时激活总览图显示
        self.minimap.activate()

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

        # 点击检测逻辑：支持穿透预览层
        scene_pos = self.mapToScene(event.pos())

        # 获取点击位置的所有 item (按堆叠顺序从上到下)
        items_at_pos = self.scene.items(scene_pos, Qt.ItemSelectionMode.IntersectsItemShape, Qt.SortOrder.DescendingOrder, self.transform())

        target_polygon_item = None

        for item in items_at_pos:
            # 如果是预览层 (非交互模式下应忽略，交互模式下如果不需要特定操作也忽略以选中底层)
            # 这里简单处理：只要是 polygon_items 列表中的，就是我们要的目标
            if item in self.polygon_items:
                target_polygon_item = item
                break
            # 注意：这里我们跳过了 preview_items，实现了"点击穿透"

        # 使用找到的目标 item
        item = target_polygon_item

        # =========================================================
        # 优先级 1: 如果点击的是多边形，优先处理点击交互
        # =========================================================
        if is_left_btn and item:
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