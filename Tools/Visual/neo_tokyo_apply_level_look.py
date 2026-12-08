# -*- coding: utf-8 -*-
"""UE5.4.4 editor-only automated visual look-development pass.

Creates a reversible level-level PP volume. It is intentionally limited to
known, stable editor properties. No textures, imported meshes, sky components,
Blueprints, or gameplay geometry are deleted or altered.

Run with -ExecutePythonScript (no UI steps). This script CHANGES the world
and saves it: use only on feature/ghostwire-tokyo-visual-upgrade. Git diff
should be reviewed before merging. Existing Git commits are the rollback.
"""
import json
import os
import traceback
import unreal

LEVEL = "/Game/Level2_Tokyo"
LABEL = "NT_Lookdev_AfterRain_PostProcess"
OUT_DIR = os.path.join(unreal.Paths.project_saved_dir(), "NeoTokyoAudit")
os.makedirs(OUT_DIR, exist_ok=True)
REPORT_PATH = os.path.join(OUT_DIR, "visual_upgrade_applied.json")

def report(status, **extra):
    with open(REPORT_PATH, "w", encoding="utf-8") as file:
        json.dump({"status": status, **extra}, file, ensure_ascii=False, indent=2)
    unreal.log("NEOTOKYO LOOKDEV: {} {}".format(status, extra))

# This marker is written BEFORE loading any level or creating assets.
# If it is absent after UE exits, the Editor did not execute this script,
# or failed before Python initialized; inspect the engine startup log.
report("started", stage="python_bootstrap", script=__file__,
       project_dir=unreal.Paths.project_dir())
try:
    report("loading_level", level=LEVEL)
    unreal.EditorLevelLibrary.load_level(LEVEL)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    if not world or "Level2_Tokyo" not in world.get_path_name():
        raise RuntimeError("Level2_Tokyo did not load")

    report("level_loaded", world=world.get_path_name())
    actor_api = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    actors = list(actor_api.get_all_level_actors())
    existing = [a for a in actors if a.get_actor_label() == LABEL]
    if len(existing) > 1:
        raise RuntimeError("Multiple lookdev volumes found, refusing to modify.")
    if existing:
        pp_actor = existing[0]
    else:
        pp_actor = actor_api.spawn_actor_from_class(
            unreal.PostProcessVolume, unreal.Vector(0.0, 0.0, 0.0))
        if not pp_actor:
            raise RuntimeError("Unable to spawn PostProcessVolume.")
        pp_actor.set_actor_label(LABEL)

    # Fully unbound so it affects the entire small Japanese-street micro scene.
    pp_actor.set_editor_property("unbound", True)
    pp_actor.set_editor_property("priority", 100.0)
    pp_actor.set_editor_property("blend_weight", 1.0)
    settings = pp_actor.get_editor_property("settings")
    settings.set_editor_property("override_bloom_intensity", True)
    settings.set_editor_property("bloom_intensity", 0.30)
    settings.set_editor_property("override_auto_exposure_bias", True)
    settings.set_editor_property("auto_exposure_bias", -0.5)
    settings.set_editor_property("override_vignette_intensity", True)
    settings.set_editor_property("vignette_intensity", 0.24)
    pp_actor.set_editor_property("settings", settings)
    # Avoid World Partition streaming out this unbound global look volume.
    try:
        pp_actor.set_editor_property("is_spatially_loaded", False)
    except Exception:
        unreal.log_warning("NeoTokyo: is_spatially_loaded not editable; check PP volume at runtime")

    report("postprocess_configured", actor=LABEL)
    # Optional PBR asphalt pass; errors never destroy an existing road material.
    material_report = {"result": "not_run"}
    try:
        import importlib.util
        material_script = os.path.join(
            unreal.Paths.project_dir(), "Tools", "Visual", "neo_tokyo_wet_asphalt.py")
        spec = importlib.util.spec_from_file_location("neo_tokyo_wet_asphalt", material_script)
        wet_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(wet_module)
        material_report = wet_module.build_wet_asphalt()
    except Exception as material_error:
        material_report = {"result": "error", "reason": str(material_error)}
        unreal.log_warning("NeoTokyo wet material pass skipped: {}".format(material_error))

    report("saving_level", material=material_report)
    if not unreal.EditorLevelLibrary.save_current_level():
        raise RuntimeError("Lookdev volume configured but level save reported failure.")
    report("saved", actor=LABEL, level=world.get_path_name(),
           changes={"bloom_intensity": 0.30, "auto_exposure_bias": -0.5,
                    "vignette_intensity": 0.24, "unbound": True},
           material=material_report,
           note="Original imported meshes/materials are unchanged; revert branch to undo.")
    unreal.SystemLibrary.quit_editor()
except Exception as error:
    report("error", message=str(error), traceback=traceback.format_exc())
    unreal.log_error(traceback.format_exc())
    unreal.SystemLibrary.quit_editor()
    raise
