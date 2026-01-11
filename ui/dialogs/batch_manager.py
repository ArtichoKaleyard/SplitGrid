# ui/dialogs/batch_manager.py
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QFrame, QSizePolicy, QApplication)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QObject, QSize
from PyQt6.QtGui import QColor

from qfluentwidgets import (MessageBoxBase, SubtitleLabel, BodyLabel, CaptionLabel,
                            PrimaryPushButton, PushButton, TransparentToolButton,
                            ProgressBar, CheckBox, InfoBadge, FluentIcon,
                            CardWidget, ScrollArea, IconWidget, MessageBox,
                            IndeterminateProgressBar, InfoBar, InfoBarPosition,
                            StrongBodyLabel, Theme, isDarkTheme, InfoLevel)
from typing import List, Dict, Any, Optional


class BatchWorker(QThread):
    """
    后台工作线程：执行批量分析
    """
    finished_signal = pyqtSignal(object, object)  # voted_params, analysis_results
    error_signal = pyqtSignal(str)

    def __init__(self, batch_splitter, image, polygons, params):
        super().__init__()
        self.batch_splitter = batch_splitter
        self.image = image
        self.polygons = polygons
        self.params = params
        self._is_cancelled = False

    def run(self):
        try:
            # 执行并行分析
            # 注意：这里假设 batch_splitter.parallel_analyze 是线程安全的
            voted_params, analysis_results = self.batch_splitter.parallel_analyze(
                self.image,
                self.polygons,
                contrast_factor=self.params['contrast_factor'],
                min_blocks=self.params['min_block_count'],
                max_blocks=self.params['max_block_count'],
                sensitivity_h=self.params['sensitivity_h'],
                sensitivity_v=self.params['sensitivity_v'],
                border_margin=self.params['border_margin'],
                split_mode=self.params['split_mode'],
                enable_directional_enhancement=self.params['enable_directional_enhancement'],
                use_equal_spacing_prior=self.params['use_equal_spacing_prior'],
                force_invert=self.params['force_invert'],
                max_workers=self.params.get('max_workers', 4)
            )

            if not self._is_cancelled:
                self.finished_signal.emit(voted_params, analysis_results)

        except Exception as e:
            self.error_signal.emit(str(e))

    def cancel(self):
        self._is_cancelled = True


class BatchItemCard(CardWidget):
    """
    单个区块的处理状态卡片
    """

    def __init__(self, index: int, label_name: str, parent=None):
        super().__init__(parent)
        self.index = index
        self.setFixedHeight(72)

        # 布局
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 16, 0)
        layout.setSpacing(12)

        # 1. 复选框
        self.checkbox = CheckBox(self)
        self.checkbox.setChecked(True)
        layout.addWidget(self.checkbox)

        # 2. 图标 (状态指示)
        self.icon_widget = IconWidget(FluentIcon.QUESTION, self)
        self.icon_widget.setFixedSize(24, 24)
        layout.addWidget(self.icon_widget)

        # 3. 信息文本
        text_layout = QVBoxLayout()
        text_layout.setSpacing(2)
        text_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.title_label = StrongBodyLabel(f"#{index + 1} {label_name}", self)
        self.desc_label = CaptionLabel("等待分析...", self)
        self.desc_label.setTextColor(QColor(120, 120, 120), QColor(160, 160, 160))  # 适配深浅色

        text_layout.addWidget(self.title_label)
        text_layout.addWidget(self.desc_label)
        layout.addLayout(text_layout, 1)

        # 4. 结果徽章 (初始隐藏)
        self.badge = InfoBadge.info("等待", self)
        self.badge.hide()
        layout.addWidget(self.badge)

    def set_loading(self):
        """设置加载状态"""
        self.icon_widget.setIcon(FluentIcon.SYNC)
        self.desc_label.setText("正在计算波形...")
        self.badge.hide()

    def set_result(self, success: bool, rows=0, cols=0, confidence=0.0, error=""):
        """设置分析结果"""
        if success:
            self.icon_widget.setIcon(FluentIcon.ACCEPT)
            # 使用样式表设置图标颜色
            self.icon_widget.setStyleSheet("IconWidget { color: #107C10; }")

            self.desc_label.setText(f"推荐: {rows}行 × {cols}列 | 置信度: {confidence:.0%}")

            # 根据置信度设置徽章
            if confidence > 0.8:
                self.badge = InfoBadge.success("高置信度", self)
            elif confidence > 0.5:
                self.badge = InfoBadge.warning("一般", self)
            else:
                self.badge = InfoBadge.error("低置信度", self)
            self.badge.show()
        else:
            self.icon_widget.setIcon(FluentIcon.CANCEL)
            # 使用样式表设置图标颜色
            self.icon_widget.setStyleSheet("IconWidget { color: #C42B1C; }")
            self.desc_label.setText(f"分析失败: {error}")
            self.badge = InfoBadge.error("失败", self)
            self.badge.show()


