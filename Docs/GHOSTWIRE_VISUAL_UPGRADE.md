# NeoTokyo After Rain — Visual Upgrade (UE5.4.4)

This branch is for a **Ghostwire: Tokyo–inspired** atmosphere using original
Tokyo project content. No Ghostwire or Bethesda proprietary textures/assets
are copied. The micro-scene target is a wet, neon-lit Japanese street with
improved grading, reflection quality, and controllable PBR road wetness.

## Branch and workflow

Branch: `feature/ghostwire-tokyo-visual-upgrade`

The original `feature/neo-tokyo-optimization-foundation` remains intact.
The working scene, level, textures, and map packages are unchanged in Git
**until the UE5 Python scripts are actually executed on Windows**. GitHub does
not execute Unreal asset serialization.

This branch includes the proven *route concept* for the 3-minute wide-angle
CineCamera in `Tools/Cinematic/neo_tokyo_build_and_render.py`. It uses
the previously measured street bounds and a 20 mm lens. The new LookDev entry
injects MRQ profiles without changing the existing camera movement.

## One-click Windows workflow

1. In GitHub Desktop, switch to this new branch and pull changes.
2. Ensure Unreal Editor is closed.
3. Double-click `RUN_NeoTokyo_Ghostwire_Lookdev.cmd` from the repository root.
4. The runner automatically:
   - Opens Level2_Tokyo in UE5.4.4.
   - Adds/updates unbound `NT_Lookdev_AfterRain_PostProcess`.
   - Attempts to create and assign `M_NT_WetAsphalt_Lookdev` using road
     textures already owned by the project.
   - Saves the level and reports results to
     `Saved/NeoTokyoAudit/visual_upgrade_applied.json`.
   - Reopens UE5 using the existing 3-minute camera with MRQ overrides
     from `Tools/Visual/neo_tokyo_lookdev.py`.
   - Writes 4,320 PNG frames, then encodes the first 4,152 frames as a
     2:53 H.264 MP4 (24 FPS, 720p).
5. Video: `Saved/NeoTokyoRenders/Lookdev_*/NeoTokyo_AfterRain_2m53s.mp4`
6. After visually validating the film and asset changes, use GitHub Desktop
   to commit generated `.uasset` / `.umap` and World Partition External
   Actor packages to **this feature branch only**. Never commit `Saved/`,
   `Intermediate/`, `DerivedDataCache/`, or the render PNG sequence.

## What this pass does

- A controllable **PostProcessVolume** with Bloom intensity 0.30,
  exposure bias -0.5 and gentle vignette 0.24.
- **Cinematic MRQ profile**: Lumen Reflections quality 3, volumetric
  fog enabled, sharpening and bloom controls, conservative fog sampling
  on the 6 GB RTX 3060 Laptop.
- **Playable High profile** in `Config/DefaultScalability.ini`: lower
  reflection/fog budget, still retaining Lumen and emissive lighting.
- A first-pass **wet-asphalt PBR master** from existing street diffuse/normal
  textures. Its wetness controls roughness interpolation and does not
  add hardware ray tracing. If the street actor is unloaded, the asset is
  authored but **not automatically assigned**; the JSON report says so.

## Limitations and quality gates

This is **LookDev Pass 01**, not a claim that the project now matches a
finished AAA game. Existing geometry, oversized dark background blocks,
rain Niagara, puddle decals, storefront details, and nighttime sky are not
fully reconstructed yet.

- World Partition may leave the road actor unloaded; material assignment
  can be skipped. Inspect the JSON report. Do not claim wetness succeeded
  merely because a material was created.
- The PBR shader is a simple first pass. Do not expect varied standing-water
  puddles where no roughness mask exists.
- Changing an unbound PostProcessVolume modifies the original level **on
  this feature branch** when UE5 saves. This is intentional; back up local
  work and avoid merging before review.
- A duplicate `NT_Lookdev_AfterRain_PostProcess` is never created by reruns.
- Changes to Lumen reflections/fog may increase GPU time. Compare an
  equivalent fixed camera frame and use the previously measured ~19.55ms GPU
  only as an old Editor reference, not a packaged-game target.
- Target source assets well below 20 GiB; renders/cache are separate.
- FFmpeg must exist on PATH, in WinGet Links/Packages or be supplied via
  `FFMPEG_EXE`. This runner does not silently install binaries.
- This automation has not been run on the user's actual UE5.4.4 installation
  here; errors are reported in `Saved/Logs/L1.log`, the status JSON, and the
  lookdev report. Preserve the last successful cinematic assets.

## Next passes (not yet implemented)

- Pass 02: roughness masks/puddle decals and water ripple material.
- Pass 03: identify and repair black proxy blocks, background silhouettes.
- Pass 04: controlled Niagara rain/weather and night sky variation.
- Pass 05: performance validation, static shadow optimization and separate
  playable/cinematic profiles.

## Source API

Editor-created materials are built via Epic's `MaterialEditingLibrary`.
MRQ console variables are installed via
`MoviePipelineConsoleVariableSetting.add_or_update_console_variable()`.
Both are supported by the Unreal Engine 5.4 Python API.
