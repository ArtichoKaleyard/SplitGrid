# utils/file_manager.py
"""文件管理器模块，用于处理数据集和标注文件的加载与保存"""

import os
import json
import shutil
from datetime import datetime
from typing import Optional, Dict, Any, List
import cv2
import numpy as np
from typing import Optional, Dict, Any, List

class FileManager:
    """文件管理器"""

    def __init__(self):
        self.dataset_path: str = ""
        self.label_path: str = ""
        self.backup_folder: str = ""

    def set_dataset_path(self, path: str) -> List[str]:
        """设置数据集路径并返回图像文件列表"""
        self.dataset_path = path
        if os.path.exists(path):
            image_files = sorted([f for f in os.listdir(path)
                                  if f.lower().endswith(('.png', '.jpg', '.jpeg'))])
            return image_files
        return []

    def set_label_path(self, path: str) -> bool:
        """设置标注路径并创建备份文件夹"""
        self.label_path = path
        if os.path.exists(path):
            self.backup_folder = os.path.join(path, "backups")
            if not os.path.exists(self.backup_folder):
                os.makedirs(self.backup_folder)
            return True
        return False

    def load_image(self, filename: str) -> Optional[np.ndarray]:
        """
        加载图像 - 纯 OpenCV/Numpy 实现
        解决中文路径问题，避免 PIL 与 PyQt6 的底层 DLL 冲突导致的闪退
        """
        if not self.dataset_path:
            return None

        image_path = os.path.join(self.dataset_path, filename)
        try:
            # 1. 使用 numpy 读取文件流（绕过 OpenCV 无法读取中文路径的限制）
            #    注意：对于大文件，这比 PIL 更快且更节省内存，因为它直接读入二进制
            stream = np.fromfile(image_path, dtype=np.uint8)

            # 2. 检查读取是否成功
            if stream is None or stream.size == 0:
                print(f"文件读取为空: {filename}")
                return None

            # 3. 使用 OpenCV 解码（直接在 C++ 层解码，不经过 Python 层的 PIL 转换）
            #    IMREAD_COLOR: 忽略 Alpha 通道，强制转为 BGR，这对波形分析更安全
            #    IMREAD_UNCHANGED: 如果你需要保留透明通道，改用这个
            image = cv2.imdecode(stream, cv2.IMREAD_COLOR)

            if image is None:
                print(f"解码失败: {filename} (可能文件已损坏)")
                return None

            return image

        except Exception as e:
            # 这样可以捕获 Python 层的错误，而不是让进程直接崩掉
            print(f"加载图像时发生异常: {e}")
            return None

    def load_labels(self, filename: str) -> Optional[Dict[str, Any]]:
        """加载标注文件"""
        if not self.label_path:
            return None

        base_name = os.path.splitext(filename)[0]
        label_file = os.path.join(self.label_path, f"{base_name}.json")

        if os.path.exists(label_file):
            try:
                with open(label_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"标注加载错误: {str(e)}")
                return None
        return None

    def save_labels(self, filename: str, labels: Dict[str, Any]) -> bool:
        """保存标注文件"""
        if not self.label_path:
            return False

        base_name = os.path.splitext(filename)[0]
        label_file = os.path.join(self.label_path, f"{base_name}.json")

        # 备份原文件
        if os.path.exists(label_file):
            timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
            backup_file = os.path.join(self.backup_folder, f"{base_name}_{timestamp}.json")
            shutil.copy2(label_file, backup_file)

        # 保存更新后的文件
        try:
            with open(label_file, 'w', encoding='utf-8') as f:
                json.dump(labels, f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            print(f"保存文件错误: {str(e)}")
            return False
