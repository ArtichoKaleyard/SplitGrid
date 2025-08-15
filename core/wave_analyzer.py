# core/wave_analyzer.py
import cv2
import numpy as np
from typing import List, Tuple, Optional, Dict, Any
from scipy.signal import find_peaks


class WaveAnalyzer:
    """波形分析器 - 支持关闭方向增强功能"""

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
                                            border_margin: int = 10,
                                            split_mode: str = "uniform",
                                            enable_directional_enhancement: bool = False) -> Tuple[
        int, int, Optional[dict]]:
        """
        改进的波形分析算法，修正方向增强和投影方向问题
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

            # 3. 根据设置选择处理方式
            if enable_directional_enhancement:
                print("使用定向形态学增强")
                h_enhanced, v_enhanced = self.apply_directional_morphology_fixed(processed_img)
                # **修复：对于形态学增强的结果，白色线条应该产生峰值**
                h_proj = np.sum(h_enhanced, axis=1)  # 水平投影
                v_proj = np.sum(v_enhanced, axis=0)  # 垂直投影
                print("方向增强模式：边缘检测结果，白色线条产生峰值")
            else:
                print("跳过定向形态学增强，直接使用图像投影")
                # **修复：对于原始图像，需要判断网格线特征**
                h_proj, v_proj, is_inverted = self.calculate_smart_projection(processed_img)

                # 为了调试显示的一致性，设置增强图像为预处理图像
                h_enhanced = processed_img
                v_enhanced = processed_img

            # 4. 归一化和平滑
            h_proj_smooth = self.normalize_and_smooth_projection(h_proj)
            v_proj_smooth = self.normalize_and_smooth_projection(v_proj)

            # 5. 波峰检测
            h_peaks = self.detect_peaks_with_position(h_proj_smooth, sensitivity)
            v_peaks = self.detect_peaks_with_position(v_proj_smooth, sensitivity)

            # 6. 严格边界过滤
            h_internal_peaks, h_boundary_peaks = self.strict_boundary_filter(
                h_peaks, len(h_proj_smooth), border_margin)
            v_internal_peaks, v_boundary_peaks = self.strict_boundary_filter(
                v_peaks, len(v_proj_smooth), border_margin)

            # 7. 根据分割模式处理结果
            if split_mode == "wave_based":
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
                rows = len(h_internal_peaks) + 1
                cols = len(v_internal_peaks) + 1
                rows = max(min_blocks, min(max_blocks, rows))
                cols = max(min_blocks, min(max_blocks, cols))
                wave_data = None

            # 8. 调试显示
            if self.debug_mode and self.debug_callback:
                self.debug_callback(
                    h_proj_smooth, v_proj_smooth,
                    h_internal_peaks, v_internal_peaks,
                    h_boundary_peaks, v_boundary_peaks,
                    corrected_img, h_enhanced, v_enhanced, wave_data, border_margin)

            enhancement_status = "启用" if enable_directional_enhancement else "禁用"
            print(f"波形分析结果 ({split_mode}模式, 方向增强: {enhancement_status}):")
            print(f"  边界设置: {border_margin}像素边距")
            print(f"  水平方向: {len(h_internal_peaks)}条内部网格线, {len(h_boundary_peaks)}条边界线")
            print(f"  垂直方向: {len(v_internal_peaks)}条内部网格线, {len(v_boundary_peaks)}条边界线")
            print(f"  推荐: {rows}行 x {cols}列")

            return rows, cols, wave_data

        except Exception as e:
            print(f"波形分析出错: {str(e)}")
            import traceback
            traceback.print_exc()
            return min_blocks, min_blocks, None

    def apply_directional_morphology_fixed(self, img: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """修复版：应用定向形态学操作，确保正确处理像素值"""
        # 边缘检测
        edges = cv2.Canny(img, 50, 150)

        # 创建定向形态学核
        h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT,
                                             (1, max(1, img.shape[0] // 20)))
        v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT,
                                             (max(1, img.shape[1] // 20), 1))

        # 应用形态学操作，增强特定方向的线条
        h_enhanced = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, h_kernel)
        v_enhanced = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, v_kernel)

        # **修复：确保增强结果是正确的**
        # edges已经是二值图像，255表示边缘（白色），0表示背景（黑色）
        # 形态学操作后仍然保持这个特性

        print(f"方向增强结果 - H增强范围: [{np.min(h_enhanced)}, {np.max(h_enhanced)}]")
        print(f"方向增强结果 - V增强范围: [{np.min(v_enhanced)}, {np.max(v_enhanced)}]")

        return h_enhanced, v_enhanced

    def calculate_smart_projection(self, img: np.ndarray) -> Tuple[np.ndarray, np.ndarray, bool]:
        """
        智能计算投影，自动判断是否需要反转
        返回: (h_proj, v_proj, is_inverted)
        """
        # 原始投影
        h_proj_orig = np.sum(img, axis=1)  # 水平投影（对每行求和）
        v_proj_orig = np.sum(img, axis=0)  # 垂直投影（对每列求和）

        # 反转投影
        max_val = np.max(img)
        img_inverted = max_val - img
        h_proj_inv = np.sum(img_inverted, axis=1)
        v_proj_inv = np.sum(img_inverted, axis=0)

        # 分析哪种投影的变化更明显
        h_var_orig = np.var(h_proj_orig)
        h_var_inv = np.var(h_proj_inv)
        v_var_orig = np.var(v_proj_orig)
        v_var_inv = np.var(v_proj_inv)

        # 选择变化更明显的投影
        use_inverted = (h_var_inv + v_var_inv) > (h_var_orig + v_var_orig)

        if use_inverted:
            print("检测到暗色网格线，使用反转投影")
            return h_proj_inv, v_proj_inv, True
        else:
            print("检测到亮色网格线，使用原始投影")
            return h_proj_orig, v_proj_orig, False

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

    def strict_boundary_filter(self, all_peaks: List[Dict],
                               signal_length: int,
                               border_margin: int) -> Tuple[List[Dict], List[Dict]]:
        """
        严格的边界过滤器：完全排除边界区域内的波峰
        """
        if len(all_peaks) == 0:
            return [], []

        internal_peaks = []
        boundary_peaks = []

        print(f"\n=== 严格边界过滤 ===")
        print(f"信号长度: {signal_length}, 边界边距: {border_margin}像素")
        print(f"有效内部区域: [{border_margin}, {signal_length - border_margin}]")

        for i, peak in enumerate(all_peaks):
            center = peak['position']

            # 严格判断：只有完全在内部区域的波峰才被认为是内部网格线
            if border_margin <= center <= signal_length - border_margin:
                internal_peaks.append(peak)
                print(f"  峰值#{i + 1} @{center}: 内部网格线 ✓")
            else:
                boundary_peaks.append(peak)
                print(f"  峰值#{i + 1} @{center}: 边界线 (排除) ✗")

        print(f"过滤结果: {len(internal_peaks)}条内部网格线, {len(boundary_peaks)}条边界线")
        print(f"===================\n")

        return internal_peaks, boundary_peaks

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

        print(f"检测到 {len(peak_data)} 个波峰: {[p['position'] for p in peak_data]}")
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
