@echo off
chcp 65001 >nul
title SmartTrader Web

echo ============================================
echo  🔥 SmartTrader Web v2.0 启动器
echo ============================================
echo.

:: 设置工作目录
cd /d "%~dp0"

:: 启动 Python 服务
echo [1/3] 启动数据服务...
start "SmartTrader-Server" /min python app.py

:: 等待服务启动
timeout /t 3 /nobreak >nul

:: 启动隧道（外网访问用）
echo [2/3] 启动外网隧道...
start "SmartTrader-Tunnel" /min python tunnel_manager.py

timeout /t 4 /nobreak >nul

:: 打开浏览器
echo [3/3] 打开浏览器...
start http://127.0.0.1:5000

:: 读取隧道 URL
set TUNNEL_URL=
if exist tunnel_info.json (
    for /f "tokens=2 delims=:" %%a in ('findstr "url" tunnel_info.json') do (
        set "TUNNEL_URL=%%a"
    )
)

echo.
echo  ✅ SmartTrader 已启动!
echo.
echo  📱 本机访问:   http://127.0.0.1:5000
echo  🌐 局域网访问: http://192.168.10.107:5000
echo.
if defined TUNNEL_URL (
    echo  📲 外网访问: %TUNNEL_URL:"=%
) else (
    echo  📲 外网隧道启动中... 稍等几秒刷新页面查看底部地址
)
echo.
echo  ⏹  关闭: 关闭此窗口后, 任务管理器结束 python.exe
echo.
pause
