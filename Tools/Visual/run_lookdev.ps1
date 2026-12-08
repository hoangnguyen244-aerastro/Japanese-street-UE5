# Windows PowerShell 5.1 — automated NeoTokyo After-Rain LookDev + cinematic.
# Launch via RUN_NeoTokyo_Ghostwire_Lookdev.cmd.
# Keeps the user's proven 180-second camera and renders an exact 2:53 MP4.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$uproject = Join-Path $root 'L1.uproject'
$camera = Join-Path $root 'Tools\Cinematic\neo_tokyo_build_and_render.py'
$lookScript = Join-Path $root 'Tools\Visual\neo_tokyo_apply_level_look.py'
$entry = Join-Path $root 'Tools\Visual\neo_tokyo_visual_entry.py'
$runRoot = Join-Path $root 'Saved\NeoTokyoRenders'

if (-not (Test-Path -LiteralPath $uproject)) { throw "Missing L1.uproject in $root" }
if (-not (Test-Path -LiteralPath $camera)) { throw 'Missing 3-minute camera source' }
$source = Get-Content -Raw -LiteralPath $camera
if ($source -notmatch 'DURATION_SECONDS\s*=\s*180') {
    throw 'Expected the tested 180-second cinematic Python script. Preserve your successful local 3-minute camera file.'
}
if (Get-Process -Name 'UnrealEditor' -ErrorAction SilentlyContinue) {
    throw 'Please close Unreal Editor before automated look development.'
}

# Force an ARRAY even when only one installation exists.
# PowerShell otherwise unwraps the single path into a scalar string:
# indexing [0] on that string returns just 'C' rather than the path!
$ueCandidates = @(@(
    $env:UE_EDITOR_EXE,
    'C:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe',
    'D:\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe',
    'D:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe'
) | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) })
if ($ueCandidates.Count -eq 0) { throw 'UE5.4 UnrealEditor.exe not found. Set UE_EDITOR_EXE.' }
$ue = [string]$ueCandidates[0]
if (-not (Test-Path -LiteralPath $ue -PathType Leaf)) {
    throw "Invalid Unreal executable path selected: $ue"
}
if (-not (Test-Path -LiteralPath $runRoot)) { New-Item -ItemType Directory -Force -Path $runRoot | Out-Null }
$runId = 'Lookdev_' + (Get-Date -Format 'yyyyMMdd_HHmmss')
$renderDir = Join-Path $runRoot $runId
New-Item -ItemType Directory -Force -Path $renderDir | Out-Null
$env:NEOTOKYO_OUTPUT_DIR = $renderDir

