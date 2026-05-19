# -*- coding: utf-8 -*-
"""
PyQt5 + pyqtgraph 可视化模块
处理界面显示和交互
"""

import os

import cv2
import numpy as np
import pyqtgraph as pg
from PyQt5.QtCore import QPoint, QRect, QSize, Qt, QTimer
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QRubberBand,
    QScrollArea,
    QSpinBox,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

# cv2 可能注入 Qt 插件路径，需在导入 PyQt5 前后保持清理，避免加载到 cv2 自带插件。
os.environ.pop("QT_QPA_PLATFORM_PLUGIN_PATH", None)
os.environ.pop("QT_PLUGIN_PATH", None)


def _event_pos(event):
    return event.pos()


class VideoLabel(QLabel):
    """支持拖拽选择 ROI 的视频控件"""

    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.StyledPanel)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(320, 240)
        self.setText(title)
        self.setStyleSheet("background-color: black; color: #cccccc;")

        self._selection_enabled = False
        self._selection_callback = None
        self._rubber_band = QRubberBand(QRubberBand.Rectangle, self)
        self._drag_origin = QPoint()
        self._pixmap_rect = QRect()

    def enable_selection(self, enabled, callback):
        self._selection_enabled = enabled
        self._selection_callback = callback if enabled else None
        if not enabled:
            self._rubber_band.hide()

    def update_frame(self, frame_rgb):
        if frame_rgb is None:
            return

        height, width, channels = frame_rgb.shape
        bytes_per_line = channels * width
        image = QImage(frame_rgb.data, width, height, bytes_per_line, QImage.Format_RGB888).copy()
        pixmap = QPixmap.fromImage(image)
        scaled = pixmap.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)

        self._pixmap_rect = QRect(
            (self.width() - scaled.width()) // 2,
            (self.height() - scaled.height()) // 2,
            scaled.width(),
            scaled.height(),
        )
        self.setPixmap(scaled)

    def mousePressEvent(self, event):
        point = _event_pos(event)
        if self._selection_enabled and event.button() == Qt.LeftButton and self._pixmap_rect.contains(point):
            self._drag_origin = point
            self._rubber_band.setGeometry(QRect(self._drag_origin, QSize()))
            self._rubber_band.show()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._selection_enabled and not self._drag_origin.isNull():
            current = self._clamp_to_pixmap(_event_pos(event))
            self._rubber_band.setGeometry(QRect(self._drag_origin, current).normalized())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._selection_enabled and event.button() == Qt.LeftButton and not self._drag_origin.isNull():
            current = self._clamp_to_pixmap(_event_pos(event))
            rect = QRect(self._drag_origin, current).normalized()
            self._rubber_band.hide()
            self._drag_origin = QPoint()
            roi = self._selection_rect_to_normalized(rect)
            if roi is not None and self._selection_callback is not None:
                self._selection_callback(roi)
        super().mouseReleaseEvent(event)

    def _clamp_to_pixmap(self, point):
        if self._pixmap_rect.isNull():
            return point
        return QPoint(
            min(max(point.x(), self._pixmap_rect.left()), self._pixmap_rect.right()),
            min(max(point.y(), self._pixmap_rect.top()), self._pixmap_rect.bottom()),
        )

    def _selection_rect_to_normalized(self, rect):
        if self._pixmap_rect.isNull() or rect.width() < 5 or rect.height() < 5:
            return None

        left = (rect.left() - self._pixmap_rect.left()) / max(1, self._pixmap_rect.width())
        top = (rect.top() - self._pixmap_rect.top()) / max(1, self._pixmap_rect.height())
        right = (rect.right() - self._pixmap_rect.left()) / max(1, self._pixmap_rect.width())
        bottom = (rect.bottom() - self._pixmap_rect.top()) / max(1, self._pixmap_rect.height())

        left = max(0.0, min(1.0, left))
        top = max(0.0, min(1.0, top))
        right = max(0.0, min(1.0, right))
        bottom = max(0.0, min(1.0, bottom))
        if right <= left or bottom <= top:
            return None
        return (left, top, right, bottom)


