# utils/file_manager.py
"""文件管理器模块，用于处理数据集和标注文件的加载与保存"""

import os
import json
import shutil
from datetime import datetime
from typing import Optional, Dict, Any, List
from PIL import Image
import cv2
import numpy as np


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
        """加载图像文件"""
        if not self.dataset_path:
            return None

        image_path = os.path.join(self.dataset_path, filename)
        try:
            # 使用PIL读取图片，避免中文路径问题
            pil_image = Image.open(image_path)
            # 转换为OpenCV格式
            return cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)
        except Exception as e:
            print(f"图像加载错误: {str(e)}")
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
