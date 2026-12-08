@echo off
setlocal EnableExtensions EnableDelayedExpansion
title NeoTokyo - 3 Minute Wide Cinematic + MP4
cd /d "%~dp0"

rem Unreal Engine 5.4.4 | 3 min | 1280x720 | 24 FPS | 4320 frames.
rem No manual Unreal UI actions required.
rem If a completed 4320-frame render exists with no MP4, encode it first.
rem To force a new render, set NEOTOKYO_FORCE_RENDER=1 externally.

set "PROJECT=%~dp0L1.uproject"
set "SCRIPT=%~dp0Tools\Cinematic\neo_tokyo_build_and_render.py"
set "RENDER_ROOT=%~dp0Saved\NeoTokyoRenders"
set "EXPECTED_FRAMES=4320"
set "LAST_FRAME=4319"
set "FPS=24"
set "VIDEO_NAME=NeoTokyo_WideStreet_3min.mp4"
set "FFMPEG_READY="
if not exist "%RENDER_ROOT%" mkdir "%RENDER_ROOT%"

echo ============================================================
echo  NEO TOKYO - 3 MIN WIDE-ANGLE MOVING CAMERA + MP4
echo ============================================================
echo Source: %PROJECT%
echo Frames: %EXPECTED_FRAMES% at %FPS% FPS, resolution 1280x720
echo.

rem Search newest-to-oldest for an unencoded complete 3-minute render.
rem Never reuse the previous 576-frame / 24-second cinematic.
if not "%NEOTOKYO_FORCE_RENDER%"=="1" (
  for /f "delims=" %%D in ('dir /b /ad /o-n "%RENDER_ROOT%" 2^>nul') do (
    if not defined REUSE_DIR (
      if exist "%RENDER_ROOT%\%%D\Frames\NT_0000.png" (
        if exist "%RENDER_ROOT%\%%D\Frames\NT_4319.png" (
          if not exist "%RENDER_ROOT%\%%D\%VIDEO_NAME%" (
            set "REUSE_DIR=%RENDER_ROOT%\%%D"
          )
        )
      )
    )
  )
)
if defined REUSE_DIR (
  set "NEOTOKYO_OUTPUT_DIR=!REUSE_DIR!"
  echo Found completed 3-minute frame sequence: !NEOTOKYO_OUTPUT_DIR!
  echo UE5 render is skipped; encoding directly to MP4.
  goto :encode
)

if not exist "%PROJECT%" (
  echo ERROR: Missing L1.uproject
  goto :failure
)
if not exist "%SCRIPT%" (
  echo ERROR: Missing Tools\Cinematic\neo_tokyo_build_and_render.py
  goto :failure
)

rem The default install location below matches the user's earlier screenshots.
if not defined UE_EDITOR_EXE if exist "C:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe" set "UE_EDITOR_EXE=C:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe"
if not defined UE_EDITOR_EXE if exist "D:\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe" set "UE_EDITOR_EXE=D:\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe"
if not defined UE_EDITOR_EXE if exist "D:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe" set "UE_EDITOR_EXE=D:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe"
if not defined UE_EDITOR_EXE (
  echo ERROR: UE5.4 UnrealEditor.exe not found. Set UE_EDITOR_EXE.
  goto :failure
)
if not exist "%UE_EDITOR_EXE%" (
  echo ERROR: Invalid UE_EDITOR_EXE: %UE_EDITOR_EXE%
  goto :failure
)

rem Do not open a second Editor for this 6GB GPU laptop.
tasklist /FI "IMAGENAME eq UnrealEditor.exe" 2>nul | find /I "UnrealEditor.exe" >nul
if not errorlevel 1 (
  echo ERROR: Unreal Editor is open. Close it before rendering.
  goto :failure
)

for /f %%T in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "RUN_ID=%%T"
if not defined RUN_ID (
  echo ERROR: Could not create timestamp.
  goto :failure
)
set "NEOTOKYO_OUTPUT_DIR=%RENDER_ROOT%\%RUN_ID%"
mkdir "%NEOTOKYO_OUTPUT_DIR%" 2>nul

echo.
echo Starting UE5.4 3-minute render...
echo Output: %NEOTOKYO_OUTPUT_DIR%
echo Keep the computer powered on; do not close Unreal during rendering.
rem GUI executable launches asynchronously from a .cmd; START /WAIT is
rem required so pipeline_status.json is checked AFTER Unreal exits.
rem Keep the editor log in this run's own output folder.
start "" /wait "%UE_EDITOR_EXE%" "%PROJECT%" /Game/Level2_Tokyo "-ExecutePythonScript=%SCRIPT%" "-abslog=%NEOTOKYO_OUTPUT_DIR%\unreal_cinematic.log" -log
set "UE_EXIT=%ERRORLEVEL%"
echo Unreal process exited with code %UE_EXIT%.
if not "%UE_EXIT%"=="0" (
  echo ERROR: Unreal returned a nonzero exit code.
  echo Inspect %NEOTOKYO_OUTPUT_DIR%\unreal_cinematic.log
  goto :failure
)

