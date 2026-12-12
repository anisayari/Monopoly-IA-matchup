@echo off
setlocal
cd /d "%~dp0" || exit /b 1
title Monopoly IA - Port diagnostics
python cleanup_ports.py
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
