@echo off
title 视觉回归测试平台-后端 8002
cd /d "%~dp0backend"

echo ============================================
echo   后端服务启动中：http://127.0.0.1:8002
echo   本窗口请保持开启（Ctrl+C 停止服务）
echo ============================================

if not exist ".venv\Scripts\python.exe" (
  echo [错误] 未找到 backend\.venv 虚拟环境，请先运行 start.bat 完成首次初始化。
  pause
  exit /b 1
)

.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8002 --reload

echo.
echo [后端] 进程已退出。如上方有报错，常见原因：
echo   1. 8002 端口被占用 —— 运行 stop.bat 后重试
echo   2. 依赖缺失 —— 重新运行 start.bat 自动安装
pause
