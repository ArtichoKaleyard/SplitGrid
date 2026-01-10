# data/label_manager.py
import os
import json
import shutil
from datetime import datetime
from typing import Optional, Dict, Any
from pathlib import Path


class LabelManager:
    """标注文件管理器"""

    def __init__(self):
        self.label_path: str = ""
        self.backup_folder: str = ""

    def set_label_path(self, path: str) -> bool:
        """
        设置标注路径并创建备份文件夹

        Args:
            path: 标注文件目录路径

        Returns:
            是否成功设置
        """
        if not os.path.exists(path):
            return False

        self.label_path = path
        self.backup_folder = os.path.join(path, "backups")

        # 创建备份文件夹
        Path(self.backup_folder).mkdir(parents=True, exist_ok=True)

        return True

    def load_labels(self, filename: str) -> Optional[Dict[str, Any]]:
        """
        加载标注文件

        Args:
            filename: 图像文件名（不含路径）

        Returns:
            标注数据字典，失败则返回 None
        """
        if not self.label_path:
            return None

        base_name = Path(filename).stem
        label_file = os.path.join(self.label_path, f"{base_name}.json")

        if not os.path.exists(label_file):
            return None

        try:
            with open(label_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"标注加载错误: {str(e)}")
            return None

    def save_labels(self, filename: str, labels: Dict[str, Any],
                    backup: bool = True) -> bool:
        """
        保存标注文件

        Args:
            filename: 图像文件名（不含路径）
            labels: 标注数据字典
            backup: 是否备份原文件

        Returns:
            是否成功保存
        """
        if not self.label_path:
            return False

        base_name = Path(filename).stem
        label_file = os.path.join(self.label_path, f"{base_name}.json")

        # 备份原文件
        if backup and os.path.exists(label_file):
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_file = os.path.join(
                self.backup_folder,
                f"{base_name}_{timestamp}.json"
            )
            try:
                shutil.copy2(label_file, backup_file)
            except Exception as e:
                print(f"备份文件错误: {str(e)}")

        # 保存新文件
        try:
            with open(label_file, 'w', encoding='utf-8') as f:
                json.dump(labels, f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            print(f"保存文件错误: {str(e)}")
            return False

    def list_backups(self, filename: str) -> list:
        """
        列出指定文件的所有备份

        Args:
            filename: 图像文件名

        Returns:
            备份文件路径列表（按时间倒序）
        """
        if not self.backup_folder:
            return []

        base_name = Path(filename).stem
        pattern = f"{base_name}_*.json"

        backup_files = list(Path(self.backup_folder).glob(pattern))
        # 按修改时间倒序排序
        backup_files.sort(key=lambda x: x.stat().st_mtime, reverse=True)

        return [str(f) for f in backup_files]
