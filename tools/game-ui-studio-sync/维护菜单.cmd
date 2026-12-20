@echo off
setlocal
chcp 65001 >nul
title Game UI Studio - Maintenance
python -B -X utf8 "%~dp0menu.py"
set "code=%errorlevel%"
if not "%code%"=="0" if not defined STUDIO_NO_PAUSE pause
exit /b %code%
