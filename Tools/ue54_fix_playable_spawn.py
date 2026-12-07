# -*- coding: utf-8 -*-
"""UE5.4 Editor ONLY: fix Level2_Tokyo's failed GameMode PlayerStart selection.

The committed PIE log reports a failed pawn spawn at origin (0,0,0).
Creates a level-specific GameModeBase BP preserving FirstPerson Pawn.
Requires an OPEN Level2_Tokyo map and Editor mode, not PIE.
Does not auto-save world. Requires a local backup. UE Editor execution needed.
"""
import json
import os
import unreal

MAP_NAME = "Level2_Tokyo"
GM_PATH = "/Game/NeoTokyo/Gameplay/BP_NeoTokyoExploreGameMode"
PAWN_PATH = "/Game/FirstPerson/Blueprints/BP_FirstPersonCharacter"

world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
if not world or MAP_NAME not in world.get_path_name():
    raise RuntimeError("Open Level2_Tokyo in Editor (not PIE).")
assets = unreal.EditorAssetLibrary
pawn_cls = assets.load_blueprint_class(PAWN_PATH)
if not pawn_cls:
    raise RuntimeError("FirstPerson character blueprint missing: " + PAWN_PATH)
system = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
starts = [a for a in system.get_all_level_actors()
          if isinstance(a, unreal.PlayerStart)]
if len(starts) != 1:
    raise RuntimeError("Expected 1 loaded PlayerStart, found {}".format(len(starts)))
start_pos = starts[0].get_actor_location()
settings = world.get_world_settings()
old_mode = settings.get_editor_property("default_game_mode")
out = os.path.join(unreal.Paths.project_saved_dir(), "NeoTokyoAudit")
os.makedirs(out, exist_ok=True)
record = os.path.join(out, "playable_spawn_rollback.json")
if not os.path.isfile(record):
    with open(record, "w", encoding="utf-8") as fh:
        json.dump({"world": world.get_path_name(), "previous_game_mode": str(old_mode),
                   "player_start_cm": [start_pos.x, start_pos.y, start_pos.z],
                   "new_mode": GM_PATH}, fh, indent=2)

if not assets.does_asset_exist(GM_PATH):
    factory = unreal.BlueprintFactory()
    factory.set_editor_property("parent_class", unreal.GameModeBase)
    bp = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        "BP_NeoTokyoExploreGameMode", "/Game/NeoTokyo/Gameplay",
        unreal.Blueprint, factory)
    if not bp:
        raise RuntimeError("Failed to create GameMode Blueprint")
gm_cls = assets.load_blueprint_class(GM_PATH)
if not gm_cls:
    raise RuntimeError("Failed to load NeoTokyo GameMode generated class")
cdo = unreal.get_default_object(gm_cls)
cdo.set_editor_property("default_pawn_class", pawn_cls)
if not assets.save_asset(GM_PATH):
    raise RuntimeError("Could not save GameMode asset; not changing world settings")
settings.modify()
settings.set_editor_property("default_game_mode", gm_cls)
unreal.log("NEOTOKYO GAMEPLAY REPAIR: GameMode Override => " + GM_PATH)
unreal.log("NEOTOKYO GAMEPLAY REPAIR: FirstPerson pawn => " + PAWN_PATH)
unreal.log("NEOTOKYO GAMEPLAY REPAIR: PlayerStart => {}".format(start_pos))
unreal.log_warning("REVIEW World Settings, SAVE Level2_Tokyo, use Play > Default Player Start. Street collision is a separate issue.")
