# MRQ crash recovery — 2026-12-08 (UE 5.4.4)

## Evidence from user screenshot

The 1080p, 2-spatial-sample Movie Render Queue run crashed around
frame **1776 / 4320 (41%)**. Crash Reporter showed:

```text
Assertion failed:
NextDynamicResolutionState.IsValid() || IsRunningCommandlet() ||
IsRunningDedicatedServer()
[Engine/Source/Runtime/Engine/Classes/Engine/Engine.h, line 1893]
```

This assertion implicates the dynamic-resolution state during rendering.
It is **not proof** of VRAM exhaustion or a specific UE bug root cause.
The run did not complete and should not be treated as an FFmpeg failure.

## Emergency mitigation committed

1. `Config/DefaultEngine.ini`: add
   `[SystemSettings] r.DynamicRes.OperationMode=0`.
   This disables dynamic resolution at engine startup, before MRQ/PIE.
2. `Tools/Visual/neo_tokyo_lookdev.py`:
   - Set `r.DynamicRes.OperationMode=0` again as an MRQ job override.
   - Keep **1920x1080** output for sharper images.
   - Reduce spatial samples from **2 to 1**, temporal samples stay **1**.
   - Reduce cinematic streaming pool from 1400 to 1100 MiB on the 6 GB GPU.
3. No changes to camera animation, 20 mm lens, material assets, scene geometry,
   24 FPS, or 2:53 final export.

## Run and verification

1. Close UE and Crash Reporter, then Pull the feature branch in GitHub Desktop.
2. Start `RUN_NeoTokyo_Ghostwire_Lookdev.cmd`. Do not launch another UE editor.
3. If it completes, verify `NeoTokyo_AfterRain_2m53s.mp4` and inspect the
   actual rendered image, not the low-quality MRQ progress preview.
4. If it crashes again, **do not blindly rerun**. Copy or commit:
   - `Saved/NeoTokyoRenders/Lookdev_*/phase2_unreal.log`,
   - `Saved/NeoTokyoRenders/Lookdev_*/pipeline_status.json`,
   - `Saved/Crashes/<crash-id>/CrashContext.runtime-xml` (when present).
   The crash reporter diagnostics may be under Windows local appdata.
   Review for a consistent assertion versus device-removed or GPU-memory errors.

## Fallback (not yet auto-applied)

If 1080p with dynamic resolution disabled still crashes, revert **cinematic only**
to the previously successful **1280x720 / 1-sample** profile for isolation.
Once stable, try a separate 1080p test with the same fixed resolution rather
than increasing multiple expensive settings simultaneously.

The mitigation is committed and source-reviewed, not executed on the user's
actual RTX 3060 laptop. This does not certify the underlying engine assertion
is fixed. Original PNG frames remain untouched by the launcher.
