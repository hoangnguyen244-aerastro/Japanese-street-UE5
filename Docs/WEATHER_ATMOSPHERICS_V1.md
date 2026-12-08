# NeoTokyo Weather / Atmospherics V1 — UE 5.4.4

**Branch:** `feature/neo-tokyo-weather-atmospherics-v1`  
**Parent:** `feature/aaa-lookdev-material-pass`

## Implemented in code (committed)

The existing, proven `RUN_NeoTokyo_Ghostwire_Lookdev.cmd` and
`Tools/Visual/run_lookdev.ps1` remain the launcher. New automatic weather
authoring is plugged into Phase 1 **before** the map save. Existing wet-asphalt,
AAA material lookdev and cinematics are preserved.

### Weather effects

| Effect | Implementation | Budget |
| --- | --- | --- |
| Light atmospheric fog | Reconfigure the **existing** ExponentialHeightFog actor and enable volumetric fog | 1 actor; no second global fog |
| Visible rain | Original 256×512 alpha PNG + scrolling unlit translucent material on 16 vertical low-cost cards | 16 StaticMeshActors |
| Steam / street mist | Separate original procedural alpha mask, slow scroll, 3 cards | 3 StaticMeshActors |
| Wind-borne dust | Sparse alpha flecks, gentle UV drift, 4 cards | 4 StaticMeshActors |
| Directional breeze | 1 WindDirectionalSource actor; rain/dust movement is controlled by material panning | 1 actor |

These are **animated, particle-like billboards**, not true Niagara
simulations. This is an intentional dependency-free first visual test:
the scene has no confirmed Niagara rain/smoke/dust systems yet.
`weather_v1_report.json` inventories possible Niagara assets without
attaching unverified systems.

All created actors have prefix `NTWX_V1_`; weather materials and imported
alpha textures are isolated under `/Game/NeoTokyo/Weather/V1`.
Original imported road/buildings, player collision, gameplay, and the camera
are not altered by the weather script. Steam and dust are deliberately faint.
No heavy storm, lightning, full-screen mist, or thousands of particles are used.

### Fog / camera / render

- Fog density: **0.012**, falloff **0.18**, start distance **120 cm**.
- Rain: **16** vertical translucent mesh cards following the previously
  measured street bounds and the PlayerStart lane.
- Reuse the **20 mm** moving camera and **1080p/24fps, 1 spatial sample**
  stable MRQ profile.
- The existing **2:53** MP4 trimming remains unchanged.
- Dynamic resolution remains disabled after the earlier UE5.4.4 crash.

## One-click workflow (no Unreal UI authoring)

1. Close Unreal Engine.
2. In GitHub Desktop choose
   `feature/neo-tokyo-weather-atmospherics-v1`, Fetch/Pull origin.
3. Double-click `RUN_NeoTokyo_Ghostwire_Lookdev.cmd` from the repository root.
4. Phase 1 writes
   `Saved/NeoTokyoAudit/weather_v1_report.json` and
   `Saved/NeoTokyoAudit/visual_upgrade_applied.json`.
5. **Before expensive MRQ**, the launcher requires weather.status
   `configured`, which means fog and rain card setup succeeded.
   A failed pass should show diagnostics; **do not start the render again
   without inspecting the error**.
6. If successful, the MP4 remains at
   `Saved/NeoTokyoRenders/Lookdev_*/NeoTokyo_AfterRain_2m53s.mp4`.

This tool has been committed and inspected at the source level, but
**has not been executed in Unreal Engine on your laptop**. Epic's experimental
UE5.4 Python asset API can vary by build/plugin, so partial
material/PNG import errors are reported rather than silently ignored.

## What to commit after running

Commit only if the visuals are satisfactory:
- New `.uasset` files in `Content/NeoTokyo/Weather/V1`.
- Updated level/external-actor asset packages created by Unreal.
- Any intentional `.uasset` changes produced by the existing material pass.

Do **not** commit `Saved/`, `Intermediate/`, `DerivedDataCache/`, or
thousands of `Frames/NT_*.png` files. The generated alpha PNG sources in
`Saved/NeoTokyoWeatherSources` can be regenerated deterministically; the
imported `.uasset` files are the actual Unreal textures.

## Review and rollback

Compare the earlier successful
`feature/aaa-lookdev-material-pass` video to this branch for:
- rain visibility and motion,
- whether haze hides signage,
- translucent card edges,
- lighting consistency and VRAM load,
- repeat run creates no duplicate VFX labels.

If the look is worse, do not merge. The parent branch keeps the original
stable video configuration. Revert any uncommitted generated Unreal assets
using GitHub Desktop **only after checking there are no unrelated edits**.

Set `NEOTOKYO_WEATHER=0` for diagnosing the launcher without running the
weather script, but this flag does not delete weather actors already saved
in the level. Rollback should be done by restoring the parent branch
or selectively removing `NTWX_V1_` actors in a future automated cleanup.

## Next visual iteration

Refine rain depth by camera testing. For true GPU particles, adopt Niagara
only after reviewing real systems/assets and their effect bounds. For
high-end storm weather, add local puddle ripples, water splash sprites,
and measured effect overdraw, not uncontrolled particle counts on a 6 GB GPU.
