# core/wave_analyzer.py
import cv2
import numpy as np
from typing import List, Tuple, Optional, Dict, Any
from scipy.signal import find_peaks


class WaveAnalyzer:
    """波形分析器 - 支持行列方向独立的灵敏度调节"""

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
                                            sensitivity_h: float = 0.5,  # 修改：水平方向灵敏度
                                            sensitivity_v: float = 0.5,  # 修改：垂直方向灵敏度
                                            border_margin: int = 10,
                                            split_mode: str = "uniform",
                                            enable_directional_enhancement: bool = False,
                                            use_equal_spacing_prior: bool = True,
                                            force_invert: bool = False  # === 新增参数 ===
                                            ) -> Tuple[int, int, Optional[dict]]:
        """
        修改版：支持行列方向独立的灵敏度设置和强制波形翻转

        参数：
            sensitivity_h: 水平方向（行）的灵敏度
            sensitivity_v: 垂直方向（列）的灵敏度
            use_equal_spacing_prior: 是否使用等间距先验进行波峰优化，默认True
            force_invert: 强制反转投影（当自动判断出错时使用）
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

                # **修复：方向增强后直接计算投影，不做额外反转**
                # 形态学操作产生的是二值图像，白色(255)表示检测到的线条
                h_proj = np.sum(h_enhanced, axis=1)  # 水平投影
                v_proj = np.sum(v_enhanced, axis=0)  # 垂直投影
                print("方向增强模式：使用形态学增强结果直接投影")

                # 如果在方向增强模式下也强制翻转 (罕见，但逻辑上支持)
                if force_invert:
                    print("方向增强模式下强制翻转投影")
                    h_proj = np.max(h_proj) - h_proj
                    v_proj = np.max(v_proj) - v_proj

            else:
                print("跳过定向形态学增强，使用智能投影分析")
                # **修复：智能投影分析，自动判断网格线类型**
                h_proj, v_proj = self.calculate_smart_projection_unified(processed_img, force_invert)

                # 为了调试显示的一致性，设置增强图像为预处理图像
                h_enhanced = processed_img
                v_enhanced = processed_img

            # 4. 归一化和平滑
            h_proj_smooth = self.normalize_and_smooth_projection(h_proj)
            v_proj_smooth = self.normalize_and_smooth_projection(v_proj)

            # 5. 波峰检测（改进版：使用prominence，行列独立的灵敏度）
            h_peaks = self.detect_peaks_with_prominence(h_proj_smooth, sensitivity_h)
            v_peaks = self.detect_peaks_with_prominence(v_proj_smooth, sensitivity_v)

            # 6. 后处理：基于等间距先验优化波峰（可选）
            if use_equal_spacing_prior:
                print("应用等间距先验优化...")
                h_peaks = self.refine_peaks_by_grid_logic(h_peaks, h_proj_smooth)
                v_peaks = self.refine_peaks_by_grid_logic(v_peaks, v_proj_smooth)
            else:
                print("跳过等间距先验优化")

            # 7. 严格边界过滤
            h_internal_peaks, h_boundary_peaks = self.strict_boundary_filter(
                h_peaks, len(h_proj_smooth), border_margin)
            v_internal_peaks, v_boundary_peaks = self.strict_boundary_filter(
                v_peaks, len(v_proj_smooth), border_margin)

            # 8. 根据分割模式处理结果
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

            # 9. 调试显示（修改：传递行列独立的灵敏度）
            if self.debug_mode and self.debug_callback:
                self.debug_callback(
                    h_proj_smooth, v_proj_smooth,
                    h_internal_peaks, v_internal_peaks,
                    h_boundary_peaks, v_boundary_peaks,
                    corrected_img, h_enhanced, v_enhanced,
                    wave_data, border_margin, sensitivity_h, sensitivity_v)

            enhancement_status = "启用" if enable_directional_enhancement else "禁用"
            prior_status = "启用" if use_equal_spacing_prior else "禁用"
            invert_status = "翻转" if force_invert else "正常"
            print(f"波形分析结果 ({split_mode}模式, 方向增强: {enhancement_status}, 等间距先验: {prior_status}, 投影: {invert_status}):")
            print(f"  边界设置: {border_margin}像素边距")
            print(f"  水平方向: {len(h_internal_peaks)}条内部网格线, {len(h_boundary_peaks)}条边界线 (灵敏度={sensitivity_h:.2f})")
            print(f"  垂直方向: {len(v_internal_peaks)}条内部网格线, {len(v_boundary_peaks)}条边界线 (灵敏度={sensitivity_v:.2f})")
            print(f"  推荐: {rows}行 x {cols}列")

            return rows, cols, wave_data

        except Exception as e:
            print(f"波形分析出错: {str(e)}")
            import traceback
            traceback.print_exc()
            return min_blocks, min_blocks, None

    def detect_peaks_with_prominence(self, signal: np.ndarray, sensitivity: float) -> List[Dict]:
        """
        改进版波峰检测：主要使用绝对高度(height)阈值，符合用户点击图表的直觉。
        通过灵敏度(sensitivity)同时控制绝对高度和相对显著性。
        """

        # =======================================================
        # 1. 统一映射逻辑：将灵敏度转换为阈值
        # =======================================================
        # 灵敏度 1.0 (最敏感) -> 阈值 0.0 (保留所有)
        # 灵敏度 0.0 (最迟钝) -> 阈值 1.0 (只保留最高)
        # 这里的 threshold 直接对应图表上的 Y 轴高度
        threshold_level = max(0.01, 1.0 - sensitivity)

        # =======================================================
        # 2. 参数设定
        # =======================================================
        # [主要条件] 绝对高度阈值：直接使用计算出的 threshold_level
        # 这确保了用户点击 Y=0.7 时，确实是切掉了 0.7 以下的线
        min_height = threshold_level

        # [次要条件] 相对显著性(Prominence)：用于过滤噪点
        # 我们不希望 prominence 成为主要瓶颈，所以给它一个较宽松的值。
        # 比如：设置为固定小值 (0.05) 或者 随灵敏度微弱变化 (threshold_level * 0.1)
        # 这里设置为 0.05，既能滤除微小毛刺，又不会误杀高基底的主波峰
        min_prominence = 0.05

        # 动态计算最小距离（防止密集误检）
        estimated_min_distance = max(3, len(signal) // 50)

        # =======================================================
        # 3. 执行检测
        # =======================================================
        # 关键修改：显式加入 height 参数
        peaks, properties = find_peaks(
            signal,
            height=min_height,          # <--- 灵敏度直接控制这里
            prominence=min_prominence,  # <--- 仅作为噪声门限
            distance=estimated_min_distance,
            width=1
        )

        if len(peaks) == 0:
            print(f"未检测到波峰 (Height阈值={min_height:.3f}, 灵敏度={sensitivity:.2f})")
            return []

        # 4. 构建返回数据
        peak_data = []
        prominences = properties['prominences']
        peak_heights = properties['peak_heights'] # find_peaks 提供了准确高度

        for i, peak_pos in enumerate(peaks):
            h = float(peak_heights[i])
            p = float(prominences[i])

            # 计算可视化用的相对阈值线
            rel_threshold = h - p / 2

            start_pos = peak_pos
            end_pos = peak_pos

            # 寻找波峰宽度边界
            while start_pos > 0 and signal[start_pos] > rel_threshold:
                start_pos -= 1

            # 向右寻找边界
            while end_pos < len(signal) - 1 and signal[end_pos] > rel_threshold:
                end_pos += 1

            peak_data.append({
                'position': int(peak_pos),
                'height': h,
                'prominence': p,
                'start': int(start_pos),
                'end': int(end_pos),
                'width': int(end_pos - start_pos),
                'threshold': float(rel_threshold)
            })

        # 调试日志
        print(f"检测到 {len(peak_data)} 个波峰 (灵敏度={sensitivity:.2f} -> 高度阈值={min_height:.3f})")

        return peak_data

    def refine_peaks_by_grid_logic(self, peaks: List[Dict], signal: np.ndarray) -> List[Dict]:
        """
        基于网格逻辑优化波峰：合并毛刺、补全缺失

        策略：
        1. 合并距离过近的波峰（宽波峰分裂问题）
        2. 基于众数间距剔除异常值
        3. (可选) 根据等间距模式补全缺失波峰
        """
        if len(peaks) < 2:
            return peaks

        # ===== 步骤1: 合并距离过近的相邻波峰 =====
        merged_peaks = []
        i = 0
        while i < len(peaks):
            current_peak = peaks[i]

            # 检查是否与下一个波峰过近
            if i + 1 < len(peaks):
                next_peak = peaks[i + 1]
                distance = next_peak['position'] - current_peak['position']
                avg_width = (current_peak['width'] + next_peak['width']) / 2

                # 如果距离小于平均宽度的1.2倍，认为是同一个波峰
                if distance < avg_width * 1.2:
                    print(f"  合并波峰: 位置{current_peak['position']}和{next_peak['position']} (距离={distance:.1f} < {avg_width*1.2:.1f})")
                    # 保留prominence更高的那个
                    if current_peak['prominence'] >= next_peak['prominence']:
                        merged_peaks.append(current_peak)
                    else:
                        merged_peaks.append(next_peak)
                    i += 2  # 跳过下一个
                    continue

            merged_peaks.append(current_peak)
            i += 1

        if len(merged_peaks) < 2:
            return merged_peaks

        # ===== 步骤2: 基于众数间距剔除异常值 =====
        # 计算相邻波峰间距
        gaps = [merged_peaks[i+1]['position'] - merged_peaks[i]['position']
                for i in range(len(merged_peaks) - 1)]

        if len(gaps) == 0:
            return merged_peaks

        # 计算中位数间距（比众数更稳健）
        median_gap = np.median(gaps)
        std_gap = np.std(gaps)

        print(f"  间距统计: 中位数={median_gap:.1f}, 标准差={std_gap:.1f}")

        # 过滤异常近的波峰
        filtered_peaks = [merged_peaks[0]]  # 保留第一个
        for i in range(1, len(merged_peaks)):
            current_gap = merged_peaks[i]['position'] - filtered_peaks[-1]['position']

            # 如果间距小于中位数的30%，认为是噪声
            if current_gap < median_gap * 0.3:
                print(f"  剔除异常近波峰: 位置{merged_peaks[i]['position']} (间距={current_gap:.1f} < {median_gap*0.3:.1f})")
                # 保留prominence更高的
                if merged_peaks[i]['prominence'] > filtered_peaks[-1]['prominence']:
                    filtered_peaks[-1] = merged_peaks[i]
            else:
                filtered_peaks.append(merged_peaks[i])

        # ===== 步骤3: (可选) 补全明显缺失的波峰 =====
        # 检查是否存在间距约为median_gap整数倍的情况
        completed_peaks = []
        for i in range(len(filtered_peaks)):
            completed_peaks.append(filtered_peaks[i])

            if i + 1 < len(filtered_peaks):
                gap = filtered_peaks[i+1]['position'] - filtered_peaks[i]['position']
                # 如果间距是中位数的1.8-2.2倍，说明中间可能漏检了1个
                if 1.8 * median_gap < gap < 2.2 * median_gap:
                    missing_pos = int((filtered_peaks[i]['position'] + filtered_peaks[i+1]['position']) / 2)
                    print(f"  补全缺失波峰: 位置{missing_pos} (间距={gap:.1f} ≈ 2×{median_gap:.1f})")

                    # 创建虚拟波峰（从信号中提取真实高度）
                    completed_peaks.append({
                        'position': missing_pos,
                        'height': float(signal[missing_pos]),
                        'prominence': median_gap * 0.1,  # 赋予较低prominence
                        'start': missing_pos - int(median_gap * 0.2),
                        'end': missing_pos + int(median_gap * 0.2),
                        'width': int(median_gap * 0.4),
                        'threshold': 0.0,
                        'is_complete': True
                    })

        # 重新排序
        completed_peaks.sort(key=lambda x: x['position'])

        print(f"  优化结果: {len(peaks)} -> {len(merged_peaks)} -> {len(filtered_peaks)} -> {len(completed_peaks)} 个波峰")
        return completed_peaks

    def apply_directional_morphology_fixed(self, img: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """
        修复版：应用定向形态学操作，不反转像素值
        返回的图像中白色(255)表示检测到的线条
        """
        # 边缘检测 - 产生白色边缘，黑色背景
        edges = cv2.Canny(img, 50, 150)

        # 创建定向形态学核
        h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT,
                                             (1, max(1, img.shape[0] // 20)))
        v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT,
                                             (max(1, img.shape[1] // 20), 1))

        # 应用形态学操作，增强特定方向的线条
        h_enhanced = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, h_kernel)
        v_enhanced = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, v_kernel)

        # **不进行像素值反转，保持白色线条(255)，黑色背景(0)**
        print(f"方向增强结果 - H增强范围: [{np.min(h_enhanced)}, {np.max(h_enhanced)}] (白色=线条)")
        print(f"方向增强结果 - V增强范围: [{np.min(v_enhanced)}, {np.max(v_enhanced)}] (白色=线条)")

        return h_enhanced, v_enhanced

    def calculate_smart_projection_unified(self, img: np.ndarray, force_invert: bool = False) -> Tuple[np.ndarray, np.ndarray]:
        """
        统一的智能投影计算。

        参数:
            img: 输入灰度图
            force_invert: 是否强制反转自动判断的结果
        """
        # 1. 计算两种投影方式
        # 原始投影 - 亮像素会产生更大的投影值
        h_proj_orig = np.sum(img, axis=1)  # 水平投影
        v_proj_orig = np.sum(img, axis=0)  # 垂直投影

        # 反转投影 - 暗像素会产生更大的投影值
        max_val = np.max(img)
        img_inverted = max_val - img
        h_proj_inv = np.sum(img_inverted, axis=1)
        v_proj_inv = np.sum(img_inverted, axis=0)

        # 2. 分析哪种投影的变化更明显（峰值更突出）
        h_var_orig = np.var(h_proj_orig)
        h_var_inv = np.var(h_proj_inv)
        v_var_orig = np.var(v_proj_orig)
        v_var_inv = np.var(v_proj_inv)

        # 3. 自动判断
        use_inverted = (h_var_inv + v_var_inv) > (h_var_orig + v_var_orig)

        decision_text = "检测到暗色网格线(自动)" if use_inverted else "检测到亮色网格线(自动)"

        # 4. 应用强制翻转逻辑
        if force_invert:
            use_inverted = not use_inverted
            decision_text += " -> [强制翻转生效]"

        print(f"{decision_text}: 使用{'反转' if use_inverted else '原始'}投影")

        if use_inverted:
            return h_proj_inv, v_proj_inv
        else:
            return h_proj_orig, v_proj_orig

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
                complete_flag = " (补全)" if peak.get('is_complete', False) else ""
                print(f"  峰值#{i + 1} @{center}: 内部网格线{complete_flag} ✓")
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