class VisualizerWindow(QMainWindow):
    def __init__(self, visualizer):
        super().__init__()
        self.visualizer = visualizer
        self.setWindowTitle("RGB信号可视化工具（PyQt5 + pyqtgraph）")
        self.resize(1920, 1200)

        central = QWidget(self)
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(6, 6, 6, 6)
        root_layout.setSpacing(6)

        control_box = QGroupBox("控制")
        control_layout = QHBoxLayout(control_box)

        self.offset_spin = QSpinBox()
        self.offset_spin.setRange(-5000, 5000)
        self.offset_spin.valueChanged.connect(self.visualizer.set_offset)

        self.group3_height_spin = QSpinBox()
        self.group3_height_spin.setRange(720, 3600)
        self.group3_height_spin.setSingleStep(120)
        self.group3_height_spin.setValue(1400)
        self.group3_height_spin.valueChanged.connect(self.visualizer.set_group3_height)

        self.time_window_spin = QSpinBox()
        self.time_window_spin.setRange(5, 300)
        self.time_window_spin.setSingleStep(5)
        self.time_window_spin.setValue(60)
        self.time_window_spin.valueChanged.connect(self.visualizer.set_time_window)

        self.value_mode_combo = QComboBox()
        self.value_mode_combo.addItems(["归一化", "原始"])
        self.value_mode_combo.currentTextChanged.connect(self.visualizer.set_value_mode)

        self.g1_source_combo = QComboBox()
        self.g1_source_combo.addItems(["RTSP", "ZMQ"])
        self.g1_source_combo.currentTextChanged.connect(self.visualizer.set_g1_data_source)

        form = QFormLayout()
        form.addRow("时间偏移(ms):", self.offset_spin)
        form.addRow("时序图高度(px):", self.group3_height_spin)
        form.addRow("横轴时长(s):", self.time_window_spin)
        form.addRow("显示模式:", self.value_mode_combo)
        form.addRow("G1数据源:", self.g1_source_combo)
        control_layout.addLayout(form)

        rtsp_button = QPushButton("RTSP ROI选择")
        rtsp_button.clicked.connect(self.visualizer.start_rtsp_roi_selection)
        control_layout.addWidget(rtsp_button)

        uvc_button = QPushButton("UVC ROI选择")
        uvc_button.clicked.connect(self.visualizer.start_uvc_roi_selection)
        control_layout.addWidget(uvc_button)
        control_layout.addStretch(1)
        root_layout.addWidget(control_box)

        videos_layout = QHBoxLayout()

        rtsp_box = QGroupBox("RTSP流")
        rtsp_layout = QVBoxLayout(rtsp_box)
        self.rtsp_label = VideoLabel("RTSP")
        rtsp_layout.addWidget(self.rtsp_label)
        videos_layout.addWidget(rtsp_box, 1)

        uvc_box = QGroupBox("UVC流 (YUV 30fps)")
        uvc_layout = QVBoxLayout(uvc_box)
        self.uvc_label = VideoLabel("UVC")
        uvc_layout.addWidget(self.uvc_label)
        videos_layout.addWidget(uvc_box, 1)

        root_layout.addLayout(videos_layout, 1)

        group3_box = QGroupBox("信号时序图（R/G/B三通道对比，时间轴60s）")
        group3_layout = QVBoxLayout(group3_box)
        self.group3_scroll = QScrollArea()
        self.group3_scroll.setWidgetResizable(True)
        self.group3_container = QWidget()
        self.group3_container_layout = QVBoxLayout(self.group3_container)
        self.group3_container_layout.setContentsMargins(0, 0, 0, 0)
        self.group3_container_layout.setSpacing(4)
        self.group3_scroll.setWidget(self.group3_container)
        group3_layout.addWidget(self.group3_scroll)
        root_layout.addWidget(group3_box, 2)

        self.status_bar = QStatusBar(self)
        self.setStatusBar(self.status_bar)

    def closeEvent(self, event):
        self.visualizer.running = False
        if self.visualizer.shutdown_callback is not None:
            self.visualizer.shutdown_callback()
        super().closeEvent(event)


