#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
诊断脚本 - 检查G1(ZMQ/TaskRBGSignal)和G2(UVC)数据流
用法: python3 diagnose.py <rtsp_url> <uvc_device>
"""

import sys
import time
import threading
from zmq_receiver import ZMQReceiver
from video_manager import VideoManager
from signal_processor import SignalProcessor
from roi_manager import ROIManager
import cv2

def diagnose():
    print("=" * 80)
    print("RGB信号可视化 - 诊断工具")
    print("=" * 80)
    
    if len(sys.argv) < 3:
        print("用法: python3 diagnose.py <rtsp_url> <uvc_device>")
        print("例如: python3 diagnose.py rtsp://192.168.88.10/image /dev/video0")
        sys.exit(1)
    
    rtsp_url = sys.argv[1]
    uvc_device = sys.argv[2]
    
    print(f"\n[配置]")
    print(f"  RTSP: {rtsp_url}")
    print(f"  UVC:  {uvc_device}")
    print()
    
    # 初始化模块
    print("[初始化模块]")
    signal_processor = SignalProcessor()
    roi_manager = ROIManager()
    video_manager = VideoManager(rtsp_url, uvc_device)
    zmq_receiver = ZMQReceiver()
    
    print("  ✓ SignalProcessor 已初始化")
    print("  ✓ ROIManager 已初始化")
    print("  ✓ VideoManager 已初始化")
    print("  ✓ ZMQReceiver 已初始化")
    print()
    
    # 启动线程进行诊断
    stop_flag = threading.Event()
    
    def zmq_monitor():
        print("[ZMQ监控] 等待TaskRBGSignal数据...")
        g1_count = 0
        last_time = time.time()
        
        while not stop_flag.is_set():
            msg = zmq_receiver.receive_message()
            if msg.get('success'):
                g1_count += 1
                signal_name = msg.get('name', 'UNKNOWN')
                ts = msg.get('ts', 0)
                val = msg.get('val', 0)
                signal_id = msg.get('signal_id', 0)
                
                # 根据signal_id解析patch和channel
                patch_id = signal_id // 10
                channel = signal_id % 10
                channel_name = ['R', 'G', 'B'][channel] if channel < 3 else '?'
                
                print(f"  [{g1_count}] Signal_ID={signal_id} (P{patch_id}-{channel_name}) | "
                      f"TS={int(ts)}ms | Val={val:.3f}")
                
                signal_processor.add_signal(signal_name, int(ts), val)
                
                if g1_count % 20 == 0:
                    print(f"  ... 已接收 {g1_count} 条 G1 信号数据")
            
            if time.time() - last_time > 10:
                print(f"  [10秒统计] G1总接收数: {g1_count}")
                if g1_count == 0:
                    print("  ⚠️  警告: 没有接收到任何G1数据！")
                    print("     请检查:")
                    print("     1. TaskRBGSignal服务是否在运行")
                    print("     2. ZMQ服务器地址/端口是否正确 (192.168.88.10:31679)")
                    print("     3. 网络连接是否正常")
                last_time = time.time()
    
    def uvc_monitor():
        print("[UVC监控] 等待视频帧...")
        frame_count = 0
        last_time = time.time()
        
        while not stop_flag.is_set():
            frame = video_manager.get_uvc_frame()
            if frame is not None:
                frame_count += 1
                h, w = frame.shape[:2]
                print(f"  [{frame_count}] 收到UVC帧 - 分辨率: {w}x{h}")
                
                if frame_count % 10 == 0:
                    print(f"  ... 已接收 {frame_count} 帧 UVC 视频")
            
            if time.time() - last_time > 10:
                print(f"  [10秒统计] UVC视频帧数: {frame_count}")
                if frame_count == 0:
                    print("  ⚠️  警告: 没有接收到任何UVC帧！")
                    print("     请检查:")
                    print("     1. UVC设备是否存在: ls -la /dev/video*")
                    print("     2. UVC设备是否被占用")
                    print("     3. 设备权限是否正确")
                last_time = time.time()
    
    def rtsp_monitor():
        print("[RTSP监控] 等待视频帧...")
        frame_count = 0
        last_time = time.time()
        
        while not stop_flag.is_set():
            frame = video_manager.get_rtsp_frame()
            if frame is not None:
                frame_count += 1
                h, w = frame.shape[:2]
                print(f"  [{frame_count}] 收到RTSP帧 - 分辨率: {w}x{h}")
                
                if frame_count % 10 == 0:
                    print(f"  ... 已接收 {frame_count} 帧 RTSP 视频")
            
            if time.time() - last_time > 10:
                print(f"  [10秒统计] RTSP视频帧数: {frame_count}")
                if frame_count == 0:
                    print("  ⚠️  警告: 没有接收到任何RTSP帧！")
                    print("     请检查:")
                    print("     1. RTSP服务器是否在线: rtsp://{rtsp_url}")
                    print("     2. 网络连接是否正常")
                    print("     3. RTSP URL是否正确")
                last_time = time.time()
    
    # 启动监控线程
    print("[启动监控线程]")
    t1 = threading.Thread(target=zmq_monitor, daemon=True)
    t2 = threading.Thread(target=uvc_monitor, daemon=True)
    t3 = threading.Thread(target=rtsp_monitor, daemon=True)
    
    t1.start()
    t2.start()
    t3.start()
    
    print("\n[运行诊断，按 Ctrl+C 停止]\n")
    
    try:
        # 每5秒输出一次汇总信息
        summary_tick = 0
        while True:
            time.sleep(1)
            summary_tick += 1
            
            if summary_tick % 15 == 0:
                g1_patches = signal_processor.get_patch_signals(group=1)
                g2_patches = signal_processor.get_patch_signals(group=2)
                
                print("\n" + "=" * 80)
                print(f"[汇总信息] 系统时间: {int(time.time() * 1000)} ms")
                print("=" * 80)
                print(f"G1 (ZMQ/TaskRBGSignal): {len(g1_patches)}/9 个Patch有数据")
                for patch_id, ts, vals in g1_patches:
                    if ts is not None and len(ts) > 0:
                        print(f"   Patch {patch_id}: {len(ts)} 条数据, 最新TS={int(max(ts)) if hasattr(ts, '__iter__') else int(ts)}ms")
                
                print(f"G2 (UVC ROI): {len(g2_patches)}/9 个Patch有数据")
                for patch_id, ts, vals in g2_patches:
                    if ts is not None and len(ts) > 0:
                        print(f"   Patch {patch_id}: {len(ts)} 条数据, 最新TS={int(max(ts)) if hasattr(ts, '__iter__') else int(ts)}ms")
                print()
    
    except KeyboardInterrupt:
        print("\n\n[停止诊断]")
        stop_flag.set()
        time.sleep(1)
        
        print("\n[最终诊断结果]")
        g1_patches = signal_processor.get_patch_signals(group=1)
        g2_patches = signal_processor.get_patch_signals(group=2)
        
        print(f"\nG1 (ZMQ/TaskRBGSignal): {len(g1_patches)}/9 个Patch")
        if len(g1_patches) == 0:
            print("  ⚠️  ERROR: G1数据完全缺失！")
            print("     建议:")
            print("     1. 检查TaskRBGSignal服务进程是否运行")
            print("     2. 检查网络连接: ping 192.168.88.10")
            print("     3. 检查ZMQ端口可达性: telnet 192.168.88.10 31679")
            print("     4. 检查TaskRBGSignal日志输出")
        else:
            print(f"  ✓ G1数据接收正常，{len(g1_patches)}/9个Patch已获取数据")
        
        print(f"\nG2 (UVC ROI): {len(g2_patches)}/9 个Patch")
        if len(g2_patches) == 0:
            print("  ⚠️  WARNING: G2数据完全缺失或UVC ROI未配置")
            print("     建议:")
            print("     1. 检查UVC设备: ls -la /dev/video*")
            print("     2. 在UI中配置UVC ROI范围")
            print("     3. 检查视频权限")
        else:
            print(f"  ✓ G2数据接收正常，{len(g2_patches)}/9个Patch已获取数据")
        
        print("\n如果问题仍未解决，请运行以下检查:")
        print("  # 检查ZMQ连接")
        print("  python3 -c \"import zmq_receiver; z = zmq_receiver.ZMQReceiver(); print(z.receive_message())\"")
        print("\n  # 检查UVC设备")
        print("  python3 -c \"import cv2; cap = cv2.VideoCapture('/dev/video0'); print('Opened:', cap.isOpened())\"")
        print("\n  # 检查RTSP连接")
        print("  ffmpeg -rtsp_transport tcp -i rtsp://192.168.88.10/image -f null -")
        print()

if __name__ == '__main__':
    diagnose()