Write-Host '============================================================'
Write-Host 'NeoTokyo Ghostwire-inspired After Rain — automatic lookdev'
Write-Host '============================================================'
Write-Host "Project: $uproject"
Write-Host "Engine : $ue"
Write-Host "Output : $renderDir"
Write-Host 'Phase 1: saving look development PP volume in the current Git feature branch'
$applyReport = Join-Path $root 'Saved\NeoTokyoAudit\visual_upgrade_applied.json'
$diagnosticPath = Join-Path $renderDir 'phase1_diagnostics.json'
$engineLog = Join-Path $renderDir 'phase1_unreal.log'
if (Test-Path -LiteralPath $applyReport) { Remove-Item -LiteralPath $applyReport -Force }
$phaseStart = Get-Date
$phaseResult = [ordered]@{
  stage = 'unreal_editor_running'
  note = 'Unreal Editor is running; this is not yet a failure. The status will update after the UE process exits.'
  engine_path = $ue
  python_script = $lookScript
  engine_log = $engineLog
  started_at = $phaseStart.ToString('o')
}
$phaseResult | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $diagnosticPath -Encoding UTF8
if (-not (Test-Path -LiteralPath $lookScript -PathType Leaf)) {
  throw "LookDev Python source missing: $lookScript"
}
Write-Host "Phase 1 Unreal log: $engineLog"
# UnrealEditor.exe is a Windows GUI application. Invoking it with '&'
# returns before the editor executes the Python script under Windows PowerShell
# 5.1 (observed: 38 ms, null exit code). Start-Process -Wait waits for exit.
$phaseArgs = @(
    ('"' + $uproject + '"'),
    '/Game/Level2_Tokyo',
    ('"-ExecutePythonScript=' + $lookScript + '"'),
    ('"-abslog=' + $engineLog + '"'),
    '-log'
)
$phaseProcess = Start-Process -FilePath $ue -ArgumentList $phaseArgs -Wait -PassThru
$phaseResult['exit_code'] = $phaseProcess.ExitCode
$phaseResult['finished_at'] = (Get-Date).ToString('o')
$phaseResult['note'] = 'Unreal Editor process exited; report was checked after shutdown.'
if (-not (Test-Path -LiteralPath $applyReport)) {
  $phaseResult['stage'] = 'python_report_missing'
  if (Test-Path -LiteralPath $engineLog) {
    $lines = @(Get-Content -LiteralPath $engineLog -Tail 160 -ErrorAction SilentlyContinue)
    $phaseResult['log_tail'] = @($lines)
    $phaseResult['matches'] = @($lines | Where-Object {
      $_ -match '(LogPython|Error:|Fatal|Traceback|ExecutePythonScript|NEOTOKYO|LogPluginManager)'
    })
    Write-Host '--- Recent UE startup/Python errors ---' -ForegroundColor Yellow
    $phaseResult.matches | Select-Object -Last 25 | ForEach-Object { Write-Host $_ }
  } else {
    $phaseResult['log_tail'] = @('Unreal log file missing')
  }
  $phaseResult | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $diagnosticPath -Encoding UTF8
  throw "LookDev Python script did not create its first status marker. Upload $diagnosticPath for diagnosis."
}
$result = Get-Content -Raw -LiteralPath $applyReport | ConvertFrom-Json
$phaseResult['report_status'] = $result.status
$phaseResult['stage'] = if ($result.status -eq 'saved') { 'saved' } else { 'python_error' }
if ($result.message) { $phaseResult['message'] = [string]$result.message }
if ($result.material) {
    $phaseResult['material'] = $result.material
}
$phaseResult | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $diagnosticPath -Encoding UTF8
if ($result.status -ne 'saved') {
    throw ("LookDev editor pass failed in phase '" + $result.status + "': " + $result.message)
}
# Fail BEFORE starting a costly 4320-frame render if the material remains unused.
if ($result.material -and $result.material.result -notin @('assigned', 'already_assigned')) {
    $phaseResult['stage'] = 'material_not_assigned'
    $phaseResult | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $diagnosticPath -Encoding UTF8
    throw ("Level PostProcess saved, but wet asphalt was NOT assigned to the road (result: " +
           $result.material.result + "). No GPU render was started. See phase1_diagnostics.json.")
}
# Weather branch must actually configure its VFX before a 4320-frame job.
# The normal lookdev and wet asphalt validation above remain unchanged.
if ($env:NEOTOKYO_WEATHER -ne '0') {
    if (-not $result.weather -or $result.weather.status -ne 'configured') {
        $reason = if ($result.weather) {
            $result.weather | ConvertTo-Json -Depth 6 -Compress
        } else { 'Weather report missing from Phase 1' }
        $phaseResult['stage'] = 'weather_not_configured'
        $phaseResult['weather'] = $reason
        $phaseResult | ConvertTo-Json -Depth 8 |
            Set-Content -LiteralPath $diagnosticPath -Encoding UTF8
        throw ("Weather V1 did not configure any effects: " + $reason +
               ". No expensive MRQ render started. See Saved\\NeoTokyoAudit\\weather_v1_report.json.")
    }
    $phaseResult['weather'] = $result.weather
    $phaseResult | ConvertTo-Json -Depth 8 |
        Set-Content -LiteralPath $diagnosticPath -Encoding UTF8
    Write-Host ('Phase 1 weather effects: ' +
        ($result.weather.effects | ConvertTo-Json -Depth 5 -Compress))
}
Write-Host 'Phase 1 saved and wet asphalt assigned; continuing to render.'

Write-Host 'Phase 2: original moving camera, enhanced MRQ profile.'
$phase2Log = Join-Path $renderDir 'phase2_unreal.log'
$phase2Args = @(
    ('"' + $uproject + '"'),
    '/Game/Level2_Tokyo',
    ('"-ExecutePythonScript=' + $entry + '"'),
    ('"-abslog=' + $phase2Log + '"'),
    '-log'
)
$phase2Process = Start-Process -FilePath $ue -ArgumentList $phase2Args -Wait -PassThru
if ($phase2Process.ExitCode -ne 0) {
    throw "Phase 2 Unreal exited with code $($phase2Process.ExitCode). See $phase2Log"
}
$statusPath = Join-Path $renderDir 'pipeline_status.json'
if (-not (Test-Path -LiteralPath $statusPath)) { throw 'MRQ pipeline_status.json missing.' }
$status = Get-Content -Raw -LiteralPath $statusPath | ConvertFrom-Json
if ($status.stage -ne 'render_finished' -or -not $status.success) {
    $why = if ($status.message) { [string]$status.message } else { "Stage: $($status.stage)" }
    Write-Host ("Phase 2 failed: " + $why) -ForegroundColor Red
    if ($status.traceback) {
        Write-Host $status.traceback -ForegroundColor Red
    }
    throw ("MRQ render did not finish: " + $why +
           ". See $statusPath and $phase2Log")
}
$frames = Join-Path $renderDir 'Frames'
if (-not (Test-Path -LiteralPath (Join-Path $frames 'NT_4151.png'))) {
    throw 'Expected frame NT_4151.png (02:53) is missing.'
}

Write-Host 'Phase 3: encode the first 4152 frames to 02:53 H.264 MP4.'
$ffmpeg = $env:FFMPEG_EXE
if (-not $ffmpeg -or -not (Test-Path -LiteralPath $ffmpeg)) {
    $cmd = Get-Command 'ffmpeg.exe' -ErrorAction SilentlyContinue
    if ($cmd) { $ffmpeg = $cmd.Source }
}
if (-not $ffmpeg -or -not (Test-Path -LiteralPath $ffmpeg)) {
    $link = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links\ffmpeg.exe'
    if (Test-Path -LiteralPath $link) { $ffmpeg = $link }
}
if (-not $ffmpeg -or -not (Test-Path -LiteralPath $ffmpeg)) {
    $packageDir = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages'
    if (Test-Path -LiteralPath $packageDir) {
        $found = Get-ChildItem -LiteralPath $packageDir -Directory -Filter 'Gyan.FFmpeg*' -ErrorAction SilentlyContinue |
            ForEach-Object { Get-ChildItem -LiteralPath $_.FullName -Recurse -Filter 'ffmpeg.exe' -File -ErrorAction SilentlyContinue } |
            Select-Object -First 1
        if ($found) { $ffmpeg = $found.FullName }
    }
}
if (-not $ffmpeg -or -not (Test-Path -LiteralPath $ffmpeg)) {
    Write-Warning 'FFmpeg missing; PNG frames preserved. Install FFmpeg, then encode later.'
    exit 8
}
$mp4 = Join-Path $renderDir 'NeoTokyo_AfterRain_2m53s.mp4'
$pattern = Join-Path $frames 'NT_%04d.png'
& $ffmpeg '-hide_banner' '-loglevel' 'warning' '-y' '-framerate' '24' '-start_number' '0' '-i' $pattern '-frames:v' '4152' '-c:v' 'libx264' '-preset' 'medium' '-crf' '18' '-pix_fmt' 'yuv420p' '-movflags' '+faststart' $mp4
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $mp4)) { throw 'MP4 encoding failed. PNG frames preserved.' }
if ((Get-Item -LiteralPath $mp4).Length -lt 10240) { throw 'MP4 unexpectedly small.' }
Write-Host "SUCCESS: $mp4"
Start-Process explorer.exe -ArgumentList $renderDir
