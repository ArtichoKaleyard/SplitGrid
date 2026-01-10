# core/polygon_splitter.py
"""多边形分割器 - 处理透视变换和波峰位置"""
import cv2
import numpy as np
from typing import List, Dict, Any, Optional, Tuple


class PolygonSplitter:
    """多边形分割器 - 修复版，正确处理透视变换和波峰位置"""

    def __init__(self):
        pass

    def split_polygon(self, polygon: Dict[str, Any], rows: int, cols: int,
                      gap_ratio: float = 0.05, split_mode: str = "uniform",
                      wave_data: Optional[dict] = None) -> List[Dict[str, Any]]:
        """
        分割多边形，修复透视变换问题
        """
        points = np.array(polygon["points"], dtype=np.float32)

        if len(points) != 4:
            raise ValueError("只支持四边形区域分割")

        if split_mode == "wave_based" and wave_data is not None:
            return self.split_polygon_wave_based(polygon, wave_data, gap_ratio)
        else:
            return self.split_polygon_uniform(polygon, rows, cols, gap_ratio)

    def split_polygon_wave_based(self, polygon: Dict[str, Any], wave_data: dict,
                                 gap_ratio: float) -> List[Dict[str, Any]]:
        """
        修复版：基于波峰位置的智能分割，正确处理透视变换
        """
        points = np.array(polygon["points"], dtype=np.float32)

        # 获取波峰数据
        h_split_lines = wave_data.get('h_split_lines', [])
        v_split_lines = wave_data.get('v_split_lines', [])
        corrected_shape = wave_data.get('corrected_shape', (100, 100))

        # 获取预计算的变换矩阵
        inverse_matrix = wave_data.get('inverse_matrix')
        if inverse_matrix is not None:
            inverse_matrix = np.array(inverse_matrix, dtype=np.float32)
        else:
            # 如果没有预计算的矩阵，重新计算
            ordered_points = self.order_quadrilateral_points(points)
            _, _, _, inverse_matrix = self.setup_perspective_transform(ordered_points)

        # 矫正图像的尺寸
        corrected_height, corrected_width = corrected_shape[:2]

        # 构建完整的分割线列表（包含边界）
        h_all_lines = [0] + h_split_lines + [corrected_height]
        v_all_lines = [0] + v_split_lines + [corrected_width]

        h_all_lines.sort()
        v_all_lines.sort()

        print(f"分割线位置:")
        print(f"  水平线: {h_all_lines}")
        print(f"  垂直线: {v_all_lines}")

        # 应用间隙调整
        h_segments = self.apply_gap_to_segments(h_all_lines, gap_ratio)
        v_segments = self.apply_gap_to_segments(v_all_lines, gap_ratio)

        print(f"间隙调整后段数: 水平{len(h_segments)}, 垂直{len(v_segments)}")

        # 生成多边形
        new_polygons = []

        for r in range(len(h_segments)):
            for c in range(len(v_segments)):
                # 获取单元格边界
                y1, y2 = h_segments[r]
                x1, x2 = v_segments[c]

                # 在矫正图像空间中创建矩形
                rect_points = np.array([
                    [x1, y1], [x2, y1], [x2, y2], [x1, y2]
                ], dtype=np.float32)

                # 变换回原始空间
                original_points = cv2.perspectiveTransform(
                    rect_points.reshape(-1, 1, 2), inverse_matrix)
                original_points = original_points.reshape(-1, 2)

                # 创建新多边形
                new_poly = polygon.copy()
                new_poly["points"] = original_points.tolist()
                new_polygons.append(new_poly)

        print(
            f"生成了 {len(new_polygons)} 个多边形，应为 {len(h_segments)} x {len(v_segments)} = {len(h_segments) * len(v_segments)}")

        return new_polygons

    def apply_gap_to_segments(self, boundaries: List[float], gap_ratio: float) -> List[Tuple[float, float]]:
        """
        修复版：对边界列表应用间隙，返回段的起始和结束位置
        """
        if len(boundaries) < 2:
            return [(0, boundaries[0] if boundaries else 100)]

        segments = []
        total_length = boundaries[-1] - boundaries[0]
        num_segments = len(boundaries) - 1

        if num_segments <= 0:
            return [(boundaries[0], boundaries[-1])]

        # 总间隙
        total_gap = total_length * gap_ratio
        gap_per_interval = total_gap / (num_segments + 1) if num_segments > 0 else 0

        for i in range(num_segments):
            start_boundary = boundaries[i]
            end_boundary = boundaries[i + 1]

            # 计算实际的段起始和结束位置
            if i == 0:
                # 第一段：从边界开始，但留出右侧间隙
                segment_start = start_boundary
                segment_end = end_boundary - gap_per_interval / 2
            elif i == num_segments - 1:
                # 最后一段：到边界结束，但留出左侧间隙
                segment_start = start_boundary + gap_per_interval / 2
                segment_end = end_boundary
            else:
                # 中间段：两侧都留出间隙
                segment_start = start_boundary + gap_per_interval / 2
                segment_end = end_boundary - gap_per_interval / 2

            # 确保段有效
            if segment_start < segment_end:
                segments.append((segment_start, segment_end))

        return segments

    def split_polygon_uniform(self, polygon: Dict[str, Any], rows: int, cols: int,
                              gap_ratio: float) -> List[Dict[str, Any]]:
        """传统的均匀分割方法"""
        points = np.array(polygon["points"], dtype=np.float32)

        # 对点进行排序
        ordered_points = self.order_quadrilateral_points(points)

        # 计算透视变换
        width, height, perspective_matrix, inverse_matrix = self.setup_perspective_transform(ordered_points)

        # 生成均匀网格
        new_polygons = []

        # 计算间隙
        gap_x = width * gap_ratio / (cols + 1)
        gap_y = height * gap_ratio / (rows + 1)

        # 调整单元格大小
        cell_width = (width - (cols + 1) * gap_x) / cols
        cell_height = (height - (rows + 1) * gap_y) / rows

        # 生成每个单元格
        for r in range(rows):
            for c in range(cols):
                # 计算单元格位置
                x1 = gap_x + c * (cell_width + gap_x)
                y1 = gap_y + r * (cell_height + gap_y)
                x2 = x1 + cell_width
                y2 = y1 + cell_height

                # 创建矩形
                rect_points = np.array([
                    [x1, y1], [x2, y1], [x2, y2], [x1, y2]
                ], dtype=np.float32)

                # 变换回原始空间
                original_points = cv2.perspectiveTransform(
                    rect_points.reshape(-1, 1, 2), inverse_matrix)
                original_points = original_points.reshape(-1, 2)

                # 创建新多边形
                new_poly = polygon.copy()
                new_poly["points"] = original_points.tolist()
                new_polygons.append(new_poly)

        return new_polygons

    def setup_perspective_transform(self, ordered_points: np.ndarray) -> Tuple[int, int, np.ndarray, np.ndarray]:
        """设置透视变换"""
        # 计算目标矩形尺寸
        width1 = np.linalg.norm(ordered_points[0] - ordered_points[1])
        width2 = np.linalg.norm(ordered_points[2] - ordered_points[3])
        height1 = np.linalg.norm(ordered_points[1] - ordered_points[2])
        height2 = np.linalg.norm(ordered_points[3] - ordered_points[0])

        width = int((width1 + width2) / 2)
        height = int((height1 + height2) / 2)

        width = max(1, width)
        height = max(1, height)

        # 定义变换
        src_pts = ordered_points.astype(np.float32)
        dst_pts = np.array([[0, 0], [width, 0], [width, height], [0, height]], dtype=np.float32)

        perspective_matrix = cv2.getPerspectiveTransform(src_pts, dst_pts)
        inverse_matrix = cv2.getPerspectiveTransform(dst_pts, src_pts)

        return width, height, perspective_matrix, inverse_matrix

    def order_quadrilateral_points(self, points: np.ndarray) -> np.ndarray:
        """对四边形点进行排序"""
        center = np.mean(points, axis=0)
        angles = np.arctan2(points[:, 1] - center[1], points[:, 0] - center[0])
        sorted_indices = np.argsort(angles)
        sorted_points = points[sorted_indices]

        sums = sorted_points[:, 0] + sorted_points[:, 1]
        start_idx = np.argmin(sums)
        ordered_points = np.roll(sorted_points, -start_idx, axis=0)

        return ordered_points
