@echo off
setlocal EnableExtensions EnableDelayedExpansion
title NeoTokyo - Export 2m53s MP4 (no Unreal rendering)
cd /d "%~dp0"

rem Output precisely 173 seconds at 24 FPS (4152 frames).
rem Re-encode directly from original PNGs if available, preserving camera timing.
rem If the PNG sequence was removed, trim the most recent 3-min MP4 instead.
rem NEVER changes or deletes original videos, frames, or Unreal assets.
set "ROOT=%~dp0Saved\NeoTokyoRenders"
set "OUT_NAME=NeoTokyo_WideStreet_2m53s.mp4"
set "FRAME_COUNT=4152"
set "FPS=24"
set "FFMPEG_READY="

echo ============================================================
echo NeoTokyo - cut finished cinematic to 02:53
echo Unreal rendering NOT required.
echo ============================================================

if not exist "%ROOT%" (
  echo ERROR: Render folder does not exist: %ROOT%
  goto :failure
)
rem Find newest completed 3-minute render, not the old 24-second render.
for /f "delims=" %%D in ('dir /b /ad /o-n "%ROOT%" 2^>nul') do (
  if not defined RUN_FOLDER (
    if exist "%ROOT%\%%D\Frames\NT_0000.png" if exist "%ROOT%\%%D\Frames\NT_4151.png" (
      set "RUN_FOLDER=%ROOT%\%%D"
      set "USE_FRAMES=1"
    )
    if not defined RUN_FOLDER if exist "%ROOT%\%%D\NeoTokyo_WideStreet_3min.mp4" (
      set "RUN_FOLDER=%ROOT%\%%D"
      set "SOURCE_VIDEO=%ROOT%\%%D\NeoTokyo_WideStreet_3min.mp4"
    )
  )
)
if not defined RUN_FOLDER (
  echo ERROR: No 3-minute render found. Expected PNG NT_4151 or NeoTokyo_WideStreet_3min.mp4.
  goto :failure
)
set "OUTPUT_FILE=!RUN_FOLDER!\%OUT_NAME%"
if exist "!OUTPUT_FILE!" (
  echo The 02:53 video already exists:
  echo !OUTPUT_FILE!
  start "" explorer "!RUN_FOLDER!"
  pause
  exit /b 0
)

call :find_ffmpeg
if not defined FFMPEG_READY (
  echo ERROR: FFmpeg not found. Run the existing NeoTokyo CMD to install it.
  goto :failure
)
echo Source: !RUN_FOLDER!
echo Encoder: !FFMPEG_EXE!
echo Destination: !OUTPUT_FILE!
echo.

if defined USE_FRAMES (
  echo Using original PNG frames 0000..4151: exactly 173 seconds.
  "!FFMPEG_EXE!" -hide_banner -loglevel warning -y -framerate %FPS% -start_number 0 -i "!RUN_FOLDER!\Frames\NT_%%04d.png" -frames:v %FRAME_COUNT% -an -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -movflags +faststart "!OUTPUT_FILE!"
) else (
  echo Re-encoding from existing video: exact 173-second cutoff.
  "!FFMPEG_EXE!" -hide_banner -loglevel warning -y -i "!SOURCE_VIDEO!" -t 173 -map 0:v:0 -map 0:a? -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart "!OUTPUT_FILE!"
)
if errorlevel 1 (
  echo ERROR: FFmpeg failed. Original assets remain unchanged.
  if exist "!OUTPUT_FILE!" del /q "!OUTPUT_FILE!" >nul 2>nul
  goto :failure
)
if not exist "!OUTPUT_FILE!" (
  echo ERROR: MP4 was not created.
  goto :failure
)
for %%V in ("!OUTPUT_FILE!") do if %%~zV LSS 10240 (
  echo ERROR: MP4 output unexpectedly small.
  goto :failure
)
echo.
echo SUCCESS! 02:53 MP4 created:
echo !OUTPUT_FILE!
start "" explorer "!RUN_FOLDER!"
pause
exit /b 0

:find_ffmpeg
if defined FFMPEG_EXE (
  "%FFMPEG_EXE%" -version >nul 2>nul
  if not errorlevel 1 set "FFMPEG_READY=1"
)
if defined FFMPEG_READY exit /b
for /f "delims=" %%P in ('where ffmpeg.exe 2^>nul') do (
  if not defined FFMPEG_READY (
    set "FFMPEG_EXE=%%P"
    set "FFMPEG_READY=1"
  )
)
if defined FFMPEG_READY exit /b
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe" (
  set "FFMPEG_EXE=%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe"
  set "FFMPEG_READY=1"
)
if defined FFMPEG_READY exit /b
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Packages" (
  for /f "delims=" %%P in ('powershell -NoProfile -Command "$p=Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'; Get-ChildItem -LiteralPath $p -Directory -Filter 'Gyan.FFmpeg*' -ErrorAction SilentlyContinue | ForEach-Object {Get-ChildItem -LiteralPath $_.FullName -Recurse -File -Filter ffmpeg.exe -ErrorAction SilentlyContinue} | Select-Object -First 1 -ExpandProperty FullName"') do (
    if not defined FFMPEG_READY (
      set "FFMPEG_EXE=%%P"
      set "FFMPEG_READY=1"
    )
  )
)
exit /b

:failure
echo.
echo No existing MP4 or PNG was modified or deleted.
pause
exit /b 1
