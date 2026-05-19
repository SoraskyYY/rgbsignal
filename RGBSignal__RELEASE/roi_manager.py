# -*- coding: utf-8 -*-
"""
ROI管理模块
处理ROI的交互选择和管理
"""

import threading
import cv2
import numpy as np


class ROIManager:
    def __init__(self, default_roi=None):
        """
        初始化ROI管理器
        
        Args:
            default_roi: 默认ROI坐标 (x1, y1, x2, y2) 4元组，归一化坐标
        """
        self.roi_lock = threading.Lock()
        
        # 默认ROI（用于旧接口兼容）
        if default_roi is None:
            self.current_roi = (0.4, 0.4, 0.6, 0.6)  # 默认中心区域
        else:
            self.current_roi = default_roi
        
        # RTSP独立ROI
        self.rtsp_roi = (0.4, 0.4, 0.6, 0.6)
        
        # UVC独立ROI
        self.uvc_roi = (0.4, 0.4, 0.6, 0.6)
        
        # UVC ROI选择状态
        self.uvc_roi_selecting = False
        self.uvc_roi_points = []
        
        # RTSP ROI选择状态
        self.rtsp_roi_selecting = False
        self.rtsp_roi_points = []
    
    def set_roi(self, xmin, ymin, xmax, ymax):
        """
        设置ROI（通常来自HTTP POST请求）
        
        Args:
            xmin, ymin, xmax, ymax: 归一化坐标 [0, 1]
        """
        if self._is_valid_roi(xmin, ymin, xmax, ymax):
            with self.roi_lock:
                self.current_roi = (xmin, ymin, xmax, ymax)
                # 兼容旧逻辑：外部HTTP设置时同步到RTSP ROI
                self.rtsp_roi = (xmin, ymin, xmax, ymax)
                print(f"ROI已更新: ({xmin}, {ymin}, {xmax}, {ymax})")
                return True
        return False
    
    def get_roi(self):
        """获取当前ROI"""
        with self.roi_lock:
            return self.current_roi
    
    def get_rtsp_roi(self):
        """获取RTSP ROI"""
        with self.roi_lock:
            return self.rtsp_roi
    
    def get_uvc_roi(self):
        """获取UVC ROI"""
        with self.roi_lock:
            return self.uvc_roi
    
    def _is_valid_roi(self, xmin, ymin, xmax, ymax):
        """验证ROI坐标有效性"""
        if not (0 <= xmin < xmax <= 1 and 0 <= ymin < ymax <= 1):
            print(f"无效的ROI坐标: ({xmin}, {ymin}, {xmax}, {ymax})")
            return False
        if (xmax - xmin) < 0.1 or (ymax - ymin) < 0.1:
            print("ROI区域太小")
            return False
        return True
    
    def start_uvc_roi_selection(self):
        """开始UVC ROI选择"""
        self.uvc_roi_selecting = True
        self.uvc_roi_points = []
        print("UVC ROI选择已启动，请在图像上点击两个对角点...")
    
    def add_uvc_roi_point(self, x_norm, y_norm):
        """添加UVC ROI选择点"""
        if self.uvc_roi_selecting:
            self.uvc_roi_points.append((x_norm, y_norm))
            if len(self.uvc_roi_points) == 2:
                self._finalize_uvc_roi()
    
    def _finalize_uvc_roi(self):
        """完成UVC ROI选择"""
        if len(self.uvc_roi_points) == 2:
            p1, p2 = self.uvc_roi_points
            xmin = min(p1[0], p2[0])
            xmax = max(p1[0], p2[0])
            ymin = min(p1[1], p2[1])
            ymax = max(p1[1], p2[1])
            
            if self._is_valid_roi(xmin, ymin, xmax, ymax):
                with self.roi_lock:
                    self.uvc_roi = (xmin, ymin, xmax, ymax)
                print(f"UVC ROI已设置: ({xmin:.2f}, {ymin:.2f}, {xmax:.2f}, {ymax:.2f})")
        
        self.uvc_roi_selecting = False
        self.uvc_roi_points = []
    
    def start_rtsp_roi_selection(self):
        """开始RTSP ROI选择"""
        self.rtsp_roi_selecting = True
        self.rtsp_roi_points = []
        print("RTSP ROI选择已启动，请在图像上点击两个对角点...")
    
    def add_rtsp_roi_point(self, x_norm, y_norm):
        """添加RTSP ROI选择点"""
        if self.rtsp_roi_selecting:
            self.rtsp_roi_points.append((x_norm, y_norm))
            if len(self.rtsp_roi_points) == 2:
                return self._finalize_rtsp_roi()
        return None
    
    def _finalize_rtsp_roi(self):
        """完成RTSP ROI选择"""
        if len(self.rtsp_roi_points) == 2:
            p1, p2 = self.rtsp_roi_points
            xmin = min(p1[0], p2[0])
            xmax = max(p1[0], p2[0])
            ymin = min(p1[1], p2[1])
            ymax = max(p1[1], p2[1])
            
            if self._is_valid_roi(xmin, ymin, xmax, ymax):
                with self.roi_lock:
                    self.rtsp_roi = (xmin, ymin, xmax, ymax)
                print(f"RTSP ROI已设置: ({xmin:.2f}, {ymin:.2f}, {xmax:.2f}, {ymax:.2f})")
                return (xmin, ymin, xmax, ymax)
        
        self.rtsp_roi_selecting = False
        self.rtsp_roi_points = []
        return None
    
    def is_uvc_selecting(self):
        """检查是否正在进行UVC ROI选择"""
        return self.uvc_roi_selecting
    
    def is_rtsp_selecting(self):
        """检查是否正在进行RTSP ROI选择"""
        return self.rtsp_roi_selecting
    
    def draw_roi_on_frame(self, frame, source='uvc'):
        """
        在帧上绘制ROI矩形
        
        Args:
            frame: BGR图像
            source: 'rtsp' 或 'uvc'，指定使用哪个来源的ROI
        
        Returns:
            标注了ROI的图像
        """
        if frame is None:
            return frame
        
        # 选择对应来源的ROI
        if source == 'rtsp':
            roi = self.get_rtsp_roi()
            selecting = self.rtsp_roi_selecting
            points = self.rtsp_roi_points
        else:  # uvc
            roi = self.get_uvc_roi()
            selecting = self.uvc_roi_selecting
            points = self.uvc_roi_points
        
        if roi is None:
            return frame
        
        frame_copy = frame.copy()
        h, w = frame.shape[:2]
        
        x1 = int(roi[0] * w)
        y1 = int(roi[1] * h)
        x2 = int(roi[2] * w)
        y2 = int(roi[3] * h)
        
        # 绘制ROI矩形
        cv2.rectangle(frame_copy, (x1, y1), (x2, y2), (0, 255, 0), 2)
        
        # 标记选择点
        if selecting and len(points) > 0:
            for point in points:
                px = int(point[0] * w)
                py = int(point[1] * h)
                cv2.circle(frame_copy, (px, py), 5, (0, 0, 255), -1)
        
        return frame_copy
