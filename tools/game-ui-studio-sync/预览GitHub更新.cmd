@echo off
chcp 65001 >nul
call "%~dp0一键更新.cmd" --github --dry-run %*
