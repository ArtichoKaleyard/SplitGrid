# data/history_manager.py
import copy
from typing import List, Optional, Dict, Any
from PyQt6.QtCore import QObject, pyqtSignal


class HistoryManager(QObject):
    """历史记录管理器（支持撤销/重做）"""

    # 信号：历史状态变化
    history_changed = pyqtSignal(bool, bool)  # (can_undo, can_redo)

    def __init__(self, max_history: int = 50):
        super().__init__()
        self.max_history = max_history
        self.undo_stack: List[Dict[str, Any]] = []
        self.redo_stack: List[Dict[str, Any]] = []

    def push(self, state: Dict[str, Any]) -> None:
        """
        保存当前状态到历史栈 (用户产生新操作时调用)
        注意：这会清空 Redo 栈

        Args:
            state: 包含 'labels' 和 'selected_idx' 的字典
        """
        # 深拷贝以防止引用被修改
        snapshot = copy.deepcopy(state)

        self.undo_stack.append(snapshot)

        # 限制历史记录长度
        if len(self.undo_stack) > self.max_history:
            self.undo_stack.pop(0)

        # 新操作会清空重做栈
        self.redo_stack.clear()
        self._emit_state()

    def save_current_to_undo(self, state: Dict[str, Any]) -> None:
        """
        将当前状态保存到撤销栈，但【不清空】重做栈。
        仅在执行 Redo 操作内部使用。
        """
        snapshot = copy.deepcopy(state)
        self.undo_stack.append(snapshot)

        if len(self.undo_stack) > self.max_history:
            self.undo_stack.pop(0)

        self._emit_state()

    def undo(self) -> Optional[Dict[str, Any]]:
        """
        撤销操作

        Returns:
            上一个状态的深拷贝，如果没有则返回 None
        """
        if not self.undo_stack:
            return None

        # 弹出上一个状态
        prev_state = self.undo_stack.pop()

        # 当前状态（即将被撤销的）需要保存到重做栈
        # 注意：这里需要外部传入当前状态，所以返回值让调用者处理

        self._emit_state()
        return copy.deepcopy(prev_state)

    def redo(self) -> Optional[Dict[str, Any]]:
        """
        重做操作

        Returns:
            下一个状态的深拷贝，如果没有则返回 None
        """
        if not self.redo_stack:
            return None

        next_state = self.redo_stack.pop()

        self._emit_state()
        return copy.deepcopy(next_state)

    def save_for_redo(self, state: Dict[str, Any]) -> None:
        """在执行 undo 前保存当前状态到 redo 栈"""
        snapshot = copy.deepcopy(state)
        self.redo_stack.append(snapshot)
        self._emit_state()

    def can_undo(self) -> bool:
        """是否可以撤销"""
        return len(self.undo_stack) > 0

    def can_redo(self) -> bool:
        """是否可以重做"""
        return len(self.redo_stack) > 0

    def clear(self) -> None:
        """清空所有历史记录"""
        self.undo_stack.clear()
        self.redo_stack.clear()
        self._emit_state()

    def _emit_state(self) -> None:
        """发射历史状态变化信号"""
        self.history_changed.emit(self.can_undo(), self.can_redo())
