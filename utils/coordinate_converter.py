# utils/coordinate_converter.py
"""坐标转换工具类，用于在图像坐标和画布坐标之间进行转换"""
from utils.imports import np, Tuple, List


class CoordinateConverter:
    """坐标转换工具类"""

    def __init__(self):
        self.scale_factor: float = 1.0
        self.offset_x: int = 0
        self.offset_y: int = 0

    def update_transform(self, scale_factor: float, offset_x: int, offset_y: int) -> None:
        """更新变换参数"""
        self.scale_factor = scale_factor
        self.offset_x = offset_x
        self.offset_y = offset_y

    def canvas_to_image(self, canvas_x: int, canvas_y: int) -> Tuple[float, float]:
        """将画布坐标转换为图像坐标"""
        img_x = (canvas_x - self.offset_x) / self.scale_factor
        img_y = (canvas_y - self.offset_y) / self.scale_factor
        return img_x, img_y

    def image_to_canvas(self, img_x: float, img_y: float) -> Tuple[int, int]:
        """将图像坐标转换为画布坐标"""
        canvas_x = int(img_x * self.scale_factor + self.offset_x)
        canvas_y = int(img_y * self.scale_factor + self.offset_y)
        return canvas_x, canvas_y

    def transform_points(self, points: np.ndarray, from_image: bool = True) -> np.ndarray:
        """批量转换点坐标"""
        if from_image:
            # 图像坐标到画布坐标
            transformed = points * self.scale_factor
            transformed[:, 0] += self.offset_x
            transformed[:, 1] += self.offset_y
        else:
            # 画布坐标到图像坐标
            transformed = points.copy()
            transformed[:, 0] -= self.offset_x
            transformed[:, 1] -= self.offset_y
            transformed /= self.scale_factor

        return transformed
