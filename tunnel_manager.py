# -*- coding: utf-8 -*-
"""
隧道管理器 - 后台运行 SSH 隧道，自动检测 URL
配合 Flask 使用，将公网地址写入文件供前端读取
"""
import subprocess
import threading
import re
import time
import os
import json
import signal

TUNNEL_INFO_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tunnel_info.json")
SSH_KEY = os.path.expanduser("~/.ssh/id_rsa_serveo")
process = None

def get_tunnel_url():
    """读取当前隧道 URL"""
    try:
        if os.path.exists(TUNNEL_INFO_FILE):
            with open(TUNNEL_INFO_FILE, "r") as f:
                data = json.load(f)
                return data.get("url", "")
    except Exception:
        pass
    return ""


def start_tunnel():
    """启动 SSH 隧道并检测 URL"""
    global process
    
    # 先杀旧进程
    stop_tunnel()
    time.sleep(1)
    
    # 构建 SSH 命令
    cmd = [
        "ssh", "-o", "StrictHostKeyChecking=no",
        "-o", "ServerAliveInterval=30",
        "-o", "ExitOnForwardFailure=yes",
        "-i", SSH_KEY,
        "-R", "smarttrader:80:localhost:5000",
        "serveo.net"
    ]
    
    try:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        
        # 在单独的线程中读取输出
        def read_output():
            url_pattern = re.compile(r"https?://[a-zA-Z0-9.-]+\.serveousercontent\.com")
            for line in process.stdout:
                print(f"[隧道] {line.strip()}")
                match = url_pattern.search(line)
                if match:
                    url = match.group(0)
                    with open(TUNNEL_INFO_FILE, "w") as f:
                        json.dump({"url": url, "time": time.time()}, f)
                    print(f"\n✅ 隧道已建立! 公网地址: {url}\n")
        
        thread = threading.Thread(target=read_output, daemon=True)
        thread.start()
        return True
    except Exception as e:
        print(f"❌ 隧道启动失败: {e}")
        return False


def stop_tunnel():
    """停止隧道"""
    global process
    if process:
        process.terminate()
        try:
            process.wait(timeout=5)
        except Exception:
            process.kill()
        process = None
    # 也杀掉其他 ssh 进程
    subprocess.run("taskkill /f /im ssh.exe 2>nul", shell=True)


if __name__ == "__main__":
    print("=" * 50)
    print("  SmartTrader 隧道管理器")
    print("=" * 50)
    print("  启动隧道到 serveo.net...")
    print("  (按 Ctrl+C 停止隧道)")
    print()
    
    if start_tunnel():
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n正在停止隧道...")
            stop_tunnel()
            print("隧道已停止")
    else:
        print("隧道启动失败，请检查网络连接")
