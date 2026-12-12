@echo off
setlocal
cd /d "%~dp0" || exit /b 1
cls
title Monopoly IA - Complete System
echo ================================================
echo              MONOPOLY IA SYSTEM
echo ================================================
echo.
echo Starting system initialization...
echo.

echo [1/8] Checking Python...
python --version || goto startup_failed
echo [2/8] Checking launcher files...
if not exist "cleanup_ports.py" goto startup_failed

:: Check calibration first
echo [3/8] Checking calibration...
python check_calibration.py >nul 2>&1
if %errorlevel% neq 0 goto ask_calibration
echo       [OK] Valid calibration found
goto check_terminal_mode

:ask_calibration
echo       [!] Calibration missing or invalid
echo.
echo Calibration is required for clicks to work properly.
choice /C YN /M "Run calibration now?"
if not errorlevel 2 goto run_calibration
echo Calibration skipped - Clicks might not work properly
goto check_terminal_mode

:run_calibration
echo.
echo Starting calibration...
python calibration\run_visual_calibration_complete.py
if %errorlevel% neq 0 (
    echo [!] Calibration failed or cancelled
    echo.
    choice /C YN /M "Continue anyway?"
    if errorlevel 2 exit /b 1
)

:check_terminal_mode
echo.
echo [4/8] Checking terminal options...

:: Check if Windows Terminal is available
where wt >nul 2>&1
if %errorlevel% equ 0 (
    echo [OK] Windows Terminal detected!
    echo.
    echo How would you like to start the services?
    echo [1] Integrated mode - All services in one window (recommended)
    echo [2] Classic mode - Separate windows
    echo [3] Minimal mode - Flask only (manual start for other services)
    echo.
    choice /C 123 /M "Your choice"
    if errorlevel 3 goto minimal_mode
    if errorlevel 2 goto classic_mode
    if errorlevel 1 goto integrated_mode
) else (
    echo Windows Terminal not found - using classic mode
    goto classic_mode
)

:integrated_mode
python cleanup_ports.py || goto startup_failed
echo.
echo [5/8] Starting services in integrated terminal...
echo.
echo Layout:
echo +------------------+------------------+
echo !      Flask       !    OmniParser    !
echo !      (5000)      !      (8002)      !
echo +------------------+------------------+
echo ! Monitor (Popups) ! AI Chat/Thoughts !
echo +------------------+------------------+
echo !         AI Actions (Context)        !
echo +-------------------------------------+
echo.

:: Get current directory without trailing backslash
set "SCRIPT_DIR=%~dp0"
set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"

:: Use OmniParser Official on port 8002
set OMNIPARSER_CMD=python omniparser_official_api.py

:: Windows Terminal with split panes
wt ^
  new-tab --title "Monopoly IA" ^
  cmd /k "cd /d \"%SCRIPT_DIR%\" && echo === FLASK SERVER === && python app.py" ^
  ; split-pane -V ^
  cmd /k "cd /d \"%SCRIPT_DIR%\" && echo === OMNIPARSER SERVER === && %OMNIPARSER_CMD%" ^
  ; split-pane -V ^
  cmd /k "cd /d \"%SCRIPT_DIR%\" && echo === DECISION SERVER === && python services\unified_decision_server.py" ^
  ;move-focus left ;move-focus left ; split-pane -H ^
  cmd /k "cd /d \"%SCRIPT_DIR%\" && echo === MONITOR (Popups) === && timeout /t 15 && python monitor_centralized.py" ^
  ; move-focus right ; split-pane -H ^
  cmd /k "cd /d \"%SCRIPT_DIR%\" && echo === AI CHAT + THOUGHTS === && python ai_chat_server.py" ^
  ; move-focus right ; split-pane -H ^
  cmd /k "cd /d \"%SCRIPT_DIR%\" && echo === AI ACTIONS (Game Context) === && python ai_actions_server.py"

goto open_browser

:classic_mode
python cleanup_ports.py || goto startup_failed
echo.
echo [5/8] Starting services in separate windows...

:: Start Flask
echo.
echo Starting Flask server...
start "Monopoly IA - Flask" cmd /k "python app.py"
timeout /t 3 >nul

:: Start OmniParser Official
echo Starting OmniParser Official...
start "Monopoly IA - OmniParser Official" cmd /k "python omniparser_official_api.py"
timeout /t 3 >nul

:: Start Decision Server
echo Starting AI Decision Server...
start "Monopoly IA - Decision Server" cmd /k "python services\unified_decision_server.py"
timeout /t 3 >nul

:: Start Monitor
echo Starting Monitor...
start "Monopoly IA - Monitor" cmd /k "python monitor_centralized.py"

:: AI Chat terminal
echo Starting AI Chat...
start "Monopoly IA - AI Chat" cmd /k "python ai_chat_server.py"

:: AI Actions terminal
echo Starting AI Actions terminal...
start "Monopoly IA - AI Actions" cmd /k "echo === AI ACTIONS (Game Context) === && timeout /t 15 && python ai_actions_server.py"

goto open_browser

:minimal_mode
python cleanup_ports.py --flask-only || goto startup_failed
echo.
echo [5/8] Starting minimal mode (Flask only)...
start "Monopoly IA - Flask" cmd /k "python app.py"
echo.
echo [i] You can start other services manually from the Admin panel
goto open_browser

:open_browser
echo.
echo [6/8] Opening web interface...
python cleanup_ports.py --wait-ui || goto startup_failed
start "" http://127.0.0.1:5000

echo.
echo [7/8] Auto-launch check...

:: Check if user wants auto-launch from a config file
if exist "config\autolaunch.txt" (
    echo [i] Auto-launch enabled
    echo.
    echo Waiting for Flask to be ready...
    timeout /t 5 >nul
    
    :: Launch Dolphin via Flask API
    echo Launching Dolphin automatically...
    curl --fail --silent --show-error --max-time 60 --noproxy "*" -X POST http://127.0.0.1:5000/api/dolphin >nul
    if not errorlevel 1 (
        echo [OK] Dolphin launched successfully!
    ) else (
        echo [!] Failed to auto-launch Dolphin
    )
) else (
    echo [i] Auto-launch disabled
    echo    To enable: Create file "config\autolaunch.txt"
)

echo.
echo [8/8] System ready!
echo.
echo ================================================
echo                SYSTEM READY!
echo ================================================
echo.
echo Services:
echo    - Flask UI: http://localhost:5000
echo    - OmniParser API: http://localhost:8002
echo    - AI Decision API: http://localhost:7000
echo    - Admin Panel: http://localhost:5000/admin
echo    - Monitoring: http://localhost:5000/monitoring
echo.
echo Next steps:
echo    1. Go to http://localhost:5000
echo    2. Click "Start Dolphin" to launch the game
echo    3. The AI will handle popups automatically!
echo.
echo Tips:
echo    - Use Ctrl+C to stop services
echo    - Check Admin panel for system status
echo    - Run calibration if clicks don't work
echo.
echo ================================================
echo.
pause
exit /b 0

:startup_failed
echo [!] Launch interrupted. Check the diagnostics above.
pause
exit /b 1
