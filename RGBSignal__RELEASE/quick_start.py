#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RGB信号可视化工具 - 快速启动脚本
"""

import sys
import os

# 确保脚本能够找到当前目录中的模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 导入主程序
from main import RGBSignalVisualization


def main():
    """快速启动示例"""
    
    # 配置参数
    RTSP_URL = "rtsp://192.168.88.10/image"
    UVC_DEVICE = "/dev/video0"
    
    print("=" * 60)
    print("RGB信号可视化工具")
    print("=" * 60)
    print(f"RTSP URL: {RTSP_URL}")
    print(f"UVC 设备: {UVC_DEVICE}")
    print("-" * 60)
    print("正在启动...")
    print()
    
    # 创建并启动可视化工具
    try:
        viz = RGBSignalVisualization(RTSP_URL, UVC_DEVICE)
        viz.start()
    except KeyboardInterrupt:
        print("\n")
        print("用户中断")
        viz.shutdown()
    except Exception as e:
        print(f"错误: {e}")
        viz.shutdown()
        import traceback
        traceback.print_exc()
        return 1
    
    return 0


if __name__ == '__main__':
    sys.exit(main())
