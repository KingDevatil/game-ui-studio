@echo off
chcp 65001 >nul
call "%~dp0一键更新.cmd" --target skills --all-skills %*
