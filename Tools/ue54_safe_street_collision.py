# -*- coding: utf-8 -*-
"""UE5.4 Editor ONLY: make a reversible copy of the Tokyo street with collision.

Original Tokyo mesh is NEVER edited. Duplicated mesh is configured to use
Complex As Simple, then assigned only to the loaded street component.
Run with Level2_Tokyo open outside PIE. Manual Save Level and test required.
If the street mesh has multiple sections/complex collision disabled by LOD,
a more detailed mesh inspection may still be necessary.
"""
import os
import json
import unreal

STREET = "/Game/MyAsset/Tokyo/TokyoStreet_UVremapping_Streets_ground"
COPY = "/Game/NeoTokyo/Collision/SM_StreetsGround_Collision"
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
if not world or "Level2_Tokyo" not in world.get_path_name():
    raise RuntimeError("Open Level2_Tokyo outside Play before running")
assets = unreal.EditorAssetLibrary
source = assets.load_asset(STREET)
if not isinstance(source, unreal.StaticMesh):
    raise RuntimeError("Original street mesh not found; no changes made")
actor_api = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
targets = []
for actor in actor_api.get_all_level_actors():
    for component in actor.get_components_by_class(unreal.StaticMeshComponent):
        m = component.get_editor_property("static_mesh")
        if m and m.get_path_name().split(".")[0] == STREET:
            targets.append((actor, component))
if len(targets) != 1:
    raise RuntimeError("Need one loaded street component, found {}. Check World Partition.".format(len(targets)))

if not assets.does_asset_exist(COPY):
    assets.make_directory("/Game/NeoTokyo/Collision")
    if not assets.duplicate_asset(STREET, COPY):
        raise RuntimeError("Unable to copy street mesh. Original unchanged.")
duplicate = assets.load_asset(COPY)
if not isinstance(duplicate, unreal.StaticMesh):
    raise RuntimeError("Optimized copy is not a StaticMesh")
body = duplicate.get_editor_property("body_setup")
if not body:
    raise RuntimeError("StaticMesh body_setup unavailable. No actor references changed.")
body.set_editor_property("collision_trace_flag",
                         unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
if not assets.save_loaded_asset(duplicate):
    raise RuntimeError("Could not save collision mesh copy. No actor references changed.")

actor, comp = targets[0]
original_profile = str(comp.get_collision_profile_name())
out = os.path.join(unreal.Paths.project_saved_dir(), "NeoTokyoAudit")
os.makedirs(out, exist_ok=True)
record = os.path.join(out, "street_collision_rollback.json")
if not os.path.exists(record):
    with open(record, "w", encoding="utf-8") as f:
        json.dump({"world":world.get_path_name(), "actor":actor.get_actor_label(),
                   "original_mesh":STREET,"collision_profile":original_profile,
                   "new_mesh":COPY}, f, indent=2)
comp.modify()
comp.set_static_mesh(duplicate)
comp.set_collision_profile_name("BlockAll")
comp.set_collision_enabled(unreal.CollisionEnabled.QUERY_AND_PHYSICS)
unreal.log("NEOTOKYO COLLISION: road component uses copy " + COPY)
unreal.log("NEOTOKYO COLLISION: backup record " + record)
unreal.log_warning("REVIEW in Static Mesh Editor (Show > Simple/Complex Collision); Save Level manually and Play from Default Player Start. Undo by assigning original mesh back.")
