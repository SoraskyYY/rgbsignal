# -*- coding: utf-8 -*-
"""
信号处理模块
处理信号数据、归一化、计算统计信息
"""

import numpy as np
from collections import deque, defaultdict
import threading
import time
import cv2


class SignalProcessor:
    def __init__(self, history_seconds=60, fps=30, normalization_seconds=30):
        """
        初始化信号处理器
        
        Args:
            history_seconds: 历史数据保存时间（秒），用于计算归一化基准
            fps: 视频帧率
        """
        self.history_seconds = history_seconds
        self.fps = fps
        self.normalization_seconds = normalization_seconds
        self.max_history_points = history_seconds * fps
        self.norm_points = normalization_seconds * fps
        self.uvc_sample_interval_sec = 1.0 / max(1, fps)
        
        # 三通道名称与ID映射
        self.channels = ["R", "G", "B"]
        self.group1_signal_id_map = {10: "R", 11: "G", 12: "B"}

        # 信号1（来自TaskRGBSignal的三通道数据）
        # 格式: {channel: {'timestamps': deque, 'values': deque, 'raw_values': deque}}
        self.signals_group1 = defaultdict(lambda: {
            'timestamps': deque(),
            'values': deque(),
            'raw_values': deque(),
        })

        # 信号2（来自UVC ROI 9x9整体RGB均值）
        # 格式: {channel: {'timestamps': deque, 'values': deque, 'raw_values': deque}}
        self.signals_group2 = defaultdict(lambda: {
            'timestamps': deque(),
            'values': deque(),
            'raw_values': deque(),
        })
        
        self.lock = threading.Lock()
        
        # 兼容字段：仅用于状态栏展示，不参与绘图时间轴
        self.time_base_ms = None

        # 统一时间轴：全部映射到本地单调时钟（秒）
        self.timeline_start_monotonic_ms = None
        self.latest_group1_source_ts_ms = None
        self._last_uvc_sample_sec = None
        self._last_rtsp_sample_sec = None
        
        # G1数据源模式：'zmq' 或 'rtsp'
        self.g1_data_source = 'rtsp'  # 默认使用RTSP
        
    
    def _parse_group1_channel(self, signal_name, signal_id):
        if signal_id in self.group1_signal_id_map:
            return self.group1_signal_id_map[signal_id]

        if signal_name and 'SIGNAL_' in signal_name:
            try:
                sid = int(signal_name.split('_')[1])
                return self.group1_signal_id_map.get(sid)
            except Exception:
                return None
        return None

    def add_signal(self, signal_name, timestamp_ms, value, signal_id=None):
        """
        添加信号数据（用于信号组1）
        
        Args:
            signal_name: 信号名称（如 "SIGNAL_10"）
            timestamp_ms: 时间戳（毫秒）
            value: 信号值
        """
        with self.lock:
            if self.g1_data_source != 'zmq':
                return

            if self.time_base_ms is None:
                self.time_base_ms = timestamp_ms

            self.latest_group1_source_ts_ms = int(timestamp_ms)

            # 按“本机接收时刻”入轴，不使用来源时间戳参与可视化偏移。
            now_mono_ms = time.monotonic() * 1000.0
            if self.timeline_start_monotonic_ms is None:
                self.timeline_start_monotonic_ms = now_mono_ms
            relative_time = (now_mono_ms - self.timeline_start_monotonic_ms) / 1000.0
            
            channel = self._parse_group1_channel(signal_name, signal_id)
            if channel is None:
                return

            sig = self.signals_group1[channel]
            sig['timestamps'].append(relative_time)
            sig['raw_values'].append(value)
            
            normalized_value = self._normalize_value(sig['timestamps'], sig['raw_values'])
            sig['values'].append(normalized_value)
            self._trim_signal_history(sig, relative_time)
    
    def process_uvc_frame(self, frame, roi):
        """
        处理UVC帧，提取ROI中的RGB信号（信号组2）
        
        Args:
            frame: BGR图像帧
            roi: ROI坐标 (x1, y1, x2, y2) 归一化坐标 [0, 1]
        
        Returns:
            channels: [r_mean, g_mean, b_mean]
        """
        if frame is None or roi is None:
            return None
        
        try:
            # ROI坐标转换
            h, w = frame.shape[:2]
            x1 = int(roi[0] * w)
            y1 = int(roi[1] * h)
            x2 = int(roi[2] * w)
            y2 = int(roi[3] * h)
            
            # 裁剪ROI
            roi_frame = frame[y1:y2, x1:x2]
            if roi_frame.size == 0:
                return None
            
            # 转换为RGB并resize到9x9
            rgb_frame = cv2.cvtColor(roi_frame, cv2.COLOR_BGR2RGB)
            rgb9 = cv2.resize(rgb_frame, (9, 9), interpolation=cv2.INTER_AREA)
            
            channels = []

            # UVC 直接使用本地单调时钟映射到同一时间轴，并限制采样频率。
            with self.lock:
                now_mono_ms = time.monotonic() * 1000.0
                if self.timeline_start_monotonic_ms is None:
                    self.timeline_start_monotonic_ms = now_mono_ms
                relative_time = (now_mono_ms - self.timeline_start_monotonic_ms) / 1000.0
                if (
                    self._last_uvc_sample_sec is not None
                    and (relative_time - self._last_uvc_sample_sec) < self.uvc_sample_interval_sec
                ):
                    return None
                self._last_uvc_sample_sec = relative_time
            
            # 计算9x9整体的RGB三通道均值（不是9个patch）
            r_mean = float(rgb9[:, :, 0].mean())
            g_mean = float(rgb9[:, :, 1].mean())
            b_mean = float(rgb9[:, :, 2].mean())

            for channel, raw_value in zip(self.channels, [r_mean, g_mean, b_mean]):
                with self.lock:
                    sig = self.signals_group2[channel]
                    sig['timestamps'].append(relative_time)
                    sig['raw_values'].append(raw_value)

                    normalized_value = self._normalize_value(sig['timestamps'], sig['raw_values'])
                    sig['values'].append(normalized_value)
                    self._trim_signal_history(sig, relative_time)

                channels.append(raw_value)

            return channels
        
        except Exception as e:
            print(f"UVC帧处理错误: {e}")
            return None

    def process_rtsp_frame_for_group1(self, frame, roi):
        """
        处理RTSP帧，提取ROI中的RGB信号作为信号组1（当G1数据源为RTSP时）
        
        Args:
            frame: BGR图像帧
            roi: ROI坐标 (x1, y1, x2, y2) 归一化坐标 [0, 1]
        
        Returns:
            channels: [r_mean, g_mean, b_mean]
        """
        if frame is None or roi is None:
            return None
        
        try:
            # ROI坐标转换
            h, w = frame.shape[:2]
            x1 = int(roi[0] * w)
            y1 = int(roi[1] * h)
            x2 = int(roi[2] * w)
            y2 = int(roi[3] * h)
            
            # 裁剪ROI
            roi_frame = frame[y1:y2, x1:x2]
            if roi_frame.size == 0:
                return None
            
            # 转换为RGB并resize到9x9
            rgb_frame = cv2.cvtColor(roi_frame, cv2.COLOR_BGR2RGB)
            rgb9 = cv2.resize(rgb_frame, (9, 9), interpolation=cv2.INTER_AREA)
            
            channels = []

            # RTSP 直接使用本地单调时钟映射到同一时间轴，并限制采样频率
            with self.lock:
                now_mono_ms = time.monotonic() * 1000.0
                if self.timeline_start_monotonic_ms is None:
                    self.timeline_start_monotonic_ms = now_mono_ms
                relative_time = (now_mono_ms - self.timeline_start_monotonic_ms) / 1000.0
                if (
                    self._last_rtsp_sample_sec is not None
                    and (relative_time - self._last_rtsp_sample_sec) < self.uvc_sample_interval_sec
                ):
                    return None
                self._last_rtsp_sample_sec = relative_time
            
            # 计算9x9整体的RGB三通道均值
            r_mean = float(rgb9[:, :, 0].mean())
            g_mean = float(rgb9[:, :, 1].mean())
            b_mean = float(rgb9[:, :, 2].mean())

            for channel, raw_value in zip(self.channels, [r_mean, g_mean, b_mean]):
                with self.lock:
                    sig = self.signals_group1[channel]
                    sig['timestamps'].append(relative_time)
                    sig['raw_values'].append(raw_value)

                    normalized_value = self._normalize_value(sig['timestamps'], sig['raw_values'])
                    sig['values'].append(normalized_value)
                    self._trim_signal_history(sig, relative_time)

                channels.append(raw_value)

            return channels
        
        except Exception as e:
            print(f"RTSP帧处理错误: {e}")
            return None

    def _trim_signal_history(self, sig, current_time):
        """按时间窗口裁剪历史，确保可视化总是保留最近 history_seconds 秒。"""
        cutoff_time = current_time - self.history_seconds
        ts = sig['timestamps']
        vals = sig['values']
        raws = sig['raw_values']

        while len(ts) > 0 and ts[0] < cutoff_time:
            ts.popleft()
            if len(vals) > 0:
                vals.popleft()
            if len(raws) > 0:
                raws.popleft()
    
    def _normalize_value(self, timestamps_deque, values_deque):
        """
        归一化值：当前值减去最近30秒历史均值；若不足30秒则减所有历史均值
        
        Args:
            timestamps_deque: 时间戳队列（秒）
            values_deque: 历史值队列
        
        Returns:
            归一化后的值
        """
        if len(values_deque) == 0:
            return 0.0

        current_value = values_deque[-1]
        current_time = timestamps_deque[-1] if len(timestamps_deque) > 0 else 0.0
        cutoff_time = current_time - self.normalization_seconds

        recent_values = [
            value for timestamp, value in zip(timestamps_deque, values_deque)
            if timestamp >= cutoff_time
        ]

        if not recent_values:
            recent_values = list(values_deque)

        history_mean = float(np.mean(recent_values))
        return current_value - history_mean
    
    def get_signal_data(self, signal_name, group=1, normalized=True):
        """
        获取信号数据
        
        Args:
            signal_name: 信号名称
            group: 信号组（1或2）
        
        Returns:
            (timestamps, values) 元组，或 None 如果数据不存在
        """
        with self.lock:
            if group == 1:
                signals = self.signals_group1
            else:
                signals = self.signals_group2
            
            if signal_name in signals:
                sig = signals[signal_name]
                value_key = 'values' if normalized else 'raw_values'
                return (
                    np.array(list(sig['timestamps'])),
                    np.array(list(sig[value_key]))
                )
        return None
    
    def get_all_signals(self, group=1):
        """
        获取所有信号名称
        
        Args:
            group: 信号组（1或2）
        
        Returns:
            信号名称列表
        """
        with self.lock:
            if group == 1:
                signals = self.signals_group1
            else:
                signals = self.signals_group2
            
            return list(signals.keys())
    
    def get_patch_signals(self, group=1, normalized=True):
        """
        获取3个通道信号（R/G/B）
        
        Args:
            group: 信号组（1或2）
        
        Args:
            normalized: True 返回归一化值，False 返回原始值

        Returns:
            channel_signals: [(channel_idx, timestamps, values), ...]
        """
        signals_list = []
        value_key = 'values' if normalized else 'raw_values'

        with self.lock:
            signals = self.signals_group1 if group == 1 else self.signals_group2
            for channel_idx, channel in enumerate(self.channels, start=1):
                if channel in signals:
                    sig = signals[channel]
                    signals_list.append((
                        channel_idx,
                        np.array(list(sig['timestamps'])),
                        np.array(list(sig[value_key]))
                    ))
        
        return signals_list

    def get_channel_snapshot(self, normalized=False):
        """获取6通道最新值快照，用于CSV记录。"""
        value_key = 'values' if normalized else 'raw_values'
        snapshot = {
            'time_sec': 0.0,
            'g1_r': None,
            'g1_g': None,
            'g1_b': None,
            'g2_r': None,
            'g2_g': None,
            'g2_b': None,
            'has_data': False,
        }

        with self.lock:
            if self.timeline_start_monotonic_ms is not None:
                now_mono_ms = time.monotonic() * 1000.0
                snapshot['time_sec'] = (now_mono_ms - self.timeline_start_monotonic_ms) / 1000.0

            for channel in self.channels:
                key = channel.lower()

                g1 = self.signals_group1.get(channel)
                if g1 is not None and len(g1[value_key]) > 0:
                    snapshot[f'g1_{key}'] = float(g1[value_key][-1])

                g2 = self.signals_group2.get(channel)
                if g2 is not None and len(g2[value_key]) > 0:
                    snapshot[f'g2_{key}'] = float(g2[value_key][-1])

            snapshot['has_data'] = any(
                snapshot[k] is not None
                for k in ('g1_r', 'g1_g', 'g1_b', 'g2_r', 'g2_g', 'g2_b')
            )

        return snapshot

    def set_g1_data_source(self, source):
        """
        设置G1数据源
        
        Args:
            source: 'zmq' 或 'rtsp'
        """
        if source not in ('zmq', 'rtsp'):
            print(f"无效的数据源: {source}")
            return False
        
        with self.lock:
            if self.g1_data_source != source:
                self.g1_data_source = source
                # 切换数据源时清空G1历史数据
                self.signals_group1.clear()
                print(f"G1数据源已切换为: {source}")
        
        return True

    def get_g1_data_source(self):
        """获取当前G1数据源"""
        with self.lock:
            return self.g1_data_source
