# RGB信号可视化工具使用说明

## 功能概述

这是一个实时RGB信号可视化工具，用于监控和分析BM（RTSP流或板端yuv帧）、参考设备（UVC流）的图像rgb通道数据。

![image-20260519163344960](README.assets/image-20260519163344960.png)

## 安装依赖

```bash
pip install -r requirements.txt
```

## 给小白用户的免安装方案（推荐）

目标：让最终用户不用安装 Python，直接运行可执行文件。

### 开发机一次性准备

```bash
pip install -r requirements-build.txt
```

### Linux 打包

```bash
chmod +x packaging/build_linux.sh
./packaging/build_linux.sh
```

打包完成后会生成目录：

```text
dist/release/
```

把 `dist/release` 整个目录发给用户即可。用户侧只需要：

1. 打开 `dist/release/RGBSignalViz`
2. 按需修改同目录下的 `config.json`（由 `config.json.example` 拷贝而来）

### Windows 打包说明

Windows 可执行文件需要在 Windows 机器上打包（不建议跨平台交叉打包）。

如果你没有 Windows 机器，推荐使用本仓库内置的 GitHub Actions 自动打包（云端 Windows）。

#### 方案A：无 Windows 机器（推荐）

1. 将代码推送到 GitHub 仓库
2. 打开 GitHub 页面：`Actions` -> `Build Windows EXE` -> `Run workflow`
3. 等待任务完成后，在该任务页面下载 artifact：`RGBSignalViz-windows`
4. 解压后目录 `release/RGBSignalViz` 即可发给用户运行

工作流文件位置：`.github/workflows/build-windows-exe.yml`
脚本文件位置：`packaging/build_windows.ps1`

在 Windows 开发机执行：

```powershell
py -m pip install -r requirements.txt
py -m pip install -r requirements-build.txt
py -m PyInstaller --noconfirm --clean packaging/rgb_signal.spec
```

产物在 `dist/RGBSignalViz`，将整个目录打包发给用户即可。

### 注意事项

- 建议分发 one-folder 版本（`dist/RGBSignalViz/`），稳定性高于 one-file。
- `opencv-python` 与 Qt 插件路径冲突已在 `main.py` 中处理，保留现有代码即可。
- 若目标机缺少系统级视频/图形库（常见于精简 Linux），需额外安装系统依赖。

### 主要依赖
- numpy>=2,<2.3
- opencv-python
- PyQt5
- pyqtgraph
- requests
- zmq

## 使用方法

### 基本启动

```bash
python3 main.py <RTSP_URL> <UVC_DEVICE>

# 可选：指定CSV输出路径
python3 main.py <RTSP_URL> <UVC_DEVICE> --csv-path ./signals.csv 
```

### 示例

linux：
```bash
python3 main.py rtsp://192.168.88.10/image /dev/video0
```

windows：
```bash
python main.py rtsp://192.168.88.10/image 0
```

## 参数说明

- `RTSP_URL`: RTSP流地址，例如 `rtsp://192.168.88.10/image`
- `UVC_DEVICE`: UVC输入源
   - Linux: `/dev/video0` 或 `v4l2:///dev/video0`
   - Windows: `0`（摄像头索引）
- `--csv-path`: CSV输出路径（可选，默认当前目录自动命名）

## 使用说明

### UI界面布局

```
┌─────────────────────────────────────────┐
│  时间偏移  │ 横轴时长(s)  │ UVC ROI选择  │ RTSP ROI选择 │ G1数据源
│  时序图高度(px)                           │
├────────────────┬────────────────────────────┤
│   RTSP流       │   UVC流                    │
│ (左上)         │ (右上)                     │
├────────────────┴────────────────────────────┤
│   信号组3（R/G/B三通道叠加，时间轴60s）     │
│   3行子图，支持纵向滚动                      │
└─────────────────────────────────────────────┘
```

### 操作步骤

注意：启动程序后，画面里不要有在动的物体，若信号是一条线，**等待30S**后，信号会有明显的起伏

以下步骤均为可选步骤.

1. **选择其他设备（例如pocket3）的 ROI**.默认ROI区域
   1. 默认区域
   2. 点击界面中的"UVC ROI选择"按钮
   3. 在UVC图像上拖拽框选ROI区域
   4. ROI区域将用于**G2**的数据提取

2. **选择BM设备的 ROI**.
   - 点击界面中的"RTSP ROI选择"按钮
   - 在RTSP图像上拖拽框选ROI区域
   - ROI区域将用于**G1**的数据提取
3. **调整时间偏移**
   - 在“时间偏移“输入框中输入毫秒值
   - 正值：G1向右移动
   - 负值：G2向左移动
   - 实时更新叠加图表
4. **调整横轴时长**
   - 在“横轴时长(s)”输入框中设置显示窗口
   - 例如设置为30，则横轴显示最近30秒数据
   - 支持范围：5~300秒
5. **调整时序图区高度**
   - 在"时序图高度(px)"输入框中设置总高度
   - 当总高度超过可视区时，使用滚动条查看全部9行子图
6. **切换BM设备的数据源**
   1. 点击界面中的“G1数据源”
      1. rtsp表示数据从rtsp流获取
      2. zmq表示数据从原始yuv帧获取.不建议用这种方式，会导致帧率不足30fps
7. **切换信号时序图的数据处理方式**
   1. 点击“显示模式”
      1. 原始：则信号值的产生方式为：
         1. 裁剪ROI区域
         2. Resize到9×9像素
         3. 计算9×9图像的R/G/B通道均值
      2. 归一化：每个信号值 = 原始值 - 最近30秒的均值
         若历史不足30秒，则减去当前已有全部历史值的均值


### RGB信号值持久化存储

程序启动后会在控制台打印CSV路径，例如：
```text
CSV记录已开启: /aisdk/RGBSignal/rgb_channels_20260519_123000.csv
```

RGB信号值会存储在CSV中，格式：
- `time_sec`: 相对时间（秒）
- `g1_r`, `g1_g`, `g1_b`: G1三通道
- `g2_r`, `g2_g`, `g2_b`: G2三通道

## 信号数据说明

### G1（BM）

- **来源**：
   - ZMQ方式：从YUV帧的ROI区域
   - RTSP方式：从RTSP的ROI区域提取

- **数据产生方式**：
   - 裁剪ROI区域
   - Resize到9×9像素
   - 计算9×9图像的R/G/B通道均值

- **更新频率**：30fps
- **数据格式：**
   - ZMQ方式：YUV420SP,nv21，BT.709 limited range
   - RTSP方式：h264，BT.709 limited range

- **归一化**：每个信号值 = 原始值 - 最近30秒的均值
   若历史不足30秒，则减去当前已有全部历史值的均值

### G2（TINY3）

- **来源**：从UVC摄像头的ROI区域提取
- **数据产生方式**：同G1
- **更新频率**：30fps
- **数据格式**：yuyv， BT.601 limited range
- **归一化**：同G1
   若历史不足30秒，则减去当前已有全部历史值的均值

### 叠加图

- **显示**：同时显示两组信号
- **颜色**：红系表示G1，蓝系表示G2
- **时间偏移**：可配置，用于对齐或比较时间差异

