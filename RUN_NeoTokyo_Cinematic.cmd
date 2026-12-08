@echo off
setlocal EnableExtensions EnableDelayedExpansion
title NeoTokyo - UE5.4 Cinematic Render + MP4
cd /d "%~dp0"

rem AUTOMATION: encode an existing 576-frame render first, otherwise render a
rem new sequence in UE5.4 and then make a H.264 MP4 automatically.
rem To force a fresh render instead, set NEOTOKYO_FORCE_RENDER=1.
set "PROJECT=%~dp0L1.uproject"
set "SCRIPT=%~dp0Tools\Cinematic\neo_tokyo_build_and_render.py"
set "RENDER_ROOT=%~dp0Saved\NeoTokyoRenders"
if not exist "%RENDER_ROOT%" mkdir "%RENDER_ROOT%"

echo ============================================================
echo NeoTokyo - 1 click UE5.4 moving camera and MP4 video
echo ============================================================
echo Project: %PROJECT%
echo.

rem Reuse newest completed 24-second PNG render that does not have an MP4.
rem This avoids rendering again just to create the requested video.
if not "%NEOTOKYO_FORCE_RENDER%"=="1" (
  for /f "delims=" %%D in ('dir /b /ad /o-n "%RENDER_ROOT%" 2^>nul') do (
    if not defined REUSE_DIR (
      if exist "%RENDER_ROOT%\%%D\Frames\NT_0000.png" if exist "%RENDER_ROOT%\%%D\Frames\NT_0575.png" if not exist "%RENDER_ROOT%\%%D\NeoTokyo_Flythrough.mp4" (
        set "REUSE_DIR=%RENDER_ROOT%\%%D"
      )
    )
  )
)
if defined REUSE_DIR (
  set "NEOTOKYO_OUTPUT_DIR=!REUSE_DIR!"
  echo Found existing 576-frame PNG render:
  echo !NEOTOKYO_OUTPUT_DIR!
  echo No Unreal rerender is needed.
  goto :encode
)

if not exist "%PROJECT%" (
  echo ERROR: L1.uproject was not found.
  goto :failure
)
if not exist "%SCRIPT%" (
  echo ERROR: Cinematic renderer not found. Pull the latest GitHub branch.
  goto :failure
)

rem Resolve Unreal Editor. UE_EDITOR_EXE can override the default paths.
if not defined UE_EDITOR_EXE if exist "C:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe" set "UE_EDITOR_EXE=C:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe"
if not defined UE_EDITOR_EXE if exist "D:\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe" set "UE_EDITOR_EXE=D:\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe"
if not defined UE_EDITOR_EXE if exist "D:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe" set "UE_EDITOR_EXE=D:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe"
if not defined UE_EDITOR_EXE (
  echo ERROR: UnrealEditor.exe for UE5.4 not found. Set UE_EDITOR_EXE.
  goto :failure
)
if not exist "%UE_EDITOR_EXE%" (
  echo ERROR: Unreal Editor missing at %UE_EDITOR_EXE%
  goto :failure
)
tasklist /FI "IMAGENAME eq UnrealEditor.exe" 2>nul | find /I "UnrealEditor.exe" >nul
if not errorlevel 1 (
  echo ERROR: Close Unreal Editor before rendering a new sequence.
  goto :failure
)

for /f %%T in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "RUN_ID=%%T"
if not defined RUN_ID (
  echo ERROR: Could not create timestamp for render directory.
  goto :failure
)
set "NEOTOKYO_OUTPUT_DIR=%RENDER_ROOT%\%RUN_ID%"
mkdir "%NEOTOKYO_OUTPUT_DIR%" 2>nul
echo.
echo Starting Unreal camera render at 1280x720, 24 FPS, 24 seconds...
"%UE_EDITOR_EXE%" "%PROJECT%" /Game/Level2_Tokyo -ExecutePythonScript="%SCRIPT%" -log
set "UE_EXIT=%ERRORLEVEL%"

