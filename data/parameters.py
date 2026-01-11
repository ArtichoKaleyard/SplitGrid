# data/parameters.py
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SplitParameters:
    """分割参数数据类"""
    # 基础分割参数
    rows: int = 5
    cols: int = 5
    gap_percent: float = 5.0
    line_thickness: int = 2

    # 智能分析参数
    contrast_factor: float = 1.0
    sensitivity_h: float = 0.5  # 水平方向灵敏度
    sensitivity_v: float = 0.5  # 垂直方向灵敏度
    border_margin: int = 10

    # 高级参数
    min_block_count: int = 2
    max_block_count: int = 100

    # 功能开关
    auto_recommend: bool = True
    split_mode: str = "wave_based"  # "uniform" 或 "wave_based"
    enable_directional_enhancement: bool = True
    enable_equal_spacing_prior: bool = True
    force_invert: bool = False

    def to_dict(self) -> dict:
        """转换为字典（用于传递给核心算法）"""
        return {
            'contrast_factor': self.contrast_factor,
            'min_blocks': self.min_block_count,
            'max_blocks': self.max_block_count,
            'sensitivity_h': self.sensitivity_h,
            'sensitivity_v': self.sensitivity_v,
            'border_margin': self.border_margin,
            'split_mode': self.split_mode,
            'enable_directional_enhancement': self.enable_directional_enhancement,
            'use_equal_spacing_prior': self.enable_equal_spacing_prior,
            'force_invert': self.force_invert
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'SplitParameters':
        """从字典创建实例"""
        return cls(
            contrast_factor=data.get('contrast_factor', 1.0),
            sensitivity_h=data.get('sensitivity_h', 0.5),
            sensitivity_v=data.get('sensitivity_v', 0.5),
            border_margin=data.get('border_margin', 10),
            min_block_count=data.get('min_blocks', 2),
            max_block_count=data.get('max_blocks', 100),
            split_mode=data.get('split_mode', 'uniform'),
            enable_directional_enhancement=data.get('enable_directional_enhancement', False),
            enable_equal_spacing_prior=data.get('use_equal_spacing_prior', True),
            force_invert=data.get('force_invert', False)
        )
