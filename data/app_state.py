# data/app_state.py
import numpy as np
from typing import Optional, Dict, Any, List
from PyQt6.QtCore import QObject, pyqtSignal

from data.parameters import SplitParameters
from data.history_manager import HistoryManager


class AppState(QObject):
    """应用状态管理器（框架无关的数据模型）"""

    # 信号定义
    image_changed = pyqtSignal(object)  # numpy.ndarray
    labels_changed = pyqtSignal(dict)  # 标注数据
    parameters_changed = pyqtSignal(object)  # SplitParameters
    selection_changed = pyqtSignal(int)  # 选中的多边形索引
    batch_selection_changed = pyqtSignal(list)  # 批量选择的索引列表

    def __init__(self):
        super().__init__()

        # 核心数据
        self._current_image: Optional[np.ndarray] = None
        self._current_labels: Optional[Dict[str, Any]] = None
        self._original_labels: Optional[Dict[str, Any]] = None  # 初始备份

        # 参数
        self._params = SplitParameters()

        # 选择状态
        self._selected_polygon_idx: int = -1
        self._selected_polygon_indices: List[int] = []

        # 预览数据
        self._preview_polygons: List[Dict[str, Any]] = []
        self._batch_preview_results: List[List[Dict[str, Any]]] = []
        self._excluded_indices: set = set()

        # 波形数据缓存
        self._current_wave_data: Optional[Dict[str, Any]] = None

        # 历史管理器
        self.history = HistoryManager()

    # ==================== 图像管理 ====================

    @property
    def current_image(self) -> Optional[np.ndarray]:
        return self._current_image

    def set_image(self, image: np.ndarray) -> None:
        """设置当前图像"""
        self._current_image = image
        self.image_changed.emit(image)

        # 切换图像时清空历史
        self.history.clear()

    # ==================== 标注管理 ====================

    @property
    def current_labels(self) -> Optional[Dict[str, Any]]:
        return self._current_labels

    def set_labels(self, labels: Dict[str, Any],
                   save_original: bool = True) -> None:
        """设置当前标注"""
        self._current_labels = labels

        if save_original:
            import copy
            self._original_labels = copy.deepcopy(labels)

        self.labels_changed.emit(labels)

    def restore_original_labels(self) -> bool:
        """还原到初始标注"""
        if self._original_labels is None:
            return False

        import copy
        self._current_labels = copy.deepcopy(self._original_labels)
        self.labels_changed.emit(self._current_labels)
        return True

    # ==================== 参数管理 ====================

    @property
    def parameters(self) -> SplitParameters:
        return self._params

    def update_parameters(self, **kwargs) -> None:
        """更新参数（支持部分更新）"""
        for key, value in kwargs.items():
            if hasattr(self._params, key):
                setattr(self._params, key, value)

        self.parameters_changed.emit(self._params)

    def set_parameters(self, params: SplitParameters) -> None:
        """设置完整参数"""
        self._params = params
        self.parameters_changed.emit(params)

    # ==================== 选择管理 ====================

    @property
    def selected_polygon_idx(self) -> int:
        return self._selected_polygon_idx

    def set_selected_polygon(self, idx: int) -> None:
        """设置选中的多边形（单选模式）"""
        self._selected_polygon_idx = idx
        # 清空批量选择
        self._selected_polygon_indices.clear()
        self.selection_changed.emit(idx)

    @property
    def selected_polygon_indices(self) -> List[int]:
        return self._selected_polygon_indices

    def set_batch_selection(self, indices: List[int]) -> None:
        """设置批量选择"""
        self._selected_polygon_indices = indices
        # 清空单选
        self._selected_polygon_idx = -1
        self.batch_selection_changed.emit(indices)

    def toggle_selection(self, idx: int) -> None:
        """切换选择状态（用于 Shift+点击）"""
        if idx in self._selected_polygon_indices:
            self._selected_polygon_indices.remove(idx)
        else:
            self._selected_polygon_indices.append(idx)

        self.batch_selection_changed.emit(self._selected_polygon_indices)

    def clear_selection(self) -> None:
        """清空所有选择"""
        self._selected_polygon_idx = -1
        self._selected_polygon_indices.clear()
        self._preview_polygons.clear()
        self._batch_preview_results.clear()
        self._excluded_indices.clear()

        self.selection_changed.emit(-1)
        self.batch_selection_changed.emit([])

    # ==================== 预览数据 ====================

    @property
    def preview_polygons(self) -> List[Dict[str, Any]]:
        return self._preview_polygons

    def set_preview_polygons(self, polygons: List[Dict[str, Any]]) -> None:
        """设置预览多边形（单选模式）"""
        self._preview_polygons = polygons

    @property
    def batch_preview_results(self) -> List[List[Dict[str, Any]]]:
        return self._batch_preview_results

    def set_batch_preview(self, results: List[List[Dict[str, Any]]]) -> None:
        """设置批量预览结果"""
        self._batch_preview_results = results

    @property
    def excluded_indices(self) -> set:
        return self._excluded_indices

    def toggle_exclude(self, idx: int) -> None:
        """切换排除状态"""
        if idx in self._excluded_indices:
            self._excluded_indices.remove(idx)
        else:
            self._excluded_indices.add(idx)

    # ==================== 波形数据缓存 ====================

    @property
    def current_wave_data(self) -> Optional[Dict[str, Any]]:
        return self._current_wave_data

    def set_wave_data(self, wave_data: Optional[Dict[str, Any]]) -> None:
        """缓存波形分析数据"""
        self._current_wave_data = wave_data

    # ==================== 历史操作 ====================

    def push_history(self) -> None:
        """保存当前状态到历史栈"""
        if self._current_labels is None:
            return

        state = {
            'labels': self._current_labels,
            'selected_idx': self._selected_polygon_idx
        }
        self.history.push(state)

    def undo(self) -> bool:
        """撤销操作"""
        if not self.history.can_undo():
            return False

        # 保存当前状态到重做栈
        current_state = {
            'labels': self._current_labels,
            'selected_idx': self._selected_polygon_idx
        }
        self.history.save_for_redo(current_state)

        # 恢复上一状态
        prev_state = self.history.undo()
        if prev_state:
            self._current_labels = prev_state['labels']
            self._selected_polygon_idx = prev_state['selected_idx']

            self.labels_changed.emit(self._current_labels)
            self.selection_changed.emit(self._selected_polygon_idx)
            return True

        return False

    def redo(self) -> bool:
        """重做操作"""
        if not self.history.can_redo():
            return False

        # 保存当前状态到撤销栈
        current_state = {
            'labels': self._current_labels,
            'selected_idx': self._selected_polygon_idx
        }

        # 这里不能使用 push()，因为 push() 会清空 redo_stack
        # 使用新增的 save_current_to_undo 方法
        self.history.save_current_to_undo(current_state)

        # 恢复下一状态
        next_state = self.history.redo()
        if next_state:
            self._current_labels = next_state['labels']
            self._selected_polygon_idx = next_state['selected_idx']

            self.labels_changed.emit(self._current_labels)
            self.selection_changed.emit(self._selected_polygon_idx)
            return True

        return False