class Visualizer:
    def __init__(self, video_manager, signal_processor, roi_manager):
        self.video_manager = video_manager
        self.signal_processor = signal_processor
        self.roi_manager = roi_manager

        self.offset_ms = 0
        self.running = True
        self.shutdown_callback = None

        self.qt_app = None
        self.window = None
        self.update_timer = None

        self.group3_plots = {}
        self.group3_curves_g1 = {}
        self.group3_curves_g2 = {}
        self._update_tick = 0

        self.rtsp_display_height = 240
        self.uvc_display_height = 240
        self.group3_height_px = 1400
        self.time_window_sec = 60
        self.use_normalized = True
        self.channel_names = {1: "R", 2: "G", 3: "B"}

        # 柔和对比色，保证在白底下清晰可见
        self.group1_colors = [
            (190, 60, 60), (180, 75, 70), (170, 90, 75),
            (165, 95, 85), (160, 100, 95), (150, 90, 85),
            (185, 85, 65), (175, 75, 70), (160, 70, 80),
        ]
        self.group2_colors = [
            (20, 85, 210), (20, 95, 200), (30, 105, 190),
            (35, 115, 185), (40, 125, 175), (25, 100, 205),
            (20, 90, 185), (30, 100, 180), (35, 110, 170),
        ]
        
        # 诊断信息
        self._last_g1_count = 0
        self._last_g2_count = 0
        self._g1_data_received = False

    def set_shutdown_callback(self, callback):
        self.shutdown_callback = callback

    def start(self, initial_offset=0):
        self.offset_ms = initial_offset

        pg.setConfigOptions(antialias=False)
        pg.setConfigOption("background", "w")
        pg.setConfigOption("foreground", "k")

        self.qt_app = QApplication.instance() or QApplication([])
        self.window = VisualizerWindow(self)
        self.window.offset_spin.setValue(initial_offset)
        self.window.time_window_spin.setValue(self.time_window_sec)
        self.window.value_mode_combo.setCurrentText("归一化")
        self.window.g1_source_combo.setCurrentText(
            "RTSP" if self.signal_processor.get_g1_data_source() == 'rtsp' else "ZMQ"
        )

        self._init_group3_plot()
        self._apply_group3_height()

        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self._update_loop)
        self.update_timer.start(33)

        self.window.show()
        self.qt_app.exec_()

    def _init_group3_plot(self):
        self.group3_plots.clear()
        self.group3_curves_g1.clear()
        self.group3_curves_g2.clear()

        # 清理旧控件
        while self.window.group3_container_layout.count() > 0:
            item = self.window.group3_container_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for channel_idx in range(1, 4):
            plot = pg.PlotWidget()
            plot.showGrid(x=True, y=True, alpha=0.2)
            plot.setLabel("left", self.channel_names[channel_idx])
            if channel_idx == 3:
                plot.setLabel("bottom", "时间 (秒)")
            else:
                plot.getAxis("bottom").setStyle(showValues=False)
            if channel_idx == 1:
                plot.setTitle(
                    f"信号组时序图（3 通道分行显示：G1(BM)红色实线，G2(其他设备)蓝色虚线，时间轴0-{self.time_window_sec}s）"
                )

            ch = self.channel_names[channel_idx]
            curve_g1 = plot.plot(
                [],
                [],
                pen=pg.mkPen(color=(200, 40, 40), width=2.0),
                name=f"G1-{ch}",
            )
            curve_g2 = plot.plot(
                [],
                [],
                pen=pg.mkPen(color=(25, 95, 210), width=2.0, style=Qt.DashLine),
                name=f"G2-{ch}",
            )

            self.group3_plots[channel_idx] = plot
            self.group3_curves_g1[channel_idx] = curve_g1
            self.group3_curves_g2[channel_idx] = curve_g2
            self.window.group3_container_layout.addWidget(plot)

        self.window.group3_container_layout.addStretch(1)

    def _apply_group3_height(self):
        total_h = max(720, int(self.group3_height_px))
        each_h = max(120, int(total_h / 3))

        for channel_idx in range(1, 4):
            plot = self.group3_plots[channel_idx]
            plot.setMinimumHeight(each_h)
            plot.setMaximumHeight(each_h)

        self.window.group3_container.setMinimumHeight(total_h)

    def set_group3_height(self, height_px):
        self.group3_height_px = max(720, int(height_px))
        self._apply_group3_height()

    def set_time_window(self, seconds):
        self.time_window_sec = max(5, int(seconds))
        if 1 in self.group3_plots:
            self.group3_plots[1].setTitle(
                f"信号时序图（3 通道分行显示：G1（BM）红色实线，G2（其他设备）蓝色虚线，时间轴0-{self.time_window_sec}s）"
            )

    def set_value_mode(self, mode_text):
        self.use_normalized = mode_text != "原始"

    def set_g1_data_source(self, source_text):
        """设置G1数据源"""
        source = 'rtsp' if source_text == 'RTSP' else 'zmq'
        self.signal_processor.set_g1_data_source(source)

    def _update_loop(self):
        if not self.running:
            return

        try:
            self._update_rtsp_display()
            self._update_uvc_display()

            # 到达即显示，避免感知上的滞后。
            self._update_group3_plot()

            self._update_status()
        except Exception as exc:
            print(f"更新错误: {exc}")

    def _update_rtsp_display(self):
        frame = self.video_manager.get_rtsp_frame()
        if frame is None:
            return

        frame = self.roi_manager.draw_roi_on_frame(frame, source='rtsp')
        height = self.rtsp_display_height
        width = int(frame.shape[1] * height / frame.shape[0])
        frame_display = cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)
        frame_rgb = cv2.cvtColor(frame_display, cv2.COLOR_BGR2RGB)
        self.window.rtsp_label.update_frame(frame_rgb)

    def _update_uvc_display(self):
        frame = self.video_manager.get_uvc_frame()
        if frame is None:
            return

        frame = self.roi_manager.draw_roi_on_frame(frame, source='uvc')
        height = self.uvc_display_height
        width = int(frame.shape[1] * height / frame.shape[0])
        frame_display = cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)
        frame_rgb = cv2.cvtColor(frame_display, cv2.COLOR_BGR2RGB)
        self.window.uvc_label.update_frame(frame_rgb)

    def _update_group3_plot(self):
        signals1 = self.signal_processor.get_patch_signals(group=1, normalized=self.use_normalized)
        signals2 = self.signal_processor.get_patch_signals(group=2, normalized=self.use_normalized)

        map1 = {patch_id: (ts, vals) for patch_id, ts, vals in signals1}
        map2 = {patch_id: (ts, vals) for patch_id, ts, vals in signals2}

        offset_sec = self.offset_ms / 1000.0

        # 使用“最近N秒”窗口，坐标始终映射到 0~N。
        latest_t = None
        for ts_raw, _ in map1.values():
            if ts_raw is not None and len(ts_raw) > 0:
                v = float(ts_raw[-1]) + offset_sec
                latest_t = v if latest_t is None else max(latest_t, v)
        for ts_raw, _ in map2.values():
            if ts_raw is not None and len(ts_raw) > 0:
                v = float(ts_raw[-1])
                latest_t = v if latest_t is None else max(latest_t, v)

        window_size = float(self.time_window_sec)
        window_end = window_size if latest_t is None else max(window_size, latest_t)
        window_start = max(0.0, window_end - window_size)

        x_min, x_max = 0.0, window_size

        for channel_idx in range(1, 4):
            ts1 = np.array([])
            vals1 = np.array([])
            ts2 = np.array([])
            vals2 = np.array([])

            if channel_idx in map1:
                ts1_raw, vals1_raw = map1[channel_idx]
                if ts1_raw is not None and len(ts1_raw) > 0:
                    ts1_abs = np.asarray(ts1_raw, dtype=float) + offset_sec
                    vals1_all = np.asarray(vals1_raw, dtype=float)
                    mask1 = (ts1_abs >= window_start) & (ts1_abs <= window_end)
                    ts1 = ts1_abs[mask1] - window_start
                    vals1 = vals1_all[mask1]
                else:
                    ts1 = np.asarray([])
                    vals1 = np.asarray([])

            if channel_idx in map2:
                ts2_raw, vals2_raw = map2[channel_idx]
                if ts2_raw is not None and len(ts2_raw) > 0:
                    ts2_abs = np.asarray(ts2_raw, dtype=float)
                    vals2_all = np.asarray(vals2_raw, dtype=float)
                    mask2 = (ts2_abs >= window_start) & (ts2_abs <= window_end)
                    ts2 = ts2_abs[mask2] - window_start
                    vals2 = vals2_all[mask2]
                else:
                    ts2 = np.asarray([])
                    vals2 = np.asarray([])

            self.group3_curves_g1[channel_idx].setData(ts1, vals1)
            self.group3_curves_g2[channel_idx].setData(ts2, vals2)

        for channel_idx in range(1, 4):
            plot = self.group3_plots[channel_idx]
            plot.setXRange(x_min, x_max, padding=0.0)

            # 每行单独做 Y 轴自适应，避免通道曲线挤压。
            c1 = self.group3_curves_g1[channel_idx].getData()
            c2 = self.group3_curves_g2[channel_idx].getData()
            y_parts = []
            if c1 is not None and c1[1] is not None and len(c1[1]) > 0:
                y_parts.append(np.asarray(c1[1]))
            if c2 is not None and c2[1] is not None and len(c2[1]) > 0:
                y_parts.append(np.asarray(c2[1]))

            if y_parts:
                y_all = np.concatenate(y_parts)
                y_min = float(np.min(y_all))
                y_max = float(np.max(y_all))
                if abs(y_max - y_min) < 1e-6:
                    y_min -= 1.0
                    y_max += 1.0
                else:
                    pad = (y_max - y_min) * 0.15
                    y_min -= pad
                    y_max += pad
                plot.setYRange(y_min, y_max, padding=0.0)

    def _update_status(self):
        import time
        p1 = len(self.signal_processor.get_patch_signals(group=1, normalized=self.use_normalized))
        p2 = len(self.signal_processor.get_patch_signals(group=2, normalized=self.use_normalized))
        
        # 检测G1数据
        if p1 > self._last_g1_count:
            self._g1_data_received = True
        if p1 > 0:
            self._last_g1_count = p1
        
        # 获取当前系统时间戳（毫秒）
        current_ts_ms = int(time.time() * 1000)
        
        # 尝试从信号处理器中获取最新数据时间戳
        signals1 = self.signal_processor.get_patch_signals(group=1, normalized=self.use_normalized)
        signals2 = self.signal_processor.get_patch_signals(group=2, normalized=self.use_normalized)
        latest_data_ts = "N/A"
        g1_status = "无数据" if p1 == 0 else f"✓{p1}/3"
        g2_status = "无数据" if p2 == 0 else f"✓{p2}/3"
        
        all_ts = []
        for patch_id, ts_array, _ in signals1:
            if ts_array is not None and len(ts_array) > 0:
                # ts_array可能是numpy数组或列表
                all_ts.extend(ts_array.tolist() if hasattr(ts_array, 'tolist') else ts_array)
        for patch_id, ts_array, _ in signals2:
            if ts_array is not None and len(ts_array) > 0:
                all_ts.extend(ts_array.tolist() if hasattr(ts_array, 'tolist') else ts_array)
        
        if all_ts:
            latest_data_ts = f"相对 {max(all_ts):.1f}s"

        latest_g1_src_ts = getattr(self.signal_processor, "latest_group1_source_ts_ms", None)
        g1_src_text = "N/A" if latest_g1_src_ts is None else f"{int(latest_g1_src_ts)} ms"
        mode_text = "归一化" if self.use_normalized else "原始"
        
        self.window.status_bar.showMessage(
            f"系统时间: {current_ts_ms} ms | 最新数据: {latest_data_ts} | "
            f"G1(ZMQ/RTSP): {g1_status} | G2(UVC): {g2_status} | "
            f"模式: {mode_text} | G1原始TS: {g1_src_text} | 时间偏移: {self.offset_ms}ms | 坐标: 相对0-{self.time_window_sec}s"
        )

    def set_offset(self, offset_ms):
        self.offset_ms = int(offset_ms)

    def start_uvc_roi_selection(self):
        self.roi_manager.start_uvc_roi_selection()
        self.window.uvc_label.enable_selection(True, self._handle_uvc_roi_selected)
        QMessageBox.information(self.window, "UVC ROI选择", "请在UVC图像上拖拽选择ROI")

    def start_rtsp_roi_selection(self):
        self.roi_manager.start_rtsp_roi_selection()
        self.window.rtsp_label.enable_selection(True, self._handle_rtsp_roi_selected)
        QMessageBox.information(self.window, "RTSP ROI选择", "请在RTSP图像上拖拽选择ROI")

    def _handle_uvc_roi_selected(self, roi):
        self.roi_manager.add_uvc_roi_point(roi[0], roi[1])
        self.roi_manager.add_uvc_roi_point(roi[2], roi[3])
        self.window.uvc_label.enable_selection(False, None)

    def _handle_rtsp_roi_selected(self, roi):
        self.roi_manager.add_rtsp_roi_point(roi[0], roi[1])
        final_roi = self.roi_manager.add_rtsp_roi_point(roi[2], roi[3])
        self.window.rtsp_label.enable_selection(False, None)
        if final_roi:
                # 仅在G1数据源为ZMQ时才发送HTTP ROI请求
                if self.signal_processor.get_g1_data_source() == 'zmq':
                    self._send_rtsp_roi_to_server(final_roi)
                else:
                    # G1数据源为RTSP时，ROI已在signal_processor中处理，无需HTTP请求
                    QMessageBox.information(self.window, "成功", "RTSP ROI已设置")
    def _send_rtsp_roi_to_server(self, roi):
        try:
            import requests

            response = requests.post(
                "http://192.168.88.10:27739/obsbot/bm/ai",
                json={
                    "cmd": "AiSetRgbRoi",
                    "xmin": roi[0],
                    "ymin": roi[1],
                    "xmax": roi[2],
                    "ymax": roi[3],
                },
                timeout=5,
            )

            # 有些服务端返回空体或纯文本，不一定是JSON；先按HTTP状态判断。
            if 200 <= response.status_code < 300:
                try:
                    result = response.json()
                    if isinstance(result, dict) and result.get("success") is False:
                        QMessageBox.warning(self.window, "失败", result.get("message", "未知错误"))
                    else:
                        QMessageBox.information(self.window, "成功", "RTSP ROI已发送到服务器")
                except ValueError:
                    QMessageBox.information(
                        self.window,
                        "成功",
                        f"RTSP ROI已发送到服务器 (HTTP {response.status_code})",
                    )
            else:
                err_msg = f"HTTP {response.status_code}"
                try:
                    result = response.json()
                    if isinstance(result, dict):
                        err_msg = result.get("message", err_msg)
                except ValueError:
                    text = response.text.strip()
                    if text:
                        err_msg = f"{err_msg}: {text[:200]}"
                QMessageBox.warning(self.window, "失败", err_msg)
        except ImportError:
            QMessageBox.critical(self.window, "错误", "需要安装 requests 库")
        except Exception as exc:
            QMessageBox.critical(self.window, "错误", f"发送失败: {exc}")
