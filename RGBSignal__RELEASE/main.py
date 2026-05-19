#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RGB Signal Visualization Tool
显示RTSP、UVC流和信号数据的实时可视化界面
"""

# opencv-python 会把自带的旧版 Qt 插件路径注入环境变量，
# 必须在导入 cv2 和 Qt 之前清掉，否则 Qt 平台插件加载失败并崩溃。
import os
os.environ.pop("QT_QPA_PLATFORM_PLUGIN_PATH", None)
os.environ.pop("QT_PLUGIN_PATH", None)

import argparse
import csv
import json
import threading
import time
from datetime import datetime

from zmq_receiver import ZMQReceiver
from video_manager import VideoManager
from signal_processor import SignalProcessor
from roi_manager import ROIManager
from http_server import HTTPServer
from visualizer import Visualizer


class RGBSignalVisualization:
    def __init__(self, rtsp_url, uvc_device, csv_path=None, csv_rate_hz=30.0):
        """初始化可视化工具"""
        self.rtsp_url = rtsp_url
        self.uvc_device = uvc_device
        self.csv_rate_hz = max(1.0, float(csv_rate_hz))
        
        # 初始化各个模块
        self.zmq_receiver = ZMQReceiver(host="192.168.88.10", port=31679)
        self.video_manager = VideoManager(rtsp_url, uvc_device)
        self.signal_processor = SignalProcessor(history_seconds=60, normalization_seconds=30)
        self.roi_manager = ROIManager()
        self.http_server = HTTPServer(port=27739, roi_callback=self.roi_manager.set_roi)
        self.visualizer = Visualizer(
            self.video_manager,
            self.signal_processor,
            self.roi_manager
        )
        self.visualizer.set_shutdown_callback(self.shutdown)
        
        # 控制标志
        self.running = True
        self.offset_ms = 0  # 信号组1偏移量（毫秒）
        
        # 数据缓冲
        self.signal_data_lock = threading.Lock()

        # CSV记录器
        default_csv_name = f"rgb_channels_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        self.csv_path = csv_path or os.path.join(os.getcwd(), default_csv_name)
        self.csv_file = None
        self.csv_writer = None
        self._csv_write_count = 0

    def _init_csv_logger(self):
        self.csv_file = open(self.csv_path, 'w', newline='', encoding='utf-8')
        fieldnames = [
            'time_sec',
            'g1_r', 'g1_g', 'g1_b',
            'g2_r', 'g2_g', 'g2_b',
        ]
        self.csv_writer = csv.DictWriter(self.csv_file, fieldnames=fieldnames)
        self.csv_writer.writeheader()
        self.csv_file.flush()
        print(f"CSV记录已开启: {self.csv_path}")

    def _csv_log_loop(self):
        interval = 1.0 / self.csv_rate_hz
        while self.running:
            try:
                snapshot = self.signal_processor.get_channel_snapshot(normalized=False)
                if snapshot.get('has_data') and self.csv_writer is not None:
                    row = {
                        'time_sec': f"{snapshot['time_sec']:.6f}",
                        'g1_r': '' if snapshot['g1_r'] is None else f"{snapshot['g1_r']:.6f}",
                        'g1_g': '' if snapshot['g1_g'] is None else f"{snapshot['g1_g']:.6f}",
                        'g1_b': '' if snapshot['g1_b'] is None else f"{snapshot['g1_b']:.6f}",
                        'g2_r': '' if snapshot['g2_r'] is None else f"{snapshot['g2_r']:.6f}",
                        'g2_g': '' if snapshot['g2_g'] is None else f"{snapshot['g2_g']:.6f}",
                        'g2_b': '' if snapshot['g2_b'] is None else f"{snapshot['g2_b']:.6f}",
                    }
                    self.csv_writer.writerow(row)
                    self._csv_write_count += 1
                    if self._csv_write_count % int(self.csv_rate_hz) == 0:
                        self.csv_file.flush()
            except Exception as e:
                print(f"CSV记录错误: {e}")
            time.sleep(interval)
        
    def start(self):
        """启动所有线程"""
        print("启动RGB信号可视化工具...")
        self._init_csv_logger()
        
        # 启动ZMQ接收线程
        zmq_thread = threading.Thread(target=self._zmq_receive_loop, daemon=True)
        zmq_thread.start()
        
        # 启动UVC处理线程
        uvc_thread = threading.Thread(target=self._uvc_process_loop, daemon=True)
        uvc_thread.start()

        # 启动RTSP处理线程（用于G1数据源RTSP模式）
        rtsp_thread = threading.Thread(target=self._rtsp_process_loop, daemon=True)
        rtsp_thread.start()

        # 启动CSV记录线程
        csv_thread = threading.Thread(target=self._csv_log_loop, daemon=True)
        csv_thread.start()
        
        # 启动HTTP服务器（在新线程中）
        self.http_server.start_in_thread()
        
        # 启动可视化界面
        self.visualizer.start(self.offset_ms)
        
    def _zmq_receive_loop(self):
        """ZMQ数据接收循环"""
        print("ZMQ接收线程启动...")
        while self.running:
            try:
                # G1数据源为RTSP时暂停ZMQ接收
                if self.signal_processor.get_g1_data_source() != 'zmq':
                    time.sleep(0.05)
                    continue

                data = self.zmq_receiver.receive_message()
                if data and data.get('success'):
                    with self.signal_data_lock:
                        self.signal_processor.add_signal(
                            data['name'],
                            data['ts'],
                            data['val'],
                            signal_id=data.get('signal_id')
                        )
            except Exception as e:
                print(f"ZMQ接收错误: {e}")
                time.sleep(0.1)
    
    def _uvc_process_loop(self):
        """UVC视频处理循环"""
        print("UVC处理线程启动...")
        while self.running:
            try:
                frame = self.video_manager.get_uvc_frame()
                if frame is not None:
                    roi = self.roi_manager.get_uvc_roi()
                    if roi is not None:
                        # 处理ROI中的信号
                        signals = self.signal_processor.process_uvc_frame(frame, roi)
            except Exception as e:
                print(f"UVC处理错误: {e}")
                time.sleep(0.01)
    
    def _rtsp_process_loop(self):
        """RTSP视频处理循环（用于G1数据源RTSP模式）"""
        print("RTSP处理线程启动...")
        while self.running:
            try:
                # 只在G1数据源为RTSP时处理
                if self.signal_processor.get_g1_data_source() == 'rtsp':
                    frame = self.video_manager.get_rtsp_frame()
                    if frame is not None:
                        roi = self.roi_manager.get_rtsp_roi()
                        if roi is not None:
                            # 处理RTSP ROI中的信号作为G1
                            signals = self.signal_processor.process_rtsp_frame_for_group1(frame, roi)
            except Exception as e:
                print(f"RTSP处理错误: {e}")
                time.sleep(0.01)
    
    def set_offset(self, offset_ms):
        """设置信号组1的时间偏移"""
        self.offset_ms = offset_ms
        if hasattr(self, 'visualizer'):
            self.visualizer.set_offset(offset_ms)
    
    def shutdown(self):
        """关闭所有资源"""
        if not self.running:
            return

        print("关闭资源...")
        self.running = False
        self.video_manager.close()
        self.http_server.stop()
        self.zmq_receiver.close()
        if self.csv_file is not None:
            self.csv_file.flush()
            self.csv_file.close()
            self.csv_file = None
            print(f"CSV记录已保存: {self.csv_path}")


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='RGB Signal Visualization Tool')
    parser.add_argument('rtsp_url', nargs='?', default=None, help='RTSP stream URL, e.g., rtsp://192.168.88.10/image')
    parser.add_argument('uvc_device', nargs='?', default=None, help='UVC source, e.g., /dev/video0 (Linux) or 0 (Windows)')
    parser.add_argument('--csv-path', default=None, help='CSV输出路径，默认保存在当前目录')
    parser.add_argument('--csv-rate', type=float, default=30.0, help='CSV记录频率(Hz)，默认30')
    parser.add_argument('--config', default='config.json', help='配置文件路径（默认: config.json）')
    
    args = parser.parse_args()
    
    rtsp_url = args.rtsp_url
    uvc_device = args.uvc_device

    # 允许无命令行参数启动：自动从 config.json 读取 rtsp.url / uvc.device
    if rtsp_url is None or uvc_device is None:
        try:
            with open(args.config, 'r', encoding='utf-8') as f:
                cfg = json.load(f)
            rtsp_url = cfg.get('rtsp', {}).get('url')
            uvc_device = cfg.get('uvc', {}).get('device')
        except Exception as e:
            parser.error(
                f"未提供 rtsp_url/uvc_device，且读取配置文件失败: {e}。"
                f"请传入参数，或在当前目录提供 {args.config}。"
            )

    if rtsp_url is None or uvc_device is None:
        parser.error('配置文件缺少 rtsp.url 或 uvc.device，请检查 config.json。')

    # 将数字字符串设备索引转换为 int（兼容 Windows 0/1 等）
    if isinstance(uvc_device, str) and uvc_device.isdigit():
        uvc_device = int(uvc_device)

    # 创建可视化工具实例
    viz = RGBSignalVisualization(rtsp_url, uvc_device, csv_path=args.csv_path, csv_rate_hz=args.csv_rate)
    
    try:
        viz.start()
    except KeyboardInterrupt:
        print("\n收到中断信号")
        viz.shutdown()
    except Exception as e:
        print(f"错误: {e}")
        viz.shutdown()
        import traceback
        traceback.print_exc()


if __name__ == '__main__':
    main()
