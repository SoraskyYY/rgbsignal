# -*- coding: utf-8 -*-
"""
HTTP服务器模块
用于接收RTSP ROI设置命令
"""

import threading
from http.server import HTTPServer as BaseHTTPServer, BaseHTTPRequestHandler
import json
import logging


logger = logging.getLogger(__name__)


class AICommandHandler(BaseHTTPRequestHandler):
    """处理AI命令的HTTP请求处理器"""
    
    # 类级别变量，存储回调函数
    roi_callback = None
    
    def do_POST(self):
        """处理POST请求"""
        if self.path == '/ai':
            try:
                content_length = int(self.headers.get('Content-Length', 0))
                body = self.rfile.read(content_length)
                data = json.loads(body.decode('utf-8'))
                
                cmd = data.get('cmd')
                
                if cmd == 'AiSetRgbRoi':
                    # 处理设置ROI命令
                    xmin = float(data.get('xmin', 0.0))
                    ymin = float(data.get('ymin', 0.0))
                    xmax = float(data.get('xmax', 1.0))
                    ymax = float(data.get('ymax', 1.0))
                    
                    if self.roi_callback and callable(self.roi_callback):
                        success = self.roi_callback(xmin, ymin, xmax, ymax)
                        response = {
                            'success': success,
                            'message': 'ROI已设置' if success else 'ROI设置失败',
                            'roi': [xmin, ymin, xmax, ymax]
                        }
                    else:
                        response = {
                            'success': False,
                            'message': '回调函数未配置'
                        }
                else:
                    response = {
                        'success': False,
                        'message': f'未知命令: {cmd}'
                    }
                
                # 发送响应
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', len(json.dumps(response)))
                self.end_headers()
                self.wfile.write(json.dumps(response).encode('utf-8'))
                
            except json.JSONDecodeError:
                self.send_error(400, 'JSON解析失败')
            except Exception as e:
                logger.error(f"处理请求时出错: {e}")
                self.send_error(500, str(e))
        else:
            self.send_error(404, 'Not Found')
    
    def log_message(self, format, *args):
        """抑制默认日志输出"""
        pass


class HTTPServer:
    """HTTP服务器管理器"""
    
    def __init__(self, host='0.0.0.0', port=27739, roi_callback=None):
        """
        初始化HTTP服务器
        
        Args:
            host: 监听地址
            port: 监听端口
            roi_callback: ROI设置回调函数
        """
        self.host = host
        self.port = port
        self.roi_callback = roi_callback
        self.server = None
        self.server_thread = None
        
        # 设置回调函数
        AICommandHandler.roi_callback = roi_callback
    
    def start(self):
        """启动HTTP服务器"""
        try:
            self.server = BaseHTTPServer((self.host, self.port), AICommandHandler)
            print(f"HTTP服务器启动在 {self.host}:{self.port}")
            self.server.serve_forever()
        except Exception as e:
            print(f"HTTP服务器启动失败: {e}")
    
    def start_in_thread(self):
        """在新线程中启动服务器"""
        if self.server_thread is None or not self.server_thread.is_alive():
            self.server_thread = threading.Thread(target=self.start, daemon=True)
            self.server_thread.start()
    
    def stop(self):
        """停止HTTP服务器"""
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            print("HTTP服务器已关闭")
