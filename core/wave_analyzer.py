# core/wave_analyzer.py
import cv2
import numpy as np
from typing import List, Tuple, Optional, Dict, Any
from scipy.signal import find_peaks


class WaveAnalyzer:
    """波形分析器 - 修复版，正确处理边界检测和内部网格线计算"""

    def __init__(self):
        self.debug_mode = False
        self.debug_callback = None

    def set_debug_mode(self, enabled: bool, callback=None):
        """设置调试模式"""
        self.debug_mode = enabled
        self.debug_callback = callback

    def analyze_with_perspective_correction(self, gray_img: np.ndarray,
                                            polygon_points: np.ndarray,
                                            contrast_factor: float = 1.0,
                                            min_blocks: int = 2,
                                            max_blocks: int = 100,
                                            sensitivity: float = 0.5,
                                            split_mode: str = "uniform") -> Tuple[int, int, Optional[dict]]:
        """
        改进的波形分析算法，修复边界检测和内部网格线计算问题
        """
        try:
            # 1. 透视矫正
            corrected_img, perspective_matrix, inverse_matrix = self.apply_perspective_correction_with_matrix(gray_img,
                                                                                                              polygon_points)
            if corrected_img is None or corrected_img.size == 0:
                print("透视矫正失败，使用原始图像")
                corrected_img = gray_img
                perspective_matrix = None
                inverse_matrix = None

            # 2. 预处理
            processed_img = self.preprocess_for_wave_analysis(corrected_img, contrast_factor)

            # 3. 应用定向形态学操作
            h_enhanced, v_enhanced = self.apply_directional_morphology(processed_img)

            # 4. 计算完整投影
            h_proj = np.sum(h_enhanced, axis=1)  # 水平投影
            v_proj = np.sum(v_enhanced, axis=0)  # 垂直投影

            # 5. 归一化和平滑
            h_proj_smooth = self.normalize_and_smooth_projection(h_proj)
            v_proj_smooth = self.normalize_and_smooth_projection(v_proj)

            # 6. 波峰检测
            h_peaks = self.detect_peaks_with_position(h_proj_smooth, sensitivity)
            v_peaks = self.detect_peaks_with_position(v_proj_smooth, sensitivity)

            # 7. 边界线和内部网格线分离 - 修复边界检测逻辑
            h_internal_peaks, h_boundary_peaks = self.separate_boundary_and_internal_peaks(
                h_peaks, len(h_proj_smooth))
            v_internal_peaks, v_boundary_peaks = self.separate_boundary_and_internal_peaks(
                v_peaks, len(v_proj_smooth))

            # 8. 根据分割模式处理结果 - 修复均匀模式的推荐逻辑
            if split_mode == "wave_based":
                # 基于波峰位置的智能分割
                rows = len(h_internal_peaks) + 1
                cols = len(v_internal_peaks) + 1

                wave_data = {
                    'h_split_lines': [peak['position'] for peak in h_internal_peaks],
                    'v_split_lines': [peak['position'] for peak in v_internal_peaks],
                    'h_internal_peaks': h_internal_peaks,
                    'v_internal_peaks': v_internal_peaks,
                    'h_boundary_peaks': h_boundary_peaks,
                    'v_boundary_peaks': v_boundary_peaks,
                    'corrected_shape': corrected_img.shape,
                    'original_polygon': polygon_points.tolist(),
                    'perspective_matrix': perspective_matrix.tolist() if perspective_matrix is not None else None,
                    'inverse_matrix': inverse_matrix.tolist() if inverse_matrix is not None else None
                }
            else:
                # 修复：传统均匀分割也应该使用正确的计算方式
                # 内部网格线数 + 1 = 区块数，而不是直接使用峰值总数
                rows = len(h_internal_peaks) + 1
                cols = len(v_internal_peaks) + 1

                # 应用最小最大区块数限制
                rows = max(min_blocks, min(max_blocks, rows))
                cols = max(min_blocks, min(max_blocks, cols))

                wave_data = None

            # 9. 调试显示 - 修复：显示边界检测信息
            if self.debug_mode and self.debug_callback:
                self.debug_callback(
                    h_proj_smooth, v_proj_smooth,
                    h_internal_peaks, v_internal_peaks,
                    h_boundary_peaks, v_boundary_peaks,
                    corrected_img, h_enhanced, v_enhanced, wave_data)

            print(f"波形分析结果 ({split_mode}模式):")
            print(f"  水平方向: {len(h_internal_peaks)}条内部网格线, {len(h_boundary_peaks)}条边界线")
            print(f"  垂直方向: {len(v_internal_peaks)}条内部网格线, {len(v_boundary_peaks)}条边界线")
            print(f"  推荐: {rows}行 x {cols}列")

            return rows, cols, wave_data

        except Exception as e:
            print(f"波形分析出错: {str(e)}")
            import traceback
            traceback.print_exc()
            return min_blocks, min_blocks, None

    def apply_perspective_correction_with_matrix(self, gray_img: np.ndarray,
                                                 polygon_points: np.ndarray) -> Tuple[
        Optional[np.ndarray], Optional[np.ndarray], Optional[np.ndarray]]:
        """
        应用透视矫正，同时返回变换矩阵
        返回: (矫正后图像, 正变换矩阵, 逆变换矩阵)
        """
        try:
            if len(polygon_points) != 4:
                return None, None, None

            # 对四边形点进行排序
            ordered_points = self.order_quadrilateral_points(polygon_points)

            # 计算目标矩形的尺寸
            width1 = np.linalg.norm(ordered_points[0] - ordered_points[1])
            width2 = np.linalg.norm(ordered_points[2] - ordered_points[3])
            height1 = np.linalg.norm(ordered_points[1] - ordered_points[2])
            height2 = np.linalg.norm(ordered_points[3] - ordered_points[0])

            target_width = int((width1 + width2) / 2)
            target_height = int((height1 + height2) / 2)

            # 确保尺寸至少为1
            target_width = max(1, target_width)
            target_height = max(1, target_height)

            # 定义目标矩形的四个顶点
            dst_points = np.array([
                [0, 0],
                [target_width - 1, 0],
                [target_width - 1, target_height - 1],
                [0, target_height - 1]
            ], dtype=np.float32)

            # 源点
            src_points = ordered_points.astype(np.float32)

            # 计算透视变换矩阵
            perspective_matrix = cv2.getPerspectiveTransform(src_points, dst_points)
            inverse_matrix = cv2.getPerspectiveTransform(dst_points, src_points)

            # 应用透视变换
            corrected = cv2.warpPerspective(gray_img, perspective_matrix,
                                            (target_width, target_height))

            return corrected, perspective_matrix, inverse_matrix

        except Exception as e:
            print(f"透视矫正失败: {str(e)}")
            return None, None, None

    def separate_boundary_and_internal_peaks(self, all_peaks: List[Dict],
                                             signal_length: int) -> Tuple[List[Dict], List[Dict]]:
        """
        修复版：基于边界忽略设置和间距分析分离边界线和内部网格线
        当边界忽略为0%时，只能根据平均间距排除边界
        """
        if len(all_peaks) <= 2:
            # 峰值太少，全部视为内部网格线
            return all_peaks, []

        # 获取当前的边界忽略百分比设置
        # 这里从调用链中获取，如果没有则默认为0
        border_percent = getattr(self, '_current_border_percent', 0.0)

        peak_centers = [peak['position'] for peak in all_peaks]
        peak_centers.sort()

        boundary_peaks = []
        internal_peaks = []

        # 修复：当边界忽略为0%时的特殊处理
        if border_percent == 0.0:
            # 当边界忽略为0%时，只能根据平均间距来判断边界
            if len(peak_centers) >= 3:
                # 计算相邻峰值间的平均间距
                intervals = [peak_centers[i + 1] - peak_centers[i] for i in range(len(peak_centers) - 1)]
                avg_interval = np.mean(intervals)

                # 检查边缘峰值是否异常接近边界（小于平均间距的一半）
                edge_threshold = avg_interval * 0.5

                for peak in all_peaks:
                    center = peak['position']
                    is_edge_boundary = False

                    # 检查是否过于接近边缘
                    if center < edge_threshold or center > signal_length - edge_threshold:
                        is_edge_boundary = True
                        print(f"峰值@{center}被识别为边界峰值（基于平均间距: {avg_interval:.1f}）")

                    if is_edge_boundary:
                        boundary_peaks.append(peak)
                    else:
                        internal_peaks.append(peak)
            else:
                # 峰值数量少于3个，全部视为内部网格线
                internal_peaks = all_peaks
        else:
            # 当边界忽略不为0%时，使用边界阈值判断
            boundary_threshold = signal_length * border_percent

            for peak in all_peaks:
                center = peak['position']
                is_boundary = False

                # 检查是否在边缘区域
                if center < boundary_threshold or center > signal_length - boundary_threshold:
                    is_boundary = True
                    print(f"峰值@{center}被识别为边界峰值（边界阈值: {boundary_threshold:.1f}）")

                if is_boundary:
                    boundary_peaks.append(peak)
                else:
                    internal_peaks.append(peak)

        print(
            f"边界分离结果（边界忽略: {border_percent * 100:.1f}%）: {len(internal_peaks)}条内部网格线, {len(boundary_peaks)}条边界线")
        return internal_peaks, boundary_peaks

    def detect_peaks_with_position(self, signal: np.ndarray, sensitivity: float) -> List[Dict]:
        """
        检测波峰并返回详细位置信息
        """
        # 计算自适应阈值
        threshold = self.calculate_adaptive_threshold(signal, sensitivity)

        # 使用scipy的find_peaks函数
        peaks, properties = find_peaks(signal,
                                       height=threshold,
                                       distance=max(1, len(signal) // 50),
                                       width=1)

        peak_data = []
        for i, peak_pos in enumerate(peaks):
            # 获取波峰的详细信息
            height = signal[peak_pos]

            # 计算波峰的起始和结束位置
            start_pos = peak_pos
            end_pos = peak_pos

            # 向左寻找波峰起始
            while start_pos > 0 and signal[start_pos] > threshold * 0.5:
                start_pos -= 1

            # 向右寻找波峰结束
            while end_pos < len(signal) - 1 and signal[end_pos] > threshold * 0.5:
                end_pos += 1

            peak_data.append({
                'position': int(peak_pos),
                'height': float(height),
                'start': int(start_pos),
                'end': int(end_pos),
                'width': int(end_pos - start_pos)
            })

        return peak_data

    def order_quadrilateral_points(self, points: np.ndarray) -> np.ndarray:
        """对四边形的点进行排序，确保按照左上、右上、右下、左下的顺序"""
        # 计算质心
        center = np.mean(points, axis=0)

        # 计算每个点相对于质心的角度
        angles = np.arctan2(points[:, 1] - center[1], points[:, 0] - center[0])

        # 按角度排序
        sorted_indices = np.argsort(angles)
        sorted_points = points[sorted_indices]

        # 找到最左上的点作为起始点
        sums = sorted_points[:, 0] + sorted_points[:, 1]
        start_idx = np.argmin(sums)

        # 重新排列，使左上角点在第一位
        ordered_points = np.roll(sorted_points, -start_idx, axis=0)

        return ordered_points

    def preprocess_for_wave_analysis(self, img: np.ndarray, contrast_factor: float) -> np.ndarray:
        """为波形分析预处理图像"""
        # 对比度增强
        if contrast_factor != 1.0:
            img = self.adjust_contrast(img, contrast_factor)

        # 高斯模糊去噪
        img = cv2.GaussianBlur(img, (3, 3), 0)

        # 自适应直方图均衡化
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        img = clahe.apply(img)

        return img

    def apply_directional_morphology(self, img: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """应用定向形态学操作"""
        edges = cv2.Canny(img, 50, 150)

        # 创建定向形态学核
        h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT,
                                             (1, max(1, img.shape[0] // 20)))
        v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT,
                                             (max(1, img.shape[1] // 20), 1))

        # 应用形态学操作
        h_enhanced = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, h_kernel)
        v_enhanced = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, v_kernel)

        return h_enhanced, v_enhanced

    def normalize_and_smooth_projection(self, projection: np.ndarray) -> np.ndarray:
        """归一化和平滑投影数据"""
        # 归一化
        if np.max(projection) > 0:
            projection = projection / np.max(projection)

        # 平滑
        kernel_size = max(3, len(projection) // 50)
        if kernel_size % 2 == 0:
            kernel_size += 1

        projection = cv2.GaussianBlur(projection.reshape(-1, 1),
                                      (1, kernel_size), 0).flatten()

        return projection

    def calculate_adaptive_threshold(self, projection: np.ndarray, sensitivity: float) -> float:
        """计算自适应阈值"""
        median_value = np.median(projection)
        std_value = np.std(projection)
        threshold = median_value + std_value * sensitivity * 2
        return threshold

    def adjust_contrast(self, img: np.ndarray, factor: float) -> np.ndarray:
        """调整图像对比度"""
        mean = np.mean(img)
        adjusted = (img - mean) * factor + mean
        return np.clip(adjusted, 0, 255).astype(np.uint8)
