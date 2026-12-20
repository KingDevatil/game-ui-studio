@echo off
setlocal
chcp 65001 >nul
python -B -X utf8 "%~dp0sync.py" --restore --dry-run
if errorlevel 1 goto failed
choice /C YN /N /M "确认恢复上述目标到上次更新前？[Y/N] "
if not "%errorlevel%"=="1" exit /b 0
call "%~dp0一键更新.cmd" --restore
exit /b %errorlevel%
:failed
pause
exit /b 1
