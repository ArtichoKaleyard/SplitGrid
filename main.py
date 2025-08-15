# main.py
import os
import sys
import tkinter as tk
import argparse
from utils.font_config import configure_matplotlib_fonts
from ui.main_window import MainWindow


def main():
    # 启动时配置字体
    configure_matplotlib_fonts()

    # 解析命令行参数
    parser = argparse.ArgumentParser(description='阵列分割标注工具')
    parser.add_argument('--debug', action='store_true', help='启用调试模式，自动显示波形分析图')
    args = parser.parse_args()

    root = tk.Tk()
    app = MainWindow(root, debug_mode=args.debug)

    # **修复：在debug模式下自动显示调试窗口**
    if args.debug:
        # 延迟显示调试窗口，确保主窗口已经完全初始化
        root.after(1000, lambda: app._auto_show_debug_window())
        print("调试模式已启用，调试窗口将自动显示")

    root.mainloop()


if __name__ == "__main__":
    main()
