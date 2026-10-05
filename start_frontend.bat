@echo off
title 视觉回归测试平台-前端 5173
cd /d "%~dp0frontend"

echo ============================================
echo   前端服务启动中：http://localhost:5173
echo   本窗口请保持开启（Ctrl+C 停止服务）
echo ============================================

if not exist "node_modules" (
  echo [首次运行] 安装前端依赖...
  call npm install --no-audit --no-fund
)

call npm run dev

echo.
echo [前端] 进程已退出。如上方有报错，常见原因：
echo   1. 5173 端口被占用 —— 运行 stop.bat 后重试
echo   2. 依赖缺失 —— 删除 frontend\node_modules 后重跑
pause
