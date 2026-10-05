@echo off
cd /d "%~dp0"

echo ============================================
echo   视觉回归测试平台 启动
echo   前端 http://localhost:5173
echo   后端 http://127.0.0.1:8002
echo ============================================

rem [1/3] 首次初始化：仅在虚拟环境不存在时创建并安装依赖
if not exist "backend\.venv\Scripts\python.exe" (
  echo [初始化] 创建后端虚拟环境（需要已安装 Python 3.11+ 并加入 PATH）...
  python -m venv backend\.venv
  if errorlevel 1 (
    echo [错误] python 不可用，请安装 Python 后重试。
    pause
    exit /b 1
  )
  backend\.venv\Scripts\python.exe -m pip install -q -r backend\requirements.txt
)

rem [2/3] 清理残留的旧进程，避免端口占用导致启动失败
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8002" ^| findstr "LISTENING"') do taskkill /PID %%a /F >nul 2>&1
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":5173" ^| findstr "LISTENING"') do taskkill /PID %%a /F >nul 2>&1

rem [3/3] 用独立脚本分别拉起前后端（报错会显示在各自窗口并暂停，方便查看）
start "后端-8002" "%~dp0start_backend.bat"
timeout /t 2 >nul
start "前端-5173" "%~dp0start_frontend.bat"

echo.
echo 两个新窗口已打开（后端-8002 / 前端-5173），请勿关闭。
echo 浏览器访问：http://localhost:5173
echo 演示账号：li_test/test123（测试工程师） zhang_dev/dev123（前端开发） zhao_lead/lead123（测试 Lead）
echo.
pause
