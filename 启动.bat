@echo off
chcp 65001 >nul
title 微信语音下载组件
cd /d "%~dp0"

rem 优先使用本目录虚拟环境中的 python，否则用系统 python
set PY=
if exist "venv\Scripts\python.exe" (
    set "PY=venv\Scripts\python.exe"
) else (
    set "PY=python"
)

%PY% main.py
if errorlevel 1 (
    echo.
    echo ============================================
    echo 运行失败。首次使用请先安装依赖：
    echo   1. 双击运行  install.bat
    echo   2. 然后再双击本文件
    echo ============================================
    pause
)
