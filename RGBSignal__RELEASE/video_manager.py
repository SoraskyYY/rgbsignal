# -*- coding: utf-8 -*-
"""
视频管理模块
处理RTSP和UVC流的获取
"""

import cv2
import threading
import numpy as np
from collections import deque
import time
import platform


class VideoManager:
    def __init__(self, rtsp_url, uvc_device):
        """
        初始化视频管理器
        
        Args:
            rtsp_url: RTSP流URL
            uvc_device: UVC设备路径，如 /dev/video0
        """
        self.rtsp_url = rtsp_url
        self.uvc_device = uvc_device
        
        # RTSP捕获
        self.rtsp_cap = None
        self.rtsp_frame = None
        self.rtsp_lock = threading.Lock()
        
        # UVC捕获
        self.uvc_cap = None
        self.uvc_frame = None
        self.uvc_lock = threading.Lock()
        self.uvc_frame_queue = deque(maxlen=2)  # 保持最新2帧
        
        self._init_rtsp()
        self._init_uvc()
    
    def _init_rtsp(self):
        """初始化RTSP流"""
        try:
            print(f"连接RTSP流: {self.rtsp_url}")
            self.rtsp_cap = cv2.VideoCapture(self.rtsp_url)
            
            # 设置缓冲区大小为1，减少延迟
            self.rtsp_cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            
            if self.rtsp_cap.isOpened():
                print("RTSP连接成功")
                self.rtsp_width = int(self.rtsp_cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                self.rtsp_height = int(self.rtsp_cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                self.rtsp_fps = self.rtsp_cap.get(cv2.CAP_PROP_FPS)
                print(f"RTSP分辨率: {self.rtsp_width}x{self.rtsp_height}, FPS: {self.rtsp_fps}")
                
                # 启动RTSP读取线程
                rtsp_thread = threading.Thread(target=self._rtsp_read_loop, daemon=True)
                rtsp_thread.start()
            else:
                print(f"RTSP连接失败: {self.rtsp_url}")
        except Exception as e:
            print(f"RTSP初始化错误: {e}")
    
    def _parse_uvc_source(self):
        """解析UVC输入，兼容Linux/Windows常见写法"""
        src = self.uvc_device
        if isinstance(src, str):
            s = src.strip()
            if s.startswith("v4l2://"):
                s = s[len("v4l2://"):]
            if s.startswith("/dev/video"):
                return s
            if s.isdigit():
                return int(s)
            return s
        return src

    def _open_capture_with_fallback(self, source, preferred_backends):
        """按后端优先级尝试打开摄像头"""
        for backend in preferred_backends:
            try:
                cap = cv2.VideoCapture(source, backend)
            except TypeError:
                cap = cv2.VideoCapture(source)
            if cap is not None and cap.isOpened():
                return cap
            if cap is not None:
                cap.release()

        cap = cv2.VideoCapture(source)
        if cap is not None and cap.isOpened():
            return cap
        if cap is not None:
            cap.release()
        return None

    def _init_uvc(self):
        """初始化UVC摄像头"""
        try:
            parsed_source = self._parse_uvc_source()
            os_name = platform.system().lower()
            print(f"连接UVC设备: {self.uvc_device} -> {parsed_source}")

            if "windows" in os_name:
                preferred_backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF]
            else:
                preferred_backends = [cv2.CAP_V4L2]

            self.uvc_cap = self._open_capture_with_fallback(parsed_source, preferred_backends)

            if self.uvc_cap is None:
                print(f"UVC连接失败: {self.uvc_device}")
                return
            
            # 设置YUYV格式和30fps
            self.uvc_cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.uvc_cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self.uvc_cap.set(cv2.CAP_PROP_FPS, 30)
            # 尽量申请YUYV，是否生效取决于驱动与设备
            self.uvc_cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc('Y', 'U', 'Y', 'V'))
            
            if self.uvc_cap.isOpened():
                print("UVC连接成功")
                self.uvc_width = int(self.uvc_cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                self.uvc_height = int(self.uvc_cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                self.uvc_fps = self.uvc_cap.get(cv2.CAP_PROP_FPS)
                print(f"UVC分辨率: {self.uvc_width}x{self.uvc_height}, FPS: {self.uvc_fps}")
                
                # 启动UVC读取线程
                uvc_thread = threading.Thread(target=self._uvc_read_loop, daemon=True)
                uvc_thread.start()
            else:
                print(f"UVC连接失败: {self.uvc_device}")
        except Exception as e:
            print(f"UVC初始化错误: {e}")
    
    def _rtsp_read_loop(self):
        """RTSP帧读取循环"""
        while True:
            try:
                if self.rtsp_cap is None or not self.rtsp_cap.isOpened():
                    break
                
                ret, frame = self.rtsp_cap.read()
                if ret:
                    with self.rtsp_lock:
                        self.rtsp_frame = frame
                else:
                    print("RTSP读取失败，尝试重连...")
                    time.sleep(1)
            except Exception as e:
                print(f"RTSP读取错误: {e}")
                time.sleep(1)
    
    def _uvc_read_loop(self):
        """UVC帧读取循环"""
        while True:
            try:
                if self.uvc_cap is None or not self.uvc_cap.isOpened():
                    break
                
                ret, frame = self.uvc_cap.read()
                if ret:
                    # 检查是否需要转换YUYV格式
                    # OpenCV通常以NV12或其他格式读取，这里假设已经是BGR或需要转换
                    if len(frame.shape) == 3 and frame.shape[2] == 3:
                        # 已经是BGR格式，直接使用
                        pass
                    elif len(frame.shape) == 2:
                        # 灰度图，转换为BGR
                        frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
                    
                    with self.uvc_lock:
                        self.uvc_frame = frame
                        self.uvc_frame_queue.append(frame.copy())
                else:
                    print("UVC读取失败，稍等后重试")
                    time.sleep(0.1)
            except Exception as e:
                print(f"UVC读取错误: {e}")
                time.sleep(0.1)
    
    def get_rtsp_frame(self):
        """获取最新的RTSP帧"""
        with self.rtsp_lock:
            if self.rtsp_frame is not None:
                return self.rtsp_frame.copy()
        return None
    
    def get_uvc_frame(self):
        """获取最新的UVC帧"""
        with self.uvc_lock:
            if self.uvc_frame is not None:
                return self.uvc_frame.copy()
        return None
    
    def get_uvc_frame_shape(self):
        """获取UVC帧的形状"""
        with self.uvc_lock:
            if self.uvc_frame is not None:
                return self.uvc_frame.shape
        return None
    
    def close(self):
        """关闭所有视频流"""
        if self.rtsp_cap is not None:
            self.rtsp_cap.release()
        if self.uvc_cap is not None:
            self.uvc_cap.release()
        print("视频流已关闭")
