import subprocess, os, time, signal

# Check existing SSH connections to serveo
r = subprocess.run('netstat -ano', shell=True, capture_output=True, text=True)
serveo_conns = [l for l in r.stdout.split('\n') if '5.255.123.12:22' in l]
print("=== 现有的 serveo 连接 ===")
for c in serveo_conns:
    parts = c.split()
    pid = parts[-1]
    print(f"  PID={pid}")

# Kill ALL existing SSH processes
print("\n=== 清理旧 SSH 进程 ===")
subprocess.run('taskkill /f /im ssh.exe 2>nul', shell=True)
time.sleep(2)

# Verify port 5000 is running
r2 = subprocess.run('netstat -ano | findstr ":5000" | findstr "LISTEN"', shell=True, capture_output=True, text=True)
if r2.stdout.strip():
    print("✅ 服务器运行中")
else:
    print("❌ 服务器未运行")
    print("请先双击 start.bat 或运行 python app.py")

# Check SSH key exists
key_file = os.path.expanduser("~/.ssh/id_rsa_serveo")
if os.path.exists(key_file):
    print(f"✅ SSH密钥存在: {key_file}")
else:
    print("⚠️ SSH密钥不存在，请先双击 setup_tunnel.bat")
