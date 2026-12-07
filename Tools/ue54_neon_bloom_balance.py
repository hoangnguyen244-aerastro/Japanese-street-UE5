# -*- coding: utf-8 -*-
"""UE5.4 Editor ONLY: reversible conservative bloom override for neon scene.

Adds exactly one PostProcessVolume with Bloom=0.30. It does NOT modify
existing lights/materials/sky or the original volume. Compare before/after
and delete NT_NeonBloomBalance if result is undesirable.
"""
import unreal

LABEL = "NT_NeonBloomBalance"
world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
if not world or "Level2_Tokyo" not in world.get_path_name():
    raise RuntimeError("Open Level2_Tokyo in Editor outside Play.")
actor_api = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
actors = actor_api.get_all_level_actors()
if any(actor.get_actor_label() == LABEL for actor in actors):
    raise RuntimeError("Neon balance actor already exists. Review it instead of duplicating.")
new_pp = actor_api.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0,0,0))
if not new_pp:
    raise RuntimeError("Could not spawn post process volume.")
new_pp.set_actor_label(LABEL)
new_pp.set_editor_property("unbound", True)
new_pp.set_editor_property("priority", 100.0)
new_pp.set_editor_property("blend_weight", 1.0)
pp = new_pp.get_editor_property("settings")
pp.set_editor_property("override_bloom_intensity", True)
pp.set_editor_property("bloom_intensity", 0.30)
new_pp.set_editor_property("settings", pp)
unreal.log("NEOTOKYO VISUAL: created reversible {} (bloom=0.30)".format(LABEL))
unreal.log_warning("Compare exposure/bloom visually and inspect in PIE. May not fix clipped emissive; delete actor if worse. Save Level manually only after review.")
