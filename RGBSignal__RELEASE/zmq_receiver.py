# -*- coding: utf-8 -*-
"""
ZMQ数据接收模块
用于接收TaskRGBSignal通过LogServer发送的信号数据
"""

import zmq
import struct
import json
import sys
import os

# 添加ODV路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'ODV'))

try:
    from Configure import mapType2Desc
except ImportError:
    print("警告：无法导入Configure，使用默认信号映射")
    mapType2Desc = {}


def convertData(message):
    """字节序转换"""
    idata = bytearray()
    for i in range(len(message)):
        idata.append(message[len(message) - 1 - i])
    return bytes(idata)


class ZMQReceiver:
    def __init__(self, host="192.168.88.10", port=31679):
        """初始化ZMQ订阅者"""
        self.host = host
        self.port = port
        self._context = zmq.Context()
        self._subscriber = self._context.socket(zmq.SUB)
        self._subscriber.connect('tcp://{}:{}'.format(self.host, self.port))
        self._subscriber.setsockopt(zmq.SUBSCRIBE, b"")
        self._subscriber.setsockopt(zmq.RCVTIMEO, 1000)  # 1秒超时
        print(f"ZMQ连接到 {host}:{port}")
    
    def receive_message(self):
        """
        接收并解析一条消息
        消息格式：ID (4字节) + 时间戳 (8字节) + 值 (8字节)
        """
        try:
            recv_id = False
            recv_ts = False
            recv_val = False
            name = ''
            ts = 0
            val = 0
            
            for i in range(3):
                try:
                    message = self._subscriber.recv()
                except zmq.error.Again:
                    return {'success': False}
                
                if len(message) == 4:
                    # 接收信号ID
                    signal_id = struct.unpack('i', convertData(message))[0]
                    if signal_id in mapType2Desc:
                        name = mapType2Desc[signal_id]
                    else:
                        name = f"SIGNAL_{signal_id}"
                    recv_id = True
                elif len(message) == 8:
                    # 接收8字节浮点数
                    v = struct.unpack('d', convertData(message))[0]
                    if not recv_id:
                        print('接收ID异常！')
                        break
                    elif not recv_ts:
                        ts = v
                        recv_ts = True
                    else:
                        val = v
                        recv_val = True
                        break
            
            if recv_val and recv_id and recv_ts:
                return {
                    'success': True,
                    'name': name,
                    'signal_id': signal_id,
                    'ts': ts,  # 毫秒
                    'val': val
                }
            else:
                return {'success': False}
        
        except zmq.error.Again:
            return {'success': False}
        except Exception as e:
            print(f"ZMQ接收异常: {e}")
            return {'success': False}
    
    def close(self):
        """关闭连接"""
        self._subscriber.close()
        self._context.term()
