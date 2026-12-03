@echo off
chcp 65001 >nul
title Toker-System 启动器
cd /d %~dp0
set PATH=%USERPROFILE%\tools\ffmpeg\bin;%PATH%

rem MinIO 凭据从 .env 读取，不在此文件硬编码
for /f "usebackq tokens=1,* delims==" %%a in (".env") do if "%%a"=="MINIO_ACCESS_KEY" set "MINIO_ROOT_USER=%%b"
for /f "usebackq tokens=1,* delims==" %%a in (".env") do if "%%a"=="MINIO_SECRET_KEY" set "MINIO_ROOT_PASSWORD=%%b"
if not defined MINIO_ROOT_PASSWORD echo [警告] .env 中未找到 MINIO_SECRET_KEY，MinIO 可能无法启动

echo [1/3] 启动 MinIO 对象存储...
start "toker-minio" /min cmd /c "set MINIO_ROOT_USER=%MINIO_ROOT_USER%&& set MINIO_ROOT_PASSWORD=%MINIO_ROOT_PASSWORD%&& %USERPROFILE%\minio\minio.exe server D:/minio-data --address 127.0.0.1:9000 --console-address 127.0.0.1:9001"

echo [2/3] 启动 API 服务 (端口 8300)...
start "toker-api" /min cmd /c ".venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8300"

echo [3/3] 启动后台任务 worker...
start "toker-worker" /min cmd /c ".venv\Scripts\python.exe -m app.worker"

echo.
echo 服务启动中，请等待约 10 秒后打开浏览器访问:
echo     http://localhost:8300
echo.
echo 演示账号: admin / yunying / sales01 / sales02
echo 演示密码: Demo-Toker-2026!
echo.
echo 前提: Docker Desktop 需已启动 (PostgreSQL 容器 toker-pg 会自动运行)
echo 关闭系统: 关闭三个弹出的命令行窗口即可 (toker-minio / toker-api / toker-worker)
echo.
timeout /t 8
