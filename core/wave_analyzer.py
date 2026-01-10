# core/wave_analyzer.py
"""波形分析器 - 支持行列方向独立的灵敏度调节"""
import cv2
import numpy as np
from typing import List, Tuple, Optional, Dict, Any, Callable
from scipy.signal import find_peaks


class WaveAnalyzer:
    """波形分析器 - 支持行列方向独立的灵敏度调节"""

    def __init__(self):
        self.debug_mode = False
        self.debug_callback: Optional[Callable] = None

    def set_debug_mode(self, enabled: bool, callback: Optional[Callable] = None):
        """
        设置调试模式

        Args:
            enabled: 是否启用调试
            callback: 调试回调函数，签名为:
                callback(debug_data: Dict[str, Any]) -> None

                debug_data 包含:
                {
                    'h_proj': np.ndarray,
                    'v_proj': np.ndarray,
                    'h_internal_peaks': List[Dict],
                    'v_internal_peaks': List[Dict],
                    'h_boundary_peaks': List[Dict],
                    'v_boundary_peaks': List[Dict],
                    'corrected_img': np.ndarray,
                    'h_enhanced': np.ndarray,
                    'v_enhanced': np.ndarray,
                    'wave_data': Dict,
                    'border_margin': int,
                    'sensitivity_h': float,
                    'sensitivity_v': float
                }
        """
        self.debug_mode = enabled
        self.debug_callback = callback

    def analyze_with_perspective_correction(
        self,
        gray_img: np.ndarray,
        polygon_points: np.ndarray,
        contrast_factor: float = 1.0,
        min_blocks: int = 2,
        max_blocks: int = 100,
        sensitivity_h: float = 0.5,
        sensitivity_v: float = 0.5,
        border_margin: int = 10,
        split_mode: str = "uniform",
        enable_directional_enhancement: bool = False,
        use_equal_spacing_prior: bool = True,
        force_invert: bool = False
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
            corrected_img, perspective_matrix, inverse_matrix = \
                self.apply_perspective_correction_with_matrix(gray_img, polygon_points)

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

            # 5. 波峰检测（修改：接收返回的实际阈值）
            h_peaks, h_thresh_val = self.detect_peaks_with_prominence(h_proj_smooth, sensitivity_h)
            v_peaks, v_thresh_val = self.detect_peaks_with_prominence(v_proj_smooth, sensitivity_v)

            # 6. 后处理：基于等间距先验优化波峰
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
                    'h_actual_threshold': h_thresh_val,
                    'v_actual_threshold': v_thresh_val,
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
                # 即使非wave_based模式，也传递阈值供调试使用
                wave_data = {
                    'h_actual_threshold': h_thresh_val,
                    'v_actual_threshold': v_thresh_val
                }

            # 9. 调试回调（框架无关）
            if self.debug_mode and self.debug_callback:
                debug_data = {
                    'h_proj': h_proj_smooth,
                    'v_proj': v_proj_smooth,
                    'h_internal_peaks': h_internal_peaks,
                    'v_internal_peaks': v_internal_peaks,
                    'h_boundary_peaks': h_boundary_peaks,
                    'v_boundary_peaks': v_boundary_peaks,
                    'corrected_img': corrected_img,
                    'h_enhanced': h_enhanced,
                    'v_enhanced': v_enhanced,
                    'wave_data': wave_data,
                    'border_margin': border_margin,
                    'sensitivity_h': sensitivity_h,
                    'sensitivity_v': sensitivity_v
                }
                self.debug_callback(debug_data)

            # 10. 打印日志
            enhancement_status = "启用" if enable_directional_enhancement else "禁用"
            prior_status = "启用" if use_equal_spacing_prior else "禁用"
            invert_status = "翻转" if force_invert else "正常"

            print(f"波形分析结果 ({split_mode}模式, 方向增强: {enhancement_status}, "
                  f"等间距先验: {prior_status}, 投影: {invert_status}):")
            print(f"  边界设置: {border_margin}像素边距")
            print(f"  水平方向: {len(h_internal_peaks)}条内部网格线, {len(h_boundary_peaks)}条边界线 "
                  f"(灵敏度={sensitivity_h:.2f}, 实际阈值={h_thresh_val:.3f})")
            print(f"  垂直方向: {len(v_internal_peaks)}条内部网格线, {len(v_boundary_peaks)}条边界线 "
                  f"(灵敏度={sensitivity_v:.2f}, 实际阈值={v_thresh_val:.3f})")
            print(f"  推荐: {rows}行 x {cols}列")

            return rows, cols, wave_data

        except Exception as e:
            print(f"波形分析出错: {str(e)}")
            import traceback
            traceback.print_exc()
            return min_blocks, min_blocks, None

    def detect_peaks_with_prominence(self, signal: np.ndarray, sensitivity: float) -> Tuple[List[Dict], float]:
        """
        重写版：灵敏度直接映射到阈值，底噪仅作参考

        核心逻辑：
        1. 灵敏度 S ∈ [0, 1] 线性映射到阈值 T ∈ [threshold_min, threshold_max]
        2. T = threshold_max - S * (threshold_max - threshold_min)
        3. 底噪仅用于确定 threshold_min 和可视化参考
        """

        # === 1. 估算底噪（仅作参考） ===
        margin = max(5, int(len(signal) * 0.05))
        valid_signal = signal[margin:-margin] if len(signal) > 2*margin else signal
        if len(valid_signal) == 0:
            valid_signal = signal

        noise_floor = np.median(valid_signal)
        signal_max = np.max(valid_signal)
        signal_min = np.min(valid_signal)

        # === 2. 定义阈值映射范围 ===
        # 下限：略低于底噪（允许挖掘被噪声淹没的峰）
        threshold_min = max(0.0, noise_floor - 0.1)

        # 上限：接近但不等于1.0（避免浮点精度问题）
        threshold_max = 0.98

        # === 3. 灵敏度到阈值的线性映射 ===
        # S=0 -> T=0.98 (最高阈值，最不敏感)
        # S=1 -> T=threshold_min (最低阈值，最敏感)
        min_height = threshold_max - sensitivity * (threshold_max - threshold_min)

        # 记录映射信息（调试用）
        print(f"\n=== 阈值映射 ===")
        print(f"信号范围: [{signal_min:.3f}, {signal_max:.3f}]")
        print(f"底噪估计: {noise_floor:.3f}")
        print(f"阈值范围: [{threshold_min:.3f}, {threshold_max:.3f}]")
        print(f"灵敏度: {sensitivity:.3f} -> 阈值: {min_height:.3f}")

        # === 4. prominence 自适应设置 ===
        # 作为噪声过滤器：要求峰值显著性至少为信号波动的5%
        dynamic_range = signal_max - signal_min
        if dynamic_range > 0.05:
            # 相对模式：基于信号范围
            min_prominence = dynamic_range * 0.05
        else:
            # 绝对模式：信号过于平坦，使用固定值
            min_prominence = 0.01

        print(f"Prominence阈值: {min_prominence:.3f} (噪声过滤)")

        # === 5. 最小间距（防止密集误检） ===
        estimated_min_distance = max(3, len(signal) // 50)

        # === 6. 执行波峰检测 ===
        peaks, properties = find_peaks(
            signal,
            height=min_height,              # 主要条件：绝对高度
            prominence=min_prominence,      # 辅助条件：噪声过滤
            distance=estimated_min_distance,
            width=1
        )

        # === 7. 边界情况处理 ===
        if len(peaks) == 0:
            print(f"⚠ 未检测到波峰 (阈值={min_height:.3f})")
            if min_height > signal_max:
                print(f"  原因：阈值({min_height:.3f}) > 信号最大值({signal_max:.3f})")
                print(f"  建议：提高灵敏度到至少 {1.0 - (signal_max - threshold_min) / (threshold_max - threshold_min):.2f}")
            return [], min_height

        if len(peaks) > 200:
            print(f"⚠ 检测到过多波峰({len(peaks)}个)，可能包含大量噪声")
            print(f"  建议：降低灵敏度或检查图像质量")

        # === 8. 构建返回数据 ===
        peak_data = []
        prominences = properties['prominences']
        peak_heights = properties['peak_heights']

        for i, peak_pos in enumerate(peaks):
            h = float(peak_heights[i])
            p = float(prominences[i])

            # 计算相对阈值线（prominence的一半处）
            rel_threshold = h - p / 2

            # 寻找波峰宽度边界
            start_pos = peak_pos
            end_pos = peak_pos

            while start_pos > 0 and signal[start_pos] > rel_threshold:
                start_pos -= 1

            while end_pos < len(signal) - 1 and signal[end_pos] > rel_threshold:
                end_pos += 1

            peak_data.append({
                'position': int(peak_pos),
                'height': h,
                'prominence': p,
                'start': int(start_pos),
                'end': int(end_pos),
                'width': int(end_pos - start_pos),
                'threshold': float(rel_threshold)  # 相对阈值（可视化用）
            })

        # === 9. 统计信息 ===
        heights = [p['height'] for p in peak_data]
        prominences_list = [p['prominence'] for p in peak_data]

        print(f"✓ 检测到 {len(peak_data)} 个波峰")
        print(f"  高度范围: [{min(heights):.3f}, {max(heights):.3f}]")
        print(f"  Prominence范围: [{min(prominences_list):.3f}, {max(prominences_list):.3f}]")
        print(f"=================\n")

        return peak_data, min_height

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
        优化版：基于Sobel梯度和长矩形核的方向增强
        优势：比Canny更抗噪，能有效连接断裂的网格线，且方向分离度更好
        """
        # 1. 基础降噪 (轻微)
        # 如果预处理已经做了高斯模糊，这里可以跳过或使用较小的核
        blurred = cv2.GaussianBlur(img, (3, 3), 0)

        # 2. 计算梯度 (Sobel算子)
        # cv2.CV_16S 防止溢出，ksize=3 为常用核大小
        # grad_x: 垂直边缘 (检测纵向线)
        grad_x = cv2.Sobel(blurred, cv2.CV_16S, 1, 0, ksize=3)
        # grad_y: 水平边缘 (检测横向线)
        grad_y = cv2.Sobel(blurred, cv2.CV_16S, 0, 1, ksize=3)

        # 转回 uint8
        abs_grad_x = cv2.convertScaleAbs(grad_x)
        abs_grad_y = cv2.convertScaleAbs(grad_y)

        # 3. 二值化 (Otsu自动阈值)
        # 将灰度梯度转换为二值线条，去除弱边缘噪声
        _, binary_v = cv2.threshold(abs_grad_x, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        _, binary_h = cv2.threshold(abs_grad_y, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        # 4. 定向形态学闭运算 (连接断线)
        # 动态计算核的大小，取决于图像尺寸
        h, w = img.shape

        # 水平方向核：高度很小(1-3)，宽度较长(连接横线)
        # 增加宽度因子 (w // 30) 可以连接更长的断线，但也可能连接噪声，需权衡
        kernel_w = max(5, w // 40)
        h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kernel_w, 1))

        # 垂直方向核：宽度很小(1-3)，高度较长(连接竖线)
        kernel_h = max(5, h // 40)
        v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, kernel_h))

        # 执行闭运算 (先膨胀后腐蚀 -> 填补空隙)
        # iterations=1 通常足够，噪点多可尝试增大核而不是增加迭代次数
        h_enhanced = cv2.morphologyEx(binary_h, cv2.MORPH_CLOSE, h_kernel)
        v_enhanced = cv2.morphologyEx(binary_v, cv2.MORPH_CLOSE, v_kernel)

        # 5. (可选) 再次去除噪点 - 只有特定方向的线会被保留
        # 使用开运算去除细小的非方向性噪声
        h_enhanced = cv2.morphologyEx(h_enhanced, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 1)))
        v_enhanced = cv2.morphologyEx(v_enhanced, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 3)))

        print(f"方向增强优化完成 (Sobel+Morph):")
        print(f"  水平核宽度: {kernel_w}, 垂直核高度: {kernel_h}")
        print(f"  H增强范围: [{np.min(h_enhanced)}, {np.max(h_enhanced)}]")
        print(f"  V增强范围: [{np.min(v_enhanced)}, {np.max(v_enhanced)}]")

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

        # # 自适应直方图均衡化
        # clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        # img = clahe.apply(img)

        return img

    def normalize_and_smooth_projection(self, projection: np.ndarray) -> np.ndarray:
        """归一化和平滑投影数据"""
        if len(projection) == 0:
            return projection

        # === 新增：强制转换为 float32，防止 OpenCV 崩溃 ===
        projection = projection.astype(np.float32)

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
