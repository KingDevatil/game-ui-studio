@echo off
setlocal
chcp 65001 >nul
title Game UI Studio - Update
python -B -X utf8 "%~dp0sync.py" %*
set "code=%errorlevel%"
if not defined STUDIO_NO_PAUSE pause
exit /b %code%
