@echo off
cd /d "%~dp0"
chcp 65001 >nul 2>&1
echo ============================================
echo   交付前验证门禁（自动拉起环境 + 测试 + 浏览器）
echo   用法：verify.bat            完整验证（服务未运行会自动启动）
echo          verify.bat --quick    跳过 pytest
echo          verify.bat --no-start 只检查不启动（CI 用）
echo          verify.bat --no-kill  不自动清理僵尸端口
echo          verify.bat --stop     停止本次启动的服务
echo ============================================

rem --stop 只需要日志台账，不要求虚拟环境存在
echo %1 | findstr /b /i "--stop" >nul && (
  backend\.venv\Scripts\python.exe verify.py %*
  goto :done
)

if not exist "backend\.venv\Scripts\python.exe" (
  echo [错误] 未找到 backend\.venv，请先运行 start.bat 完成首次初始化。
  goto :fail
)

backend\.venv\Scripts\python.exe verify.py %*
goto :done

:fail
set RC=1
echo.
echo [结果] 缺少运行环境，无法执行验证。
pause
exit /b %RC%

:done
set RC=%errorlevel%
echo.
if %RC%==0 (
  echo [结果] 全部通过，可以交付。
) else (
  echo [结果] 存在失败项，请先修复再交付（详见上方 FAIL 行）。
)
pause
exit /b %RC%