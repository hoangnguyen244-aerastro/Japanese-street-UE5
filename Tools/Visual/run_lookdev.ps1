Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Write-Section([string]$Text) {
    Write-Host ""
    Write-Host "============================================================" -ForegroundColor DarkGray
    Write-Host $Text -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor DarkGray
}

function Try-EnsureGitBranch {
    param(
        [string]$RepoRoot,
        [string]$BranchName
    )

    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        Write-Warning "Git not found. Branch step skipped."
        return
    }

    Push-Location $RepoRoot
    try {
        $current = (git rev-parse --abbrev-ref HEAD 2>$null).Trim()

        if ($current -eq $BranchName) {
            Write-Host "Already on branch: $BranchName" -ForegroundColor Green
            return
        }

        $exists = (git branch --list $BranchName 2>$null)
        if ([string]::IsNullOrWhiteSpace($exists)) {
            Write-Host "Creating and switching to branch: $BranchName" -ForegroundColor Yellow
            git switch -c $BranchName | Out-Host
        }
        else {
            Write-Host "Switching to existing branch: $BranchName" -ForegroundColor Yellow
            git switch $BranchName | Out-Host
        }
    }
    catch {
        Write-Warning "Git branch switch/create failed. Continuing on current branch. Details: $($_.Exception.Message)"
    }
    finally {
        Pop-Location
    }
}

function Get-LatestRenderFolder {
    param([string]$RenderRoot)

    if (-not (Test-Path $RenderRoot)) {
        return $null
    }

    $folders = Get-ChildItem -Path $RenderRoot -Directory | Sort-Object LastWriteTime -Descending
    if ($folders.Count -eq 0) {
        return $null
    }

    return $folders[0].FullName
}

function Get-LatestMp4 {
    param([string]$FolderPath)

    if (-not $FolderPath) { return $null }
    if (-not (Test-Path $FolderPath)) { return $null }

    $mp4 = Get-ChildItem -Path $FolderPath -Filter *.mp4 -File | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($null -eq $mp4) { return $null }
    return $mp4.FullName
}

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot  = (Resolve-Path (Join-Path $ScriptDir "..\..")).Path
$ProjectPath = Join-Path $RepoRoot "L1.uproject"

if (-not (Test-Path $ProjectPath)) {
    throw "Project file not found: $ProjectPath"
}

$TargetBranch = "feature/neo-tokyo-weather-atmospherics-v1"
$RenderRoot   = Join-Path $RepoRoot "Saved\NeoTokyoRenders"
$TimeStamp    = Get-Date -Format "yyyyMMdd_HHmmss"
$OutputDir    = Join-Path $RenderRoot ("Lookdev_" + $TimeStamp)

if (-not (Test-Path $RenderRoot)) {
    New-Item -ItemType Directory -Path $RenderRoot | Out-Null
}
New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null

$Phase1Script = Join-Path $RepoRoot "Tools\Visual\neo_tokyo_weather_lookdev.py"
if (-not (Test-Path $Phase1Script)) {
    throw "Missing phase 1 Python script: $Phase1Script"
}

$RenderCmd = Join-Path $RepoRoot "RUN_NeoTokyo_Cinematic.cmd"
if (-not (Test-Path $RenderCmd)) {
    throw "Missing cinematic renderer entrypoint: $RenderCmd"
}

$UnrealEditor = $env:UE_EDITOR_EXE
if ([string]::IsNullOrWhiteSpace($UnrealEditor)) {
    $UnrealEditor = "C:\Program Files\Epic Games\UE_5.4\Engine\Binaries\Win64\UnrealEditor.exe"
}
if (-not (Test-Path $UnrealEditor)) {
    throw "UnrealEditor not found. Set UE_EDITOR_EXE or install UE 5.4 here: $UnrealEditor"
}

$Phase1Log  = Join-Path $OutputDir "phase1_unreal.log"
$DiagPath   = Join-Path $OutputDir "phase1_diagnostics.json"
$ProfileOut = Join-Path $OutputDir "visual_profile.json"

Write-Host "NeoTokyo Visual LookDev - UE5.4.4" -ForegroundColor White
Write-Host ""
Write-Host "This runs Unreal Editor automatically to add a lookdev PostProcessVolume," -ForegroundColor Gray
Write-Host "spawn volumetric atmosphere and optional weather Niagara systems," -ForegroundColor Gray
Write-Host "save Level2_Tokyo, then call your proven cinematic render pipeline." -ForegroundColor Gray
Write-Host ""

