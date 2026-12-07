# Level2_Tokyo repair pass — 2026-12-08

## Verified problem, not an assumption
Previously committed UE5 log includes:
- `FindPlayerStart: PATHS NOT DEFINED or NO PLAYERSTART with positive rating`.
- `SpawnActor failed because of collision at spawn location [X=0 Y=0 Z=0]` for the template FirstPerson Character.
- A loaded PlayerStart at (900,850,92.013) and one street component whose collision profile blocks Pawn.
The actual failure is **spawn selection/fallback to origin**, and the road's actual collision geometry is still unverified.

## Changes committed (code; pending UE Editor application)
1. `Tools/ue54_fix_playable_spawn.py`: creates a **level-specific** GameModeBase Blueprint with original FirstPerson pawn and sets the level's World Settings GameMode Override. Avoids modifying the FirstPerson template GameMode and global defaults.
2. `Tools/ue54_safe_street_collision.py`: duplicates Tokyo street StaticMesh into `/Game/NeoTokyo/Collision/`, configures Complex-As-Simple on the copy, and switches the loaded street actor to it. Original imported mesh remains unchanged. Complex collision is an interim solution for a static road, not final production collision.
3. `Tools/ue54_neon_bloom_balance.py`: creates a **separate removable** unbound postprocess actor to reduce bloom to 0.30. It does not claim to solve clipped emissive or adjust the lighting automatically.
4. `Tools/ue54_editor_visual_audit.py`: read-only JSON report of loaded meshes, missing material slots, large bounds, lights, and PlayerStart.

## Execution: one-time Editor actions
**BACK UP the entire project including Content/__ExternalActors__ first.**
- In GitHub Desktop pull `feature/neo-tokyo-optimization-foundation`.
- UE5.4.4: Open `Level2_Tokyo`, stop Play, load the street/PlayerStart World Partition cells. Enable Python Editor Script Plugin.
- Tools > Execute Python Script:
  1. `Tools/ue54_fix_playable_spawn.py`.
  2. `Tools/ue54_safe_street_collision.py`.
  3. `Tools/ue54_editor_visual_audit.py`.
  4. **Optional**, only to compare visuals: `Tools/ue54_neon_bloom_balance.py`.
- Review **World Settings > GameMode Override** and the collision-copy asset in the Content Browser. Confirm PlayerStart is physically above the road, not inside walls/vehicle/other mesh. If invalid, do not save.
- Save the Level after review. PIE: choose **Default Player Start**, not Current Camera Location. Test walking across the street.
- Review GitHub Desktop Changes: commit generated assets and map/external actor packages only after checking in UE Editor, excluding Saved/Intermediate.
- `Saved/NeoTokyoAudit/visual_scene_audit.json` is a plain JSON report. **Do not import it into Content Browser as a DataTable**.

## Visual repairs pending actual in-editor inspection
- **Black background blocks / unfinished building silhouettes**: requires actor identification and checking existing materials. Script reports large mesh bounds and missing material slots. DO NOT bulk-delete or hide unknown actors.
- **Neon blown out**: bloom pass is a conservative A/B candidate; emissive intensities/exposure still need inspection.
- **Sky and atmosphere inconsistency**: no destructive lighting changes in this patch.
- **Wet asphalt**: no new material has been applied yet; requires material authoring/validation.
- **Unfinished perimeter / empty world outside small scene**: requires intentional occluders, modular dressing and camera composition.
- **Collision for other buildings/props**: not yet validated. Don't enable high-cost collision across every mesh.

## Rollback
- GameMode: reset `World Settings > GameMode Override` to previous value (see `Saved/NeoTokyoAudit/playable_spawn_rollback.json`); delete new BP only once unused.
- Collision: reassign `/Game/MyAsset/Tokyo/TokyoStreet_UVremapping_Streets_ground` to the street actor and save; delete unused collision-copy asset in Content Browser.
- Bloom: delete actor `NT_NeonBloomBalance`.
- If any script errors: stop; share first Python traceback; never assume a failed run modified nothing.

## Acceptance checks
- GameMode selects the actual FirstPerson pawn at PlayerStart, without fallback spawn attempt (0,0,0).
- Pawn capsule remains on street while walking the intended traversable area.
- Collision is not accidentally covering interiors/empty off-map area.
- Two fixed camera angles before/after bloom pass; benchmark GPU ms and inspect reflections.
- No unassigned material slots on visible hero meshes.
- No unreviewed changes to original imported Tokyo assets.
- Keep source project below 20 GiB; initial target far lower.
