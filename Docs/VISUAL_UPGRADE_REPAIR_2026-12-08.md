# Visual Upgrade repair — based on committed Unreal log (2026-12-08)

## What the actual project log proved

From the committed `Saved/Logs/L1.log`, the 14:45:55 LookDev session:
- Started Unreal Engine 5.4.4 and executed `neo_tokyo_apply_level_look.py`.
- Loaded `/Game/Level2_Tokyo` successfully.
- Created a PostProcessVolume and configured Bloom=0.30,
  ExposureBias=-0.5, Vignette=0.24.
- Successfully serialized `M_NT_WetAsphalt_Lookdev.uasset`.
- Logged `material created but not assigned; found 0 loaded street components`.
- Saved the level and reported `NEOTOKYO LOOKDEV: saved`.
- Unreal Editor shut down cleanly.

Therefore the screenshot containing `stage: starting` was an *in-progress
snapshot*, **not proof** of failed execution. The material was authored but
was not applied to the road.

## Changes committed in this repair

- `neo_tokyo_wet_asphalt.py`: find the loaded road by actor label, original
  imported mesh, or collision-copy mesh; if absent, request only its World
  Partition actor GUID, then search again. Report descriptor count and
  whether assignment succeeded.
- `neo_tokyo_apply_level_look.py`: load any previously stored lookdev PP
  actor descriptor instead of duplicating it on rerun; save the level and
  dirty packages through UE5.4 `LevelEditorSubsystem`.
- `run_lookdev.ps1`: report material assignment status and **do not start
  the expensive 4,320-frame cinematic** if the road still has no wet material.

## Execution

1. Switch GitHub Desktop to
   `feature/ghostwire-tokyo-visual-upgrade`, pull the latest commits.
2. Close Unreal Editor.
3. Double-click `RUN_NeoTokyo_Ghostwire_Lookdev.cmd`.
4. The resulting `Saved/NeoTokyoAudit/visual_upgrade_applied.json` must contain
   `material.result == "assigned"` before Phase 2 starts.
5. The per-run `Saved/NeoTokyoRenders/Lookdev_*/phase1_diagnostics.json`
   contains the status, result and possible World Partition lookup failure.
6. Only after visual verification, commit generated `.uasset`,
   `.umap` and `Content/__ExternalActors__/` updates on this feature branch.

No Unreal UI edits are required. No claim is made that the upgraded MP4 has
already rendered in this environment.

## Guardrails

- Original imported Tokyo textures and meshes are never deleted.
- If the road descriptor lookup fails or finds ambiguous actors, the
  project is not assigned to a random mesh.
- Existing lookdev PP actors are reused rather than duplicated.
- Material assignment is attempted only when exactly one loaded road
  component and one material slot are present.
- The script will skip cinematic rendering if wet asphalt is still unassigned.
- User-produced logs, material assets and external actor packages from the
  recent commit have been preserved on the branch.
