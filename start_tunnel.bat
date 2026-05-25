@echo off
chcp 65001 >nul
echo ============================================
echo  SmartTrader Web - SSH 隧道启动工具
echo ============================================
echo.
echo 正在启动隧道到 localhost.run...
echo.

:: 终止旧隧道
taskkill /f /im ssh.exe 2>nul >nul

:: 启动新隧道
ssh -o StrictHostKeyChecking=no -o ServerAliveInterval=30 -o ExitOnForwardFailure=yes -R 80:localhost:5000 nokey@localhost.run

echo.
echo 隧道已断开。
pause
