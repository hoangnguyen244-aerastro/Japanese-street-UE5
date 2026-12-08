@echo off
setlocal
title NeoTokyo - After Rain Ghostwire-inspired Visual Upgrade
cd /d "%~dp0"
echo NeoTokyo Visual LookDev — UE5.4.4
echo.
echo This runs Unreal Editor automatically to add a lookdev PostProcessVolume,
echo rerender your proven 3-minute moving camera, then export a 2:53 MP4.
echo It edits Level2_Tokyo on THIS Git branch. Commit only after inspection.
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Tools\Visual\run_lookdev.ps1"
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
  echo.
  echo ERROR: LookDev pipeline exited with code %RESULT%.
  echo See Saved\Logs\L1.log and Saved\NeoTokyoAudit\visual_upgrade_applied.json.
  echo The PNG render folder, if created, has not been deleted.
)
pause
exit /b %RESULT%