if not exist "%NEOTOKYO_OUTPUT_DIR%\pipeline_status.json" (
  echo ERROR: No pipeline_status.json found. Check Saved\Logs\L1.log.
  goto :failure
)
powershell -NoProfile -Command "$j=Get-Content -Raw -LiteralPath '%NEOTOKYO_OUTPUT_DIR%\pipeline_status.json' | ConvertFrom-Json; Write-Host ('Unreal stage: ' + $j.stage); if ($j.stage -ne 'render_finished' -or -not $j.success) { if ($j.message) { Write-Host ('Python error: ' + $j.message) -ForegroundColor Red }; if ($j.traceback) { Write-Host $j.traceback -ForegroundColor Red }; exit 1 }"
if errorlevel 1 (
  echo ERROR: Unreal Movie Render Queue did not complete.
  goto :failure
)
if not "%UE_EXIT%"=="0" echo WARNING: Unreal exit code %UE_EXIT%.
if not exist "%NEOTOKYO_OUTPUT_DIR%\Frames\NT_4319.png" (
  echo ERROR: Last frame NT_4319.png not found. Render may be incomplete.
  goto :failure
)

:encode
call :find_ffmpeg
if not defined FFMPEG_READY (
  echo ERROR: FFmpeg not found, and automatic installation unavailable.
  echo PNG frames remain safe and can be encoded when FFmpeg is installed.
  goto :failure
)
echo.
echo Encoding %EXPECTED_FRAMES% PNG frames to H.264 MP4...
echo Encoder: !FFMPEG_EXE!
"!FFMPEG_EXE!" -hide_banner -loglevel warning -y -framerate %FPS% -start_number 0 -i "%NEOTOKYO_OUTPUT_DIR%\Frames\NT_%%04d.png" -frames:v %EXPECTED_FRAMES% -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -movflags +faststart "%NEOTOKYO_OUTPUT_DIR%\%VIDEO_NAME%"
if errorlevel 1 (
  echo ERROR: FFmpeg encoding failed. PNG frames preserved.
  goto :failure
)
if not exist "%NEOTOKYO_OUTPUT_DIR%\%VIDEO_NAME%" (
  echo ERROR: No MP4 file created.
  goto :failure
)
for %%V in ("%NEOTOKYO_OUTPUT_DIR%\%VIDEO_NAME%") do (
  if %%~zV LSS 10240 (
    echo ERROR: MP4 output unexpectedly small.
    goto :failure
  )
)
echo.
echo SUCCESS: %NEOTOKYO_OUTPUT_DIR%\%VIDEO_NAME%
start "" explorer "%NEOTOKYO_OUTPUT_DIR%"
echo Render PNG files are preserved for review.
pause
exit /b 0

:find_ffmpeg
if defined FFMPEG_EXE (
  "%FFMPEG_EXE%" -version >nul 2>nul
  if not errorlevel 1 set "FFMPEG_READY=1"
)
if defined FFMPEG_READY exit /b 0
for /f "delims=" %%P in ('where ffmpeg.exe 2^>nul') do (
  if not defined FFMPEG_READY (
    set "FFMPEG_EXE=%%P"
    set "FFMPEG_READY=1"
  )
)
if defined FFMPEG_READY exit /b 0
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe" (
  set "FFMPEG_EXE=%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe"
  set "FFMPEG_READY=1"
)
if defined FFMPEG_READY exit /b 0
call :find_winget_package
if defined FFMPEG_READY exit /b 0

where winget.exe >nul 2>nul
if errorlevel 1 exit /b 0
echo FFmpeg missing; attempting Windows Package Manager installation...
winget install --id Gyan.FFmpeg -e --source winget --accept-source-agreements --accept-package-agreements --disable-interactivity
if errorlevel 1 echo WARNING: FFmpeg installation failed or was declined.
for /f "delims=" %%P in ('where ffmpeg.exe 2^>nul') do (
  if not defined FFMPEG_READY (
    set "FFMPEG_EXE=%%P"
    set "FFMPEG_READY=1"
  )
)
if defined FFMPEG_READY exit /b 0
call :find_winget_package
exit /b 0

:find_winget_package
if not exist "%LOCALAPPDATA%\Microsoft\WinGet\Packages" exit /b 0
rem PowerShell's double-quoted command avoids nested single-quote CMD parsing.
for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "$p=Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'; Get-ChildItem -Path $p -Recurse -Filter ffmpeg.exe -File -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName"`) do (
  if not defined FFMPEG_READY (
    set "FFMPEG_EXE=%%P"
    set "FFMPEG_READY=1"
  )
)
if defined FFMPEG_READY (
  "!FFMPEG_EXE!" -version >nul 2>nul
  if errorlevel 1 set "FFMPEG_READY="
)
exit /b 0

:failure
echo.
echo NeoTokyo did not produce the 3-minute MP4.
if defined NEOTOKYO_OUTPUT_DIR echo Output: %NEOTOKYO_OUTPUT_DIR%
echo Any completed frames were not deleted.
pause
exit /b 1
