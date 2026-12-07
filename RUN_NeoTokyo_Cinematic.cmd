@echo off
setlocal EnableExtensions
title NeoTokyo - UE5.4 Cinematic Render
cd /d "%~dp0"

set "PROJECT=%~dp0L1.uproject"
set "SCRIPT=%~dp0Tools\Cinematic\neo_tokyo_build_and_render.py"
if not exist "%PROJECT%" (
 echo ERROR: L1.uproject not found next to this launcher.
 pause
 exit /b 1
)
if not exist "%SCRIPT%" (
 echo ERROR: Cinematic Python script not found. Pull the latest GitHub branch.
 pause
 exit /b 1
)

rem The default engine directory can be overridden with UE_EDITOR_EXE.
if not defined UE_EDITOR_EXE if exist "C:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe" set "UE_EDITOR_EXE=C:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe"
if not defined UE_EDITOR_EXE if exist "D:\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe" set "UE_EDITOR_EXE=D:\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe"
if not defined UE_EDITOR_EXE if exist "D:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe" set "UE_EDITOR_EXE=D:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe"
if not defined UE_EDITOR_EXE set "UE_EDITOR_EXE=C:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe"
if not exist "%UE_EDITOR_EXE%" (
 echo ERROR: UnrealEditor.exe not found:
 echo %UE_EDITOR_EXE%
 echo Set the UE_EDITOR_EXE environment variable to your installed UE5.4.4 path.
 pause
 exit /b 2
)

rem Avoid two Editors and accidental project lock / VRAM exhaustion.
tasklist /FI "IMAGENAME eq UnrealEditor.exe" 2>nul | find /I "UnrealEditor.exe" >nul
if not errorlevel 1 (
 echo ERROR: Unreal Editor is already running. Close it before this render.
 pause
 exit /b 3
)

for /f %%T in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "RUN_ID=%%T"
if not defined RUN_ID (
 echo ERROR: Could not obtain a timestamp from PowerShell.
 pause
 exit /b 4
)

set "NEOTOKYO_OUTPUT_DIR=%~dp0Saved\NeoTokyoRenders\%RUN_ID%"
mkdir "%NEOTOKYO_OUTPUT_DIR%" 2>nul

echo ============================================================
echo   Neo Tokyo — one-click UE5.4 moving camera render
echo ============================================================
echo Project : %PROJECT%
echo Engine  : %UE_EDITOR_EXE%
echo Output  : %NEOTOKYO_OUTPUT_DIR%
echo Mode    : 24 seconds, 1280x720, 24 FPS
echo.
echo This runs Unreal Editor unattended with the Python automation.
echo Original Level2_Tokyo actors and meshes are not overwritten.
echo.

"%UE_EDITOR_EXE%" "%PROJECT%" /Game/Level2_Tokyo -ExecutePythonScript="%SCRIPT%" -log
set "UE_EXIT=%ERRORLEVEL%"

if not exist "%NEOTOKYO_OUTPUT_DIR%\pipeline_status.json" (
 echo ERROR: Unreal did not create its status file. See Saved\Logs\L1.log.
 pause
 exit /b 5
)

powershell -NoProfile -Command "$j=Get-Content -Raw '%NEOTOKYO_OUTPUT_DIR%\pipeline_status.json' | ConvertFrom-Json; Write-Host ('Unreal stage: ' + $j.stage); if ($j.stage -ne 'render_finished' -or -not $j.success) {exit 1}"
if errorlevel 1 (
 echo ERROR: Movie Render Queue did not report success.
 echo Inspect pipeline_status.json and Saved\Logs\L1.log.
 pause
 exit /b 6
)
if not "%UE_EXIT%"=="0" (
 echo WARNING: Unreal exited with code %UE_EXIT%; checking actual frame output.
)

if not exist "%NEOTOKYO_OUTPUT_DIR%\Frames\NT_0000.png" (
 echo ERROR: Expected first PNG NT_0000.png not found. See Frames folder for names.
 pause
 exit /b 7
)

rem FFmpeg should already be on PATH, or FFMPEG_EXE may point to ffmpeg.exe.
if not defined FFMPEG_EXE set "FFMPEG_EXE=ffmpeg"
"%FFMPEG_EXE%" -version >nul 2>nul
if errorlevel 1 (
 echo ============================================================
 echo Frames were rendered, but ffmpeg was not found.
 echo Install ffmpeg or set FFMPEG_EXE; then encode Frames\NT_%%04d.png.
 echo Output frames: %NEOTOKYO_OUTPUT_DIR%\Frames
 echo ============================================================
 pause
 exit /b 8
)

"%FFMPEG_EXE%" -hide_banner -loglevel warning -y -framerate 24 -start_number 0 -i "%NEOTOKYO_OUTPUT_DIR%\Frames\NT_%%04d.png" -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -movflags +faststart "%NEOTOKYO_OUTPUT_DIR%\NeoTokyo_Flythrough.mp4"
if errorlevel 1 (
 echo ERROR: ffmpeg encoding failed. PNG frames are preserved.
 pause
 exit /b 9
)

echo.
echo SUCCESS! MP4 created:
echo %NEOTOKYO_OUTPUT_DIR%\NeoTokyo_Flythrough.mp4
start "" explorer "%NEOTOKYO_OUTPUT_DIR%"
pause
exit /b 0
