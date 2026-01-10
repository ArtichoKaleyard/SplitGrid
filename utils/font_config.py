# utils/font_config.py
import matplotlib
from matplotlib import font_manager
import platform
import os


def configure_matplotlib_fonts():
    """配置matplotlib支持中文显示"""
    # 检测操作系统类型并设置合适的中文字体
    system = platform.system()
    if system == 'Windows':
        font_list = ['Microsoft YaHei', 'SimHei']
    elif system == 'Darwin':  # macOS
        font_list = ['PingFang SC', 'STHeiti']
    else:  # Linux等其他系统
        font_list = ['WenQuanYi Micro Hei', 'Droid Sans Fallback']

    # 尝试设置字体
    font_found = False
    for font_name in font_list:
        try:
            # 检查字体是否可用
            font_path = font_manager.findfont(font_manager.FontProperties(family=font_name))
            if os.path.exists(font_path):
                matplotlib.rcParams['font.family'] = font_name
                matplotlib.rcParams['axes.unicode_minus'] = False  # 解决负号显示问题
                print(f"已设置matplotlib字体: {font_name}")
                font_found = True
                break
        except Exception as e:
            print(f"尝试设置字体 {font_name} 失败: {e}")

    if not font_found:
        print("警告: 未找到合适的中文字体，可能导致中文显示异常")
