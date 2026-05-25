@echo off
chcp 65001 >nul
title SmartTrader 隧道配置工具

echo ============================================
echo  SmartTrader Web - 外网隧道自动配置
echo ============================================
echo.

:: 检查 SSH 密钥
set KEY_FILE=%USERPROFILE%\.ssh\id_rsa_serveo
if not exist "%KEY_FILE%" (
    echo [1/3] 生成 SSH 密钥...
    ssh-keygen -t rsa -b 2048 -f "%KEY_FILE%" -N "" -C "smarttrader" >nul 2>&1
    echo       ✅ 密钥已生成
) else (
    echo [1/3] SSH 密钥已存在 ✅
)

echo [2/3] 注册密钥到 serveo.net...
type "%KEY_FILE%.pub" | ssh -o StrictHostKeyChecking=no -p 2222 serveo.net 2>&1 | findstr /C:"registered"

echo.
echo [3/3] 启动隧道 (固定域名: smarttrader.serveo.net)...
echo.
echo   ⏳ 正在连接，请稍候...
echo   🔗 成功后访问: https://smarttrader.serveo.net
echo.
echo   💡 提示: 保持此窗口打开，关闭后隧道中断
echo.
ssh -o StrictHostKeyChecking=no -o ServerAliveInterval=30 -R smarttrader:80:localhost:5000 serveo.net

pause