class BatchDialog(MessageBoxBase):
    """
    批量处理主对话框
    """
    apply_requested = pyqtSignal(object, object, list)  # voted_params, split_results, enabled_indices
    hide_and_adjust_requested = pyqtSignal(object, object, list)  # voted_params, split_results, enabled_indices

    def __init__(self, parent=None):
        super().__init__(parent)
        # self.titleLabel = SubtitleLabel("批量智能分析", self)
        self.widget.setMinimumWidth(680)
        self.widget.setMinimumHeight(600)

        # 数据缓存
        self.worker = None
        self.item_cards = []
        self.polygons = []
        self.indices = []
        self.voted_params = None
        self.split_results = []
        self.analysis_params = {} # 缓存参数

        self._init_ui()

    def _init_ui(self):
        # 隐藏默认按钮，使用自定义按钮栏
        self.yesButton.hide()
        self.cancelButton.hide()
        self.buttonGroup.hide()

        # 创建标题并加入布局
        # 注意 parent 是 self.widget，不是 self
        self.titleLabel = SubtitleLabel("批量智能分析", self.widget)
        self.viewLayout.addWidget(self.titleLabel)

        # 主布局
        self.viewLayout.setSpacing(15)

        # 1. 顶部统计卡片
        self.stats_card = CardWidget(self)
        self.stats_card.setFixedHeight(80)
        stats_layout = QHBoxLayout(self.stats_card)
        stats_layout.setContentsMargins(20, 0, 20, 0)

        self.stats_icon = IconWidget(FluentIcon.SYNC, self)
        self.stats_icon.setFixedSize(32, 32)

        stats_text_layout = QVBoxLayout()
        stats_text_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.stats_title = StrongBodyLabel("准备就绪", self)
        self.stats_desc = CaptionLabel("点击开始按钮进行分析", self)
        stats_text_layout.addWidget(self.stats_title)
        stats_text_layout.addWidget(self.stats_desc)

        stats_layout.addWidget(self.stats_icon)
        stats_layout.addLayout(stats_text_layout, 1)
        self.viewLayout.addWidget(self.stats_card)

        # 2. 进度条 (不确定进度/确定进度切换)
        self.progress_bar = ProgressBar(self)
        self.progress_bar.hide()
        self.indeterminate_bar = IndeterminateProgressBar(self)
        self.indeterminate_bar.hide()
        self.viewLayout.addWidget(self.progress_bar)
        self.viewLayout.addWidget(self.indeterminate_bar)

        # 3. 列表区域标题栏
        list_header = QHBoxLayout()
        list_header.addWidget(BodyLabel("待处理区块列表", self))
        list_header.addStretch(1)

        self.select_all_btn = TransparentToolButton(FluentIcon.CHECKBOX, self)
        self.select_all_btn.setToolTip("全选/取消全选")
        self.select_all_btn.clicked.connect(self._toggle_select_all)
        list_header.addWidget(self.select_all_btn)
        self.viewLayout.addLayout(list_header)

        # 4. 滚动列表区
        self.scroll_area = ScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("QScrollArea {border: none; background: transparent;}")

        self.scroll_widget = QWidget()
        self.scroll_layout = QVBoxLayout(self.scroll_widget)
        self.scroll_layout.setSpacing(8)
        self.scroll_layout.setContentsMargins(0, 0, 0, 0)
        self.scroll_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.scroll_area.setWidget(self.scroll_widget)
        self.viewLayout.addWidget(self.scroll_area, 1)  # 占据剩余空间

        # 5. 底部按钮栏
        button_layout = QHBoxLayout()
        button_layout.setContentsMargins(0, 10, 0, 0)

        self.cancel_btn = PushButton("取消", self)
        self.cancel_btn.clicked.connect(self._on_cancel)

        self.start_btn = PrimaryPushButton(FluentIcon.PLAY, "开始分析", self)
        self.start_btn.clicked.connect(self._start_analysis)

        self.hide_adjust_btn = PushButton(FluentIcon.EDIT, "隐藏并调整", self)
        self.hide_adjust_btn.clicked.connect(self._on_hide_and_adjust)
        self.hide_adjust_btn.hide()  # 初始隐藏

        self.apply_btn = PrimaryPushButton(FluentIcon.ACCEPT, "确认应用", self)
        self.apply_btn.clicked.connect(self._on_apply)
        self.apply_btn.hide()  # 初始隐藏

        button_layout.addWidget(self.cancel_btn)
        button_layout.addStretch(1)
        button_layout.addWidget(self.hide_adjust_btn)
        button_layout.addWidget(self.start_btn)
        button_layout.addWidget(self.apply_btn)

        self.viewLayout.addLayout(button_layout)

    def set_data(self, polygons, indices):
        """设置初始数据"""
        self.polygons = polygons
        self.indices = indices

        # 清空旧卡片
        for card in self.item_cards:
            card.deleteLater()
        self.item_cards.clear()

        # 生成新卡片
        for i, (poly, idx) in enumerate(zip(polygons, indices)):
            label = poly.get('label', '未命名')
            card = BatchItemCard(idx, label, self.scroll_widget)
            self.scroll_layout.addWidget(card)
            self.item_cards.append(card)

        self.stats_title.setText(f"已选择 {len(polygons)} 个区块")
        self.stats_desc.setText("确认参数后开始批量处理")

        # 重置按钮状态
        self.start_btn.show()
        self.start_btn.setEnabled(True)
        self.apply_btn.hide()
        self.hide_adjust_btn.hide()
        self.stats_icon.setIcon(FluentIcon.SYNC)

    def _start_analysis(self):
        """开始分析流程"""
        # UI 状态切换
        self.start_btn.setEnabled(False)
        self.select_all_btn.setEnabled(False)
        self.indeterminate_bar.show()
        self.indeterminate_bar.start()

        self.stats_title.setText("正在分析中...")
        self.stats_desc.setText("智能引擎正在计算最佳分割参数，请稍候...")
        self.stats_icon.setIcon(FluentIcon.SYNC)

        # 获取父级传递的 params (需要在 manager 中注入)
        if hasattr(self, 'analysis_params'):
            # 启动线程
            self.worker = BatchWorker(
                self.batch_splitter,  # 需注入
                self.image,  # 需注入
                self.polygons,
                self.analysis_params
            )
            self.worker.finished_signal.connect(self._on_analysis_finished)
            self.worker.error_signal.connect(self._on_analysis_error)

            # 设置卡片为加载态
            for card in self.item_cards:
                if card.checkbox.isChecked():
                    card.set_loading()

            self.worker.start()

    def _on_analysis_finished(self, voted_params, analysis_results):
        """分析完成回调"""
        self.indeterminate_bar.stop()
        self.indeterminate_bar.hide()
        self.start_btn.hide()
        self.apply_btn.show()
        self.hide_adjust_btn.show()
        self.select_all_btn.setEnabled(True)

        self.voted_params = voted_params
        # 生成分割结果 (统一参数)
        # 这里为了保持UI流畅，实际分割预览也应该异步，但通常 split 计算很快
        try:
            self.split_results = self.batch_splitter.batch_split_with_uniform_params(
                self.polygons,
                voted_params['rows'],
                voted_params['cols'],
                self.analysis_params['gap_percent'] / 100.0,
                self.analysis_params['split_mode']
            )
        except Exception as e:
            self._on_analysis_error(str(e))
            return

        # 更新卡片状态
        success_count = 0
        for i, card in enumerate(self.item_cards):
            if i < len(analysis_results):
                res = analysis_results[i]
                success = res.get('success', False)
                if success: success_count += 1

                # 如果是个体分析成功，显示其推荐值；如果失败，显示失败原因
                # 注意：最终应用的是 voted_params (统一参数)，但这里展示个体分析质量作为参考
                card.set_result(
                    success,
                    rows=res.get('rows', 0),
                    cols=res.get('cols', 0),
                    confidence=res.get('confidence', 0.0),
                    error=res.get('error', "")
                )

        # 更新统计卡片
        self.stats_title.setText("分析完成")
        self.stats_desc.setText(
            f"投票结果: {voted_params['rows']}行 × {voted_params['cols']}列 | 成功: {success_count}/{len(self.polygons)}")
        self.stats_icon.setIcon(FluentIcon.COMPLETED)

        # 显示通知
        InfoBar.success(
            title="分析完毕",
            content="请检查结果，取消勾选不满意的项目。点击“确认应用”结束，或“隐藏并调整”在画布上查看。",
            parent=self,
            position=InfoBarPosition.TOP_RIGHT,
            duration=3000
        )

    def _on_analysis_error(self, error_msg):
        self.indeterminate_bar.stop()
        self.indeterminate_bar.hide()
        self.start_btn.setEnabled(True)

        self.stats_title.setText("发生错误")
        self.stats_desc.setText(error_msg)
        self.stats_icon.setIcon(FluentIcon.ERROR)

    def _toggle_select_all(self):
        has_unchecked = any(not c.checkbox.isChecked() for c in self.item_cards)
        for c in self.item_cards:
            c.checkbox.setChecked(has_unchecked)

    def _get_enabled_data(self):
        """获取当前勾选的数据"""
        enabled_indices = []
        final_split_results = []

        # 确保split_results已经生成
        if not self.split_results:
            return [], []

        for i, card in enumerate(self.item_cards):
            if card.checkbox.isChecked():
                enabled_indices.append(card.index)
                if i < len(self.split_results):
                    final_split_results.append(self.split_results[i])

        return final_split_results, enabled_indices

    def _on_hide_and_adjust(self):
        """隐藏对话框并进入调整模式"""
        final_split_results, enabled_indices = self._get_enabled_data()

        if not enabled_indices:
            InfoBar.warning("未选择", "请至少保留一个需要分割的区块", parent=self)
            return

        self.hide_and_adjust_requested.emit(self.voted_params, final_split_results, enabled_indices)
        # 仅仅隐藏，不accept/reject，这样实例还保留着
        self.hide()

    def _on_apply(self):
        """点击应用"""
        final_split_results, enabled_indices = self._get_enabled_data()

        if not enabled_indices:
            InfoBar.warning("未选择", "请至少保留一个需要分割的区块", parent=self)
            return

        self.apply_requested.emit(self.voted_params, final_split_results, enabled_indices)
        self.accept()

    def _on_cancel(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait()
        self.reject()


class BatchManager(QObject):
    """
    批量管理器：连接 MainWindow 与 BatchDialog
    只需要在 MainWindow 初始化时实例化即可
    """

    def __init__(self, main_window):
        super().__init__(main_window)
        self.main_window = main_window
        self.dialog = None

        # 调整模式状态
        self.adjust_mode = False
        self.adjust_voted_params = None
        self.adjust_split_cache = {} # {index: polygons}

        # 自动连接主窗口信号 (在MainWindow中连接)

    def show_dialog(self):
        """显示批量处理对话框"""

        # 1. 如果已经在调整模式，且对话框实例存在，则直接显示原对话框（"找回"功能）
        if self.adjust_mode and self.dialog:
            self.dialog.show()
            self.dialog.activateWindow()
            # 提示用户
            InfoBar.info(
                title="继续批量操作",
                content="已恢复之前的批量分析会话。",
                parent=self.dialog,
                duration=2000
            )
            return

        state = self.main_window.state

        # 校验
        indices = state.selected_polygon_indices
        if not indices:
            InfoBar.warning(
                title="无法开始",
                content="请先按住 Shift 框选或点击选择多个区块",
                parent=self.main_window
            )
            return

        # 准备数据
        polygons = [state.current_labels["shapes"][i] for i in indices]

        # 提取参数
        params = {
            'contrast_factor': state.parameters.contrast_factor,
            'min_block_count': state.parameters.min_block_count,
            'max_block_count': state.parameters.max_block_count,
            'sensitivity_h': state.parameters.sensitivity_h,
            'sensitivity_v': state.parameters.sensitivity_v,
            'border_margin': state.parameters.border_margin,
            'split_mode': state.parameters.split_mode,
            'enable_directional_enhancement': state.parameters.enable_directional_enhancement,
            'use_equal_spacing_prior': state.parameters.enable_equal_spacing_prior,
            'force_invert': state.parameters.force_invert,
            'gap_percent': state.parameters.gap_percent,
            'max_workers': 4
        }

        # 创建新的对话框 (如果不存在或已关闭)
        # 注意：这里我们重新创建，是为了确保数据是最新的
        # 如果你想保留上次的分析结果，可以加逻辑判断，但通常重新选区后应该重置
        if self.dialog:
            self.dialog.deleteLater()

        self.dialog = BatchDialog(self.main_window)

        # 注入依赖
        self.dialog.batch_splitter = self.main_window.batch_splitter
        self.dialog.image = state.current_image
        self.dialog.analysis_params = params

        # 设置数据
        self.dialog.set_data(polygons, indices)

        # 连接回调
        self.dialog.apply_requested.connect(self._on_apply_batch)
        self.dialog.hide_and_adjust_requested.connect(self._on_hide_and_adjust)
        self.dialog.finished.connect(self._on_dialog_closed)

        self.dialog.exec()

    def _on_dialog_closed(self, result):
        """对话框完全关闭（Cancel或Apply后）时的清理"""
        # 只有在非调整模式下才清理，如果是 _on_hide_and_adjust 触发的 hide() 不会走这里
        if result != 0: # 0 是 Rejected? MessageBoxBase 的 result code 可能不同
            pass

    def _on_hide_and_adjust(self, voted_params, split_results, enabled_indices):
        """进入调整模式"""
        self.adjust_mode = True
        self.adjust_voted_params = voted_params

        # 将初始计算结果转为字典缓存，方便通过索引查找 {index: polygons}
        self.adjust_split_cache = {}
        for res, idx in zip(split_results, enabled_indices):
            self.adjust_split_cache[idx] = res

        # 设置UI视觉反馈：进入编辑模式
        self.main_window.set_adjustment_mode_visuals(True)

        # 触发一次预览更新
        self.update_adjust_preview()

        # 提示用户
        InfoBar.info(
            title="进入调整模式",
            content="• 画布上 Shift+点击 可增删选区\n• 点击控制面板“应用”完成，或“取消”退出\n• 再次点击工具栏“批量分析”可找回详情窗口",
            parent=self.main_window,
            duration=6000,
            position=InfoBarPosition.TOP_RIGHT
        )

        # 显示应用按钮（控制面板复用逻辑）
        if hasattr(self.main_window.control_panel, 'show_batch_apply_button'):
            self.main_window.control_panel.show_batch_apply_button()

    def update_adjust_preview(self):
        """根据当前选择动态更新批量预览"""
        if not self.adjust_mode:
            return

        state = self.main_window.state
        current_indices = state.selected_polygon_indices

        if not current_indices:
             # 如果全清空了，清除预览
            self.main_window.canvas_view.set_batch_preview_non_interactive([], [])
            return

        all_preview_polygons = []

        # 遍历当前选中的每一个索引
        for idx in current_indices:
            # 1. 如果缓存里有（之前对话框算过的），直接用缓存，速度快
            if idx in self.adjust_split_cache:
                all_preview_polygons.extend(self.adjust_split_cache[idx])

            # 2. 如果是新选中的（缓存里没有），使用投票参数实时计算
            elif 0 <= idx < len(state.current_labels["shapes"]):
                poly = state.current_labels["shapes"][idx]
                try:
                    # 使用 batch_splitter 的统一参数分割方法
                    new_split = self.main_window.batch_splitter.batch_split_with_uniform_params(
                        [poly], # 传入单个
                        rows=self.adjust_voted_params['rows'],
                        cols=self.adjust_voted_params['cols'],
                        gap=state.parameters.gap_percent / 100.0,
                        split_mode=state.parameters.split_mode
                    )
                    # batch_split 返回的是 List[List[Dict]]，我们需要取第一个结果
                    if new_split:
                        res = new_split[0]
                        all_preview_polygons.extend(res)
                        # 加入缓存，防止重复计算
                        self.adjust_split_cache[idx] = res
                except Exception as e:
                    print(f"Error splitting new selection {idx}: {e}")

        # 更新 CanvasView (非交互模式，仅展示)
        self.main_window.canvas_view.set_batch_preview_non_interactive(all_preview_polygons, current_indices)

    def apply_adjusted_selection(self):
        """应用调整后的选择 (由控制面板Apply按钮触发)"""
        if not self.adjust_mode:
            return

        state = self.main_window.state
        current_selection = state.selected_polygon_indices

        if not current_selection:
            InfoBar.warning("未选择", "请至少选择一个区块", parent=self.main_window)
            return

        # 重新生成最终的分割结果列表 (对应 indices 顺序)
        final_split_results_list = []

        # 同样利用缓存或重算
        for idx in current_selection:
            if idx in self.adjust_split_cache:
                final_split_results_list.append(self.adjust_split_cache[idx])
            else:
                 # 重新计算
                poly = state.current_labels["shapes"][idx]
                res = self.main_window.batch_splitter.batch_split_with_uniform_params(
                    [poly],
                    rows=self.adjust_voted_params['rows'],
                    cols=self.adjust_voted_params['cols'],
                    gap=state.parameters.gap_percent / 100.0,
                    split_mode=state.parameters.split_mode
                )[0]
                final_split_results_list.append(res)

        # 应用分割
        self._apply_batch_split_internal(
            self.adjust_voted_params,
            final_split_results_list, # 注意这里是 List[List[Poly]]
            current_selection
        )

        # 成功后退出调整模式
        self.exit_adjust_mode()

    def exit_adjust_mode(self):
        """退出调整模式 (由控制面板Cancel按钮触发)"""
        self.adjust_mode = False
        self.adjust_voted_params = None
        self.adjust_split_cache = {}

        # 移除视觉反馈
        self.main_window.set_adjustment_mode_visuals(False)

        # 清除预览
        self.main_window.canvas_view.set_batch_preview([], [])

        # 强制清除一次选区，避免状态残留
        self.main_window.state.clear_selection()

        # 隐藏应用按钮
        if hasattr(self.main_window.control_panel, 'hide_batch_apply_button'):
            self.main_window.control_panel.hide_batch_apply_button()

        # 关闭保留的对话框
        if self.dialog:
            self.dialog.close()
            self.dialog = None

        InfoBar.info("模式退出", "已退出批量调整模式", parent=self.main_window, duration=2000)

    def _on_apply_batch(self, voted_params, split_results, enabled_indices):
        """应用逻辑 (由Dialog Apply触发)"""
        self._apply_batch_split_internal(voted_params, split_results, enabled_indices)
        # 不需要手动 exit_adjust_mode，因为 Dialog accept 后会自动关闭，但要清理 adjust 状态
        self.adjust_mode = False
        self.main_window.set_adjustment_mode_visuals(False)

    def _apply_batch_split_internal(self, voted_params, split_results, enabled_indices):
        """内部应用逻辑"""
        state = self.main_window.state

        # 1. 记录历史
        state.push_history()

        # 2. 更新全局参数
        state.update_parameters(rows=voted_params['rows'], cols=voted_params['cols'])

        # 3. 执行替换 (关键：按索引倒序删除，防止索引偏移)
        # 获取要处理的原始索引列表 (只包含 enabled 的)
        indices_to_process = sorted(enabled_indices, reverse=True)

        # 先收集结果，避免一边删一边加导致混乱
        new_polygons = []
        for res in split_results:
            # 这里的 split_results 已经被 dialog 过滤过，只包含 checked 的
            # 但我们需要 flatten 它
            new_polygons.extend(res)

        # 删除旧的
        for idx in indices_to_process:
            if idx < len(state.current_labels["shapes"]):
                state.current_labels["shapes"].pop(idx)

        # 添加新的
        state.current_labels["shapes"].extend(new_polygons)

        # 4. 保存并刷新
        self.main_window.save_current_labels()
        state.clear_selection()
        state.set_labels(state.current_labels)  # 触发重绘

        # 5. 全局通知
        InfoBar.success(
            title="批量处理完成",
            content=f"已成功分割 {len(indices_to_process)} 个区块，生成 {len(new_polygons)} 个子块。",
            parent=self.main_window,
            duration=4000
        )