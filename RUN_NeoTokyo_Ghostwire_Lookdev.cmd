@echo off
setlocal

cd /d "%~dp0"

echo ============================================================
echo NeoTokyo Visual LookDev - UE5.4.4
echo Ghostwire-inspired rainy atmosphere + weather pass
echo ============================================================
echo.
echo This script will:
echo   1) optionally switch/create a dedicated Git branch
echo   2) apply weather / atmosphere lookdev to Level2_Tokyo
echo   3) save the level
echo   4) run the proven cinematic renderer
echo.

powershell -ExecutionPolicy Bypass -File "%~dp0Tools\Visual\run_lookdev.ps1"
set ERR=%ERRORLEVEL%

if not "%ERR%"=="0" (
    echo.
    echo ERROR: LookDev pipeline exited with code %ERR%.
    pause
    exit /b %ERR%
)

echo.
echo SUCCESS: LookDev pipeline finished.
pause
exit /b 0