Write-Section "0) Git branch"
Try-EnsureGitBranch -RepoRoot $RepoRoot -BranchName $TargetBranch

Write-Section "1) Preparing environment"

$env:NT_REPO_ROOT      = $RepoRoot
$env:NT_OUTPUT_DIR     = $OutputDir
$env:NT_LEVEL_PATH     = "/Game/Level2_Tokyo"
$env:NT_TARGET_BRANCH  = $TargetBranch
$env:NT_WEATHER_PRESET = "urban_neon_rain"

$profile = @{
    profile_name        = "urban_neon_rain"
    branch              = $TargetBranch
    notes               = "Ghostwire-inspired rainy night atmosphere with haze, optional rain/mist/dust Niagara, cinematic post-process."
    level_path          = "/Game/Level2_Tokyo"
    target_duration_sec = 173
    target_frames       = 4152
    created_utc         = (Get-Date).ToUniversalTime().ToString("o")
    parameters          = @{
        fog_density          = 0.018
        fog_height_falloff   = 0.18
        volumetric_fog       = $true
        wind_strength        = 0.22
        wind_speed           = 0.35
        vignette_intensity   = 0.28
        bloom_intensity      = 1.10
        exposure_bias        = -0.40
        local_fog_volumes    = 4
        enable_optional_vfx  = $true
    }
}
$profile | ConvertTo-Json -Depth 10 | Set-Content -Path $ProfileOut -Encoding UTF8

Write-Host "Project : $ProjectPath"
Write-Host "Engine  : $UnrealEditor"
Write-Host "Output  : $OutputDir"
Write-Host "Profile : $ProfileOut"

Write-Section "2) Phase 1 - apply weather / atmospheric lookdev"
Write-Host "Running Unreal phase 1..."
Write-Host "Phase 1 Unreal log: $Phase1Log"

& $UnrealEditor `
    $ProjectPath `
    "/Game/Level2_Tokyo" `
    "-stdout" `
    "-FullStdOutLogOutput" `
    "-NoSplash" `
    "-Unattended" `
    "-NoSound" `
    "-ExecutePythonScript=$Phase1Script" `
    *>&1 | Tee-Object -FilePath $Phase1Log

if ($LASTEXITCODE -ne 0) {
    throw "Phase 1 Unreal exited with code $LASTEXITCODE. See $Phase1Log"
}

if (-not (Test-Path $DiagPath)) {
    throw "Phase 1 diagnostics not found: $DiagPath"
}

$diag = Get-Content $DiagPath -Raw | ConvertFrom-Json
if (-not $diag.success) {
    throw "Phase 1 reported failure. See $DiagPath and $Phase1Log"
}

Write-Host "Phase 1 succeeded." -ForegroundColor Green
Write-Host "Created / updated actors:" -ForegroundColor Green
foreach ($name in $diag.created_actor_labels) {
    Write-Host "  - $name"
}

if ($diag.optional_vfx_found -and $diag.optional_vfx_found.Count -gt 0) {
    Write-Host "Optional Niagara systems detected:" -ForegroundColor Green
    foreach ($item in $diag.optional_vfx_found.PSObject.Properties) {
        if ($item.Value) {
            Write-Host ("  - {0}: {1}" -f $item.Name, $item.Value)
        }
    }
}
else {
    Write-Host "No Niagara weather systems were auto-detected in /Game. Fallback atmospheric setup was still applied." -ForegroundColor Yellow
}

Write-Section "3) Phase 2 - run proven cinematic renderer"
Write-Host "Calling: $RenderCmd"
$BeforeLatest = Get-LatestRenderFolder -RenderRoot $RenderRoot

cmd /c "`"$RenderCmd`""
if ($LASTEXITCODE -ne 0) {
    throw "Cinematic renderer exited with code $LASTEXITCODE"
}

$AfterLatest = Get-LatestRenderFolder -RenderRoot $RenderRoot
$LatestMp4 = Get-LatestMp4 -FolderPath $AfterLatest

Write-Section "4) Completed"
Write-Host "LookDev folder : $OutputDir"
Write-Host "Latest render folder: $AfterLatest"

if ($LatestMp4) {
    Write-Host "Latest MP4: $LatestMp4" -ForegroundColor Green
}
else {
    Write-Host "No MP4 was found automatically in the latest render folder. Check the latest folder manually." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Recommended next Git steps:" -ForegroundColor Cyan
Write-Host "  git add ."
Write-Host "  git commit -m ""Add Ghostwire-style weather / atmosphere lookdev pipeline"""
Write-Host "  git push -u origin $TargetBranch"