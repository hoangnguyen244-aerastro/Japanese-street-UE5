# -*- coding: utf-8 -*-
"""UE5.4.4 editor-only automated visual look-development pass.

Creates a reversible level-level PP volume. It is intentionally limited to
known, stable editor properties. No textures, imported meshes, sky components,
Blueprints, or gameplay geometry are deleted or altered.

Run with -ExecutePythonScript (no UI steps). This script CHANGES the world
and saves it: use only on feature/aaa-lookdev-material-pass. Git diff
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

    # In a World Partition level an existing PP actor may be unloaded.
    # Load its descriptor before searching; otherwise reruns can create duplicates.
    pp_desc_count = 0
    try:
        lib = unreal.WorldPartitionBlueprintLibrary
        descs = list(lib.get_actor_descs() or [])
        pp_descs = []
        for desc in descs:
            fragments = []
            for field in ("label", "name", "actor_label", "actor_name"):
                try:
                    fragments.append(str(desc.get_editor_property(field)))
                except Exception:
                    pass
            if LABEL.lower() in " ".join(fragments).lower():
                pp_descs.append(desc)
        pp_desc_count = len(pp_descs)
        if pp_desc_count > 1:
            raise RuntimeError("Multiple lookdev PP actor descriptors found.")
        if pp_desc_count == 1:
            lib.load_actors([pp_descs[0].get_editor_property("guid")])
            unreal.log("NEOTOKYO LOOKDEV: requested existing PP actor load")
    except RuntimeError:
        raise
    except Exception as desc_err:
        unreal.log_warning("NeoTokyo: PP descriptor lookup unavailable: {}".format(desc_err))

    actors = list(actor_api.get_all_level_actors())
    existing = [a for a in actors if a.get_actor_label() == LABEL]
    if pp_desc_count == 1 and not existing:
        raise RuntimeError(
            "Existing PostProcess actor is stored in World Partition but could "
            "not be loaded. Refusing to duplicate. Review descriptor/cell state.")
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
    settings.set_editor_property("bloom_intensity", 0.22)
    settings.set_editor_property("override_auto_exposure_bias", True)
    settings.set_editor_property("auto_exposure_bias", -0.32)
    settings.set_editor_property("override_vignette_intensity", True)
    settings.set_editor_property("vignette_intensity", 0.17)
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

    # Read-only mesh / texture inventory for the next actual geometry pass.
    asset_audit = {"status": "not_run"}
    try:
        audit_script = os.path.join(
            unreal.Paths.project_dir(), "Tools", "Visual",
            "neo_tokyo_asset_quality_audit.py")
        audit_spec = importlib.util.spec_from_file_location(
            "neo_tokyo_asset_quality_audit", audit_script)
        audit_module = importlib.util.module_from_spec(audit_spec)
        audit_spec.loader.exec_module(audit_module)
        asset_audit = audit_module.audit_assets()
    except Exception as audit_error:
        asset_audit = {"status": "error", "reason": str(audit_error)}
        unreal.log_warning("NeoTokyo asset quality audit failed: {}".format(audit_error))
    # Texture import fixes and reusable PBR masters are independent and
    # nonfatal: a failed material node must never break the tested MP4 route.
    asset_passes = {}
    for module_name, module_file, entry in (
            ("neo_tokyo_aaa_texture_pass", "neo_tokyo_aaa_texture_pass.py", "apply"),
            ("neo_tokyo_build_material_library", "neo_tokyo_build_material_library.py", "create")):
        try:
            import importlib.util
            path = os.path.join(unreal.Paths.project_dir(), "Tools", "Visual", module_file)
            spec = importlib.util.spec_from_file_location(module_name, path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            data = getattr(module, entry)()
            asset_passes[module_name] = data
        except Exception as pass_error:
            asset_passes[module_name] = {"error": str(pass_error)}
            unreal.log_warning("NeoTokyo optional AAA pass {}: {}".format(module_name, pass_error))
    # Weather V1 runs on this feature branch only; safe to disable through
    # NEOTOKYO_WEATHER=0 for diagnostic reruns. Effects are prefixed NTWX_V1_.
    weather_report = {"status": "disabled"}
    if os.environ.get("NEOTOKYO_WEATHER", "1") != "0":
        try:
            import importlib.util
            weather_file = os.path.join(
                unreal.Paths.project_dir(), "Tools", "Visual",
                "neo_tokyo_weather_v1.py")
            weather_spec = importlib.util.spec_from_file_location(
                "neo_tokyo_weather_v1", weather_file)
            weather_module = importlib.util.module_from_spec(weather_spec)
            weather_spec.loader.exec_module(weather_module)
            weather_report = weather_module.apply()
        except Exception as weather_error:
            weather_report = {"status": "error",
                              "message": str(weather_error),
                              "traceback": traceback.format_exc()}
            unreal.log_warning("NeoTokyo weather pass failed: {}".format(weather_error))
    report("weather_configured", weather=weather_report)
    report("saving_level", material=material_report)
    subsystem = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if not subsystem.save_current_level():
        raise RuntimeError("Lookdev volume configured but level save reported failure.")
    # External Actor packages (World Partition) may be separate from the .umap.
    if not subsystem.save_all_dirty_levels():
        raise RuntimeError("Saving dirty level/external actor packages failed.")
    report("saved", actor=LABEL, level=world.get_path_name(),
           changes={"bloom_intensity": 0.22, "auto_exposure_bias": -0.32,
                    "vignette_intensity": 0.17, "unbound": True},
           material=material_report, asset_quality_audit=asset_audit,
           aaa_passes=asset_passes,
           weather=weather_report,
           note="Original imported meshes/materials are unchanged; revert branch to undo.")
    unreal.SystemLibrary.quit_editor()
except Exception as error:
    report("error", message=str(error), traceback=traceback.format_exc())
    unreal.log_error(traceback.format_exc())
    unreal.SystemLibrary.quit_editor()
    raise
