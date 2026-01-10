# core/batch_splitter.py
"""
# batch_splitter.py
批量分割管理器 - 支持并行分析和投票
"""
import numpy as np
import cv2
from typing import List, Dict, Any, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
from collections import Counter


class BatchSplitter:
    """批量分割管理器 - 支持并行分析和投票"""

    def __init__(self, wave_analyzer, polygon_splitter):
        self.wave_analyzer = wave_analyzer
        self.polygon_splitter = polygon_splitter
        self.lock = threading.Lock()

        # core/batch_splitter.py
    def parallel_analyze(self,
                        image: np.ndarray,
                        polygons: List[Dict[str, Any]],
                        contrast_factor: float,
                        min_blocks: int,
                        max_blocks: int,
                        sensitivity_h: float,
                        sensitivity_v: float,
                        border_margin: int,
                        split_mode: str,
                        enable_directional_enhancement: bool,
                        use_equal_spacing_prior: bool,
                        force_invert: bool,
                        max_workers: int = 4) -> Tuple[Dict[str, int], List[Dict[str, Any]]]:
        """
        并行分析多个区块，投票决定统一参数

        Returns:
            voted_params: {'rows': int, 'cols': int} 投票后的统一参数
            analysis_results: 每个区块的详细分析结果
        """
        analysis_results = []

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # 提交所有任务
            future_to_idx = {}
            for idx, polygon in enumerate(polygons):
                future = executor.submit(
                    self._analyze_single_polygon,
                    image, polygon, idx,
                    contrast_factor, min_blocks, max_blocks,
                    sensitivity_h, sensitivity_v, border_margin,
                    split_mode, enable_directional_enhancement,
                    use_equal_spacing_prior, force_invert
                )
                future_to_idx[future] = idx

            # 收集结果
            for future in as_completed(future_to_idx):
                idx = future_to_idx[future]
                try:
                    result = future.result()
                    with self.lock:
                        analysis_results.append(result)
                except Exception as e:
                    print(f"区块 {idx} 分析失败: {str(e)}")
                    # 添加失败标记
                    analysis_results.append({
                        'index': idx,
                        'success': False,
                        'error': str(e)
                    })

        # 按索引排序
        analysis_results.sort(key=lambda x: x['index'])

        # 投票决定统一参数
        voted_params = self._vote_params(analysis_results)

        return voted_params, analysis_results

    def batch_split_with_uniform_params(self,
                                       polygons_data: List[Dict[str, Any]],
                                       rows: int,
                                       cols: int,
                                       gap: float,
                                       split_mode: str) -> List[List[Dict[str, Any]]]:
        """
        使用统一参数批量分割（均匀分割模式）
        注意：智能模式下也使用统一参数，但wave_data为None
        """
        results = []

        for polygon in polygons_data:
            try:
                # 智能模式下传None，会退化为均匀分割
                split_result = self.polygon_splitter.split_polygon(
                    polygon, rows, cols, gap, split_mode, wave_data=None
                )
                results.append(split_result)
            except Exception as e:
                print(f"分割失败: {str(e)}")
                results.append([])

        return results


    def _analyze_single_polygon(self,
                                image: np.ndarray,
                                polygon: Dict[str, Any],
                                index: int,
                                contrast_factor: float,
                                min_blocks: int,
                                max_blocks: int,
                                sensitivity_h: float,
                                sensitivity_v: float,
                                border_margin: int,
                                split_mode: str,
                                enable_directional_enhancement: bool,
                                use_equal_spacing_prior: bool,
                                force_invert: bool) -> Dict[str, Any]:
        """分析单个多边形"""
        try:
            points = np.array(polygon["points"], dtype=np.int32)

            # 创建掩码
            mask = np.zeros(image.shape[:2], dtype=np.uint8)
            cv2.fillPoly(mask, [points], 255)

            # 提取图像
            masked_image = cv2.bitwise_and(image, image, mask=mask)
            gray = cv2.cvtColor(masked_image, cv2.COLOR_BGR2GRAY)

            # 推荐参数
            rows, cols, wave_data = self.wave_analyzer.analyze_with_perspective_correction(
                gray, points,
                contrast_factor=contrast_factor,
                min_blocks=min_blocks,
                max_blocks=max_blocks,
                sensitivity_h=sensitivity_h,
                sensitivity_v=sensitivity_v,
                border_margin=border_margin,
                split_mode=split_mode,
                enable_directional_enhancement=enable_directional_enhancement,
                use_equal_spacing_prior=use_equal_spacing_prior,
                force_invert=force_invert
            )

            return {
                'index': index,
                'success': True,
                'rows': rows,
                'cols': cols,
                'wave_data': wave_data,
                'confidence': self._calculate_confidence(wave_data)
            }

        except Exception as e:
            return {
                'index': index,
                'success': False,
                'error': str(e)
            }

    def _calculate_confidence(self, wave_data: Optional[Dict]) -> float:
        """计算分析结果的置信度（0-1）"""
        if not wave_data:
            return 0.0

        confidence = 1.0

        # 根据波峰数量调整
        h_peaks = len(wave_data.get('h_split_lines', []))
        v_peaks = len(wave_data.get('v_split_lines', []))

        # 波峰数量在合理范围内加分
        if 2 <= h_peaks <= 20 and 2 <= v_peaks <= 20:
            confidence *= 1.0
        else:
            confidence *= 0.8

        # 根据间距一致性调整
        h_lines = wave_data.get('h_split_lines', [])
        v_lines = wave_data.get('v_split_lines', [])

        if len(h_lines) > 1:
            h_gaps = [h_lines[i + 1] - h_lines[i] for i in range(len(h_lines) - 1)]
            h_cv = np.std(h_gaps) / np.mean(h_gaps) if np.mean(h_gaps) > 0 else 1.0
            confidence *= max(0.5, 1.0 - h_cv)

        if len(v_lines) > 1:
            v_gaps = [v_lines[i + 1] - v_lines[i] for i in range(len(v_lines) - 1)]
            v_cv = np.std(v_gaps) / np.mean(v_gaps) if np.mean(v_gaps) > 0 else 1.0
            confidence *= max(0.5, 1.0 - v_cv)

        return min(1.0, confidence)

    def _vote_params(self, results: List[Dict[str, Any]]) -> Dict[str, int | Dict[str, Any]]:
        """投票决定最一致的参数"""
        successful_results = [r for r in results if r.get('success', False)]

        if not successful_results:
            return {'rows': 2, 'cols': 2}

        # 加权投票（根据置信度）
        rows_votes = []
        cols_votes = []

        for result in successful_results:
            confidence = result.get('confidence', 0.5)
            weight = max(1, int(confidence * 10))  # 转换为权重（1-10）

            rows_votes.extend([result['rows']] * weight)
            cols_votes.extend([result['cols']] * weight)

        # 统计众数
        rows_counter = Counter(rows_votes)
        cols_counter = Counter(cols_votes)

        voted_rows = rows_counter.most_common(1)[0][0]
        voted_cols = cols_counter.most_common(1)[0][0]

        return {
            'rows': voted_rows,
            'cols': voted_cols,
            'vote_info': {
                'rows_distribution': dict(rows_counter),
                'cols_distribution': dict(cols_counter),
                'total_votes': len(successful_results)
            }
        }

    def batch_split_polygons(self,
                             polygons_data: List[Dict[str, Any]],
                             rows: int,
                             cols: int,
                             gap: float,
                             split_mode: str,
                             wave_data_list: List[Optional[Dict]]) -> List[List[Dict[str, Any]]]:
        """批量分割多个多边形"""
        results = []

        for polygon, wave_data in zip(polygons_data, wave_data_list):
            try:
                split_result = self.polygon_splitter.split_polygon(
                    polygon, rows, cols, gap, split_mode, wave_data
                )
                results.append(split_result)
            except Exception as e:
                print(f"分割失败: {str(e)}")
                results.append([])

        return results
