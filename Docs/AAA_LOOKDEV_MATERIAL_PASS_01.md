# AAA LookDev / Material Pass 01 (UE 5.4.4)

This work is isolated on **feature/aaa-lookdev-material-pass**, branched
from the working **feature/ghostwire-tokyo-visual-upgrade** pipeline.

## Changes committed

- `Tools/Visual/neo_tokyo_aaa_texture_pass.py`: conservatively identify
  imported BaseColor, Normal, Roughness/Metallic/AO/mask and Height textures
  from exact filename tokens. Apply sRGB and normal/mask compression corrections.
  Do not guess missing channels, reconstruct low-resolution data, alter
  original pixel files, or attempt to create better normal maps from bad bakes.
  Writes `Saved/NeoTokyoAudit/aaa_texture_pass.json`.
- `Tools/Visual/neo_tokyo_build_material_library.py`: creates four new
  **unassigned** PBR master material prototypes under
  `/Game/NeoTokyo/Materials/AAA` (UrbanSurface, Metal, AsphaltWet,
  GlassNeon) with physical roughness/metallic presets and a subtle
  procedural roughness breakup. Does **not** overwrite art assets or
  bulk-assign prototypes to unknown material slots.
  Writes `Saved/NeoTokyoAudit/aaa_material_library.json`.
- `Tools/Visual/neo_tokyo_apply_level_look.py`: automatic Phase 1
  integration with optional nonfatal diagnostics, slight reduction of
  overstrong Bloom (0.30 to 0.22), Exposure Bias (-0.5 to -0.32) and
  Vignette (0.24 to 0.17).
- `Tools/Visual/neo_tokyo_lookdev.py`: removes the non-existent
  `r.Lumen.Reflections.Quality` console variable reported in the supplied
  Unreal 5.4.4 render log. Keeps 1920x1080 and 1 spatial/1 temporal
  sample, dynamic resolution OFF and the existing 2:53 MP4.
- Existing camera, LevelSequence, collision, imported meshes, wet-asphalt
  shader and render/FFmpeg workflow remain untouched by source edits.

## Critical review requirement

GitHub commits only *scripts*. Running the headless Phase 1 UE pipeline
creates/modifies Unreal binary `.uasset` and external actor packages
on the local filesystem. Those generated binaries are NOT yet committed
by this workflow. Inspect GitHub Desktop Changes before committing them;
do not include thousands of render PNGs or Saved/ caches.

The texture script may skip unclassifiable naming conventions or maps
whose Unreal properties cannot be set. Review the report rather than
assuming every texture was corrected.

## How to run

1. Close Unreal Engine. In GitHub Desktop, switch to
   `feature/aaa-lookdev-material-pass` and pull.
2. Run the existing `RUN_NeoTokyo_Ghostwire_Lookdev.cmd` from repository root.
3. Inspect the newly generated video and:
   - `Saved/NeoTokyoAudit/aaa_texture_pass.json`
   - `Saved/NeoTokyoAudit/aaa_material_library.json`
   - `Saved/NeoTokyoAudit/visual_upgrade_applied.json`
   - `Saved/NeoTokyoAudit/asset_quality_audit.json`
4. Only commit generated Unreal asset changes after reviewing the scene.

## What this phase does not yet solve

It does **not** create true bevel topology, enhance low-resolution originals,
rebake bad normal maps, procedurally assign wear to every imported material,
or turn the prototype library into finished texture-based shader networks.
These require verified mesh and texture metrics plus targeted A/B lookdev
and are next steps, not completed features. No claim of AAA/PS5 quality is
made until comparison screenshots, memory use, FPS, and an independent
asset audit confirm improvements.

On 6 GB RTX 3060 Laptop, preserve the successful 1080p MRQ stability
configuration and avoid increasing sampling at the same time as materials.
