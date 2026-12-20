@echo off
setlocal
chcp 65001 >nul
set "STUDIO_SYNC_TARGET=%~dp0一键更新.cmd"
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new(); $target=Get-Item -LiteralPath $env:STUDIO_SYNC_TARGET; $desktop=[Environment]::GetFolderPath('DesktopDirectory'); if(-not $desktop){throw '无法定位当前用户的桌面'}; $file=Join-Path $desktop '更新游戏 UI 工作台.lnk'; $shell=New-Object -ComObject WScript.Shell; $link=$shell.CreateShortcut($file); if(Test-Path -LiteralPath $file){if($link.TargetPath -eq $target.FullName -and -not $link.Arguments){Write-Output '桌面快捷方式已指向本工具'; exit 0}; if([IO.Path]::GetFileName($link.TargetPath) -ne $target.Name -or $link.Arguments){throw '同名快捷方式已指向其他程序，未覆盖'}}; $link.TargetPath=$target.FullName; $link.WorkingDirectory=$target.DirectoryName; $link.Description='同步 Codex 和 Antigravity 游戏 UI 工作台'; $link.Save(); if($shell.CreateShortcut($file).TargetPath -ne $target.FullName){throw '快捷方式校验失败'}; Write-Output $file"
set "code=%errorlevel%"
if not defined STUDIO_NO_PAUSE pause
exit /b %code%
