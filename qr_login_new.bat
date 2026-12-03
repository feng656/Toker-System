@echo off
cd /d %~dp0
set PYTHONIOENCODING=utf-8
set TOKER_ACCOUNT_ID=4
set TOKER_ACCOUNT_LABEL=抖音新号
echo.
echo  ============================================
echo   Toker Douyin QR Login Helper (account: 抖音新号)
echo   Steps: scan QR - confirm on phone - drag slider in Chrome - auto import
echo   QR page: http://127.0.0.1:8310
echo  ============================================
echo.
start http://127.0.0.1:8310
.venv\Scripts\python.exe scripts\local_qr_login.py
echo.
echo  Done. If the import failed, run import_session.bat manually.
pause
