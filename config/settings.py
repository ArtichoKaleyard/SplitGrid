# config/settings.py
"""应用程序和分割相关设置模块"""
from typing import Dict, Any


class AppSettings:
    """应用程序设置"""

    def __init__(self):
        # 分割参数默认值
        self.default_rows = 2
        self.default_cols = 2
        self.default_gap_percent = 5.0
        self.default_line_thickness = 2

        # 自动推荐参数默认值
        self.default_contrast = 0.3
        self.default_min_block_count = 2
        self.default_max_block_count = 100
        self.default_sensitivity = 0.5
        self.default_border_margin = 10

        # 界面设置
        self.window_geometry = "1400x900"
        self.control_panel_width = 250

        # 缩放设置
        self.min_zoom = 0.1
        self.max_zoom = 5.0
        self.zoom_step = 0.1

        # 分割模式
        self.SPLIT_MODE_UNIFORM = "uniform"  # 均匀分割
        self.SPLIT_MODE_WAVE_BASED = "wave_based"  # 基于波峰的分割

        self.default_split_mode = self.SPLIT_MODE_UNIFORM


class SplitSettings:
    """分割相关设置"""

    def __init__(self):
        self.mode = AppSettings().default_split_mode
        self.use_auto_recommend = False
        self.enable_wave_detection = True
        self.enable_directional_enhancement = False  # 新增：方向增强开关，默认关闭

    def to_dict(self) -> Dict[str, Any]:
        return {
            'mode': self.mode,
            'use_auto_recommend': self.use_auto_recommend,
            'enable_wave_detection': self.enable_wave_detection,
            'enable_directional_enhancement': self.enable_directional_enhancement
        }

    def from_dict(self, data: Dict[str, Any]) -> None:
        self.mode = data.get('mode', AppSettings().default_split_mode)
        self.use_auto_recommend = data.get('use_auto_recommend', False)
        self.enable_wave_detection = data.get('enable_wave_detection', True)
        self.enable_directional_enhancement = data.get('enable_directional_enhancement', False)
