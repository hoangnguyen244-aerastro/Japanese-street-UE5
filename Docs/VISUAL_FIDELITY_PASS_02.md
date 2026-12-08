# Visual fidelity pass 02 — 1080p & asset quality audit

## Observed

The user's UE5.4.4 pipeline generated all 4,320 PNG frames and produced a
2:53 H.264 MP4. The preview and output looked blocky/flat and lacked architectural
microdetail, especially on facades, street dressing, and road surface.

This is **not proof** that the geometry itself has insufficient vertices.
A 720p source, a single-sample default MRQ job, roughness-only wet shader,
texture streaming, simplified meshes, and low-frequency texture detail can
all contribute. Increasing resolution improves raster/texture fidelity
but cannot manufacture missing vertices or topology.

The actual Git tree contains 9 imported building static meshes, street and
car meshes, and existing street BaseColor/Normal/Height/Roughness/AO textures.
Their *pixel dimensions* and the static meshes' *triangle counts* have not
yet been confirmed.

## Changes committed (render only, no source-asset replacement)

- Enhanced MRQ profile in `Tools/Visual/neo_tokyo_lookdev.py`:
  **1920 x 1080** instead of **1280 x 720**, **2 spatial samples** and
  **1 temporal sample**, anisotropy 16, texture pool 1400 MiB for cinematic
  rendering. Cinematic quality settings are injected into the existing job;
  the playable viewport settings are not changed.
- `Tools/Visual/neo_tokyo_asset_quality_audit.py` is a read-only audit:
  reports visible texture pixel dimensions, LOD counts, available triangle/
  vertex data, and Nanite flag if exposed by Unreal Python.
- The Phase 1 editor automation attempts this inventory after asset LookDev
  and saves it to `Saved/NeoTokyoAudit/asset_quality_audit.json`.
- Retains the 20 mm camera, 180-second animation, 24 FPS and
  **2:53 final MP4** (first 4,152 rendered frames).
- Does not upsample source mesh vertices, invent high-res textures, modify
  imported assets, or enable costly hardware ray tracing.

## Usage

Switch/Pull `feature/ghostwire-tokyo-visual-upgrade`, close Unreal,
double click `RUN_NeoTokyo_Ghostwire_Lookdev.cmd`. Check the cinematic
video and `Saved/NeoTokyoAudit/asset_quality_audit.json`.

A 1080p 2-sample 4,320-frame render requires more GPU time and disk space
than the prior 720p job; on RTX 3060 Laptop 6 GB, monitor GPU memory and
available space. Output/cache are not source-project sizes. The code has
been committed and source-reviewed, not tested on the user's actual system.

## Following pass, after audit

1. Prioritize visible building meshes with small LOD0 triangle counts.
2. Use Blender or other offline mesh generator scripts to add selective
   trim, window frame, pipes, cables, and storefront modular components.
3. Rebuild materials with texel density, packed roughness/wetness masks,
   height/normal detail, and puddles without oversaturating reflections.
4. Commit new imported UE `.uasset` outputs only after an unattended
   Unreal automation pass and a visual before/after comparison.
5. Benchmark separate playable 1080p and 1080p cinematic profiles.

Never claim this initial quality pass alone reaches Ghostwire: Tokyo.
