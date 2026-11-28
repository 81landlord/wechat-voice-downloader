@echo off
chcp 65001 >nul
title 下载 ffmpeg
cd /d "%~dp0"

echo ============================================
echo   下载并配置 ffmpeg（用于语音格式转换）
echo ============================================
echo.
echo 本脚本会从 gyan.dev 官方镜像下载 Windows 版 ffmpeg，
echo 解压后放到本程序的 bin 目录（程序会自动识别）。
echo 约需下载 80MB，请耐心等待...
echo.

set "FFMPEG_DIR=bin"
set "ZIP=%TEMP%\ffmpeg-release-essentials.zip"

if exist "%FFMPEG_DIR%\ffmpeg.exe" (
    echo [已检测到] bin\ffmpeg.exe 已存在，无需重复下载。
    goto :done
)

if not exist "%FFMPEG_DIR%" mkdir "%FFMPEG_DIR%"

echo [1/3] 正在下载 ffmpeg ...
powershell -NoProfile -Command "&{[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; try{Invoke-WebRequest -Uri 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip' -OutFile '%ZIP%' -UseBasicParsing}catch{Write-Host '下载失败，请检查网络后重试'; exit 1}}"
if errorlevel 1 goto :fail

echo [2/3] 正在解压 ...
powershell -NoProfile -Command "&{Expand-Archive -Path '%ZIP%' -DestinationPath '%TEMP%\ffmpeg_extract' -Force}"
if errorlevel 1 goto :fail

echo [3/3] 正在复制 ffmpeg.exe 到 bin 目录 ...
for /d %%d in ("%TEMP%\ffmpeg_extract\ffmpeg-*") do (
    copy /y "%%d\bin\ffmpeg.exe" "%FFMPEG_DIR%\ffmpeg.exe" >nul
)

rem 清理临时文件
del /q "%ZIP%" >nul 2>nul
rmdir /s /q "%TEMP%\ffmpeg_extract" >nul 2>nul

if exist "%FFMPEG_DIR%\ffmpeg.exe" (
    echo.
    echo [完成] ffmpeg 已就绪：%FFMPEG_DIR%\ffmpeg.exe
) else (
    goto :fail
)

:done
echo.
echo 现在可以双击「启动.bat」运行程序，语音即可转换为 MP3/WAV/M4A。
pause
exit /b 0

:fail
echo.
echo [失败] ffmpeg 下载或解压失败。
echo 可手动到 https://www.gyan.dev/ffmpeg/builds/ 下载
echo "ffmpeg-release-essentials.zip"，解压后把 bin\ffmpeg.exe
echo 放到本程序的 bin\ 目录即可。
pause
exit /b 1
