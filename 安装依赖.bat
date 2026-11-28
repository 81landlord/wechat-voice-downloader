@echo off
chcp 65001 >nul
title 安装依赖
cd /d "%~dp0"

echo 正在创建虚拟环境并安装依赖（首次约需 1-3 分钟）...
echo.

python -m venv venv
if errorlevel 1 (
    echo [错误] 未检测到 Python，请先安装 Python 3.9 及以上版本。
    pause
    exit /b 1
)

venv\Scripts\python.exe -m pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple
venv\Scripts\python.exe -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

echo.
echo 依赖安装完成！现在可以双击「启动.bat」运行程序。
pause