if not exist "%NEOTOKYO_OUTPUT_DIR%\pipeline_status.json" (
  echo ERROR: Unreal did not write pipeline_status.json. See Saved\Logs\L1.log.
  goto :failure
)
powershell -NoProfile -Command "$j=Get-Content -Raw -LiteralPath '%NEOTOKYO_OUTPUT_DIR%\pipeline_status.json' | ConvertFrom-Json; Write-Host ('Unreal stage: ' + $j.stage); if ($j.stage -ne 'render_finished' -or -not $j.success) {exit 1}"
if errorlevel 1 (
  echo ERROR: Movie Render Queue did not complete successfully.
  goto :failure
)
if not "%UE_EXIT%"=="0" echo WARNING: Unreal exit code %UE_EXIT%.
if not exist "%NEOTOKYO_OUTPUT_DIR%\Frames\NT_0575.png" (
  echo ERROR: Missing last rendered PNG frame NT_0575.png.
  goto :failure
)

:encode
call :find_ffmpeg
if not defined FFMPEG_READY (
  echo ERROR: FFmpeg not available. PNG frames have not been deleted.
  echo You may install FFmpeg later and run this CMD again.
  goto :failure
)
echo.
echo Encoding H.264 MP4 using !FFMPEG_EXE!
"!FFMPEG_EXE!" -hide_banner -loglevel warning -y -framerate 24 -start_number 0 -i "%NEOTOKYO_OUTPUT_DIR%\Frames\NT_%%04d.png" -frames:v 576 -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -movflags +faststart "%NEOTOKYO_OUTPUT_DIR%\NeoTokyo_Flythrough.mp4"
if errorlevel 1 (
  echo ERROR: FFmpeg encoding failed. PNG frames are intact.
  goto :failure
)
if not exist "%NEOTOKYO_OUTPUT_DIR%\NeoTokyo_Flythrough.mp4" (
  echo ERROR: MP4 file not created.
  goto :failure
)
for %%V in ("%NEOTOKYO_OUTPUT_DIR%\NeoTokyo_Flythrough.mp4") do (
  if %%~zV LSS 10240 (
    echo ERROR: MP4 file size is suspiciously small.
    goto :failure
  )
)
echo.
echo SUCCESS! MP4:
echo %NEOTOKYO_OUTPUT_DIR%\NeoTokyo_Flythrough.mp4
start "" explorer "%NEOTOKYO_OUTPUT_DIR%"
echo Source frames have been kept for quality review.
pause
exit /b 0

:find_ffmpeg
rem Honor explicit FFMPEG_EXE override first.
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

rem First-time install using the official Windows Package Manager.
where winget.exe >nul 2>nul
if errorlevel 1 (
  echo WARNING: winget is unavailable. FFmpeg cannot be auto-installed.
  exit /b 0
)
echo FFmpeg not found. Installing Gyan.FFmpeg with winget...
winget install --id Gyan.FFmpeg -e --source winget --accept-source-agreements --accept-package-agreements --disable-interactivity
if errorlevel 1 echo WARNING: winget installation unsuccessful or declined.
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
exit /b 0

:find_winget_package
rem WinGet can install ffmpeg in a package folder without refreshing PATH.
if not exist "%LOCALAPPDATA%\Microsoft\WinGet\Packages" exit /b 0
for /f "delims=" %%P in ('powershell -NoProfile -Command "$r=Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'; $f=Get-ChildItem -LiteralPath $r -Directory -Filter 'Gyan.FFmpeg*' -ErrorAction SilentlyContinue | ForEach-Object {Get-ChildItem -LiteralPath $_.FullName -Recurse -File -Filter ffmpeg.exe -ErrorAction SilentlyContinue} | Select-Object -First 1 -ExpandProperty FullName; if($f){Write-Output $f}"') do (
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
echo NeoTokyo did not produce an MP4. Existing PNG frames are preserved.
if defined NEOTOKYO_OUTPUT_DIR echo Output: %NEOTOKYO_OUTPUT_DIR%
pause
exit /b 1
