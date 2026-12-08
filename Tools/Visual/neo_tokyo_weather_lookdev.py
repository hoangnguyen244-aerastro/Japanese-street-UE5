import os
import json
import traceback
import unreal

OUTPUT_DIR = os.environ.get("NT_OUTPUT_DIR", "")
REPO_ROOT = os.environ.get("NT_REPO_ROOT", "")
LEVEL_PATH = os.environ.get("NT_LEVEL_PATH", "/Game/Level2_Tokyo")
TARGET_BRANCH = os.environ.get("NT_TARGET_BRANCH", "")
WEATHER_PRESET = os.environ.get("NT_WEATHER_PRESET", "urban_neon_rain")

CREATED_ACTORS = []
FOUND_VFX = {}

def nt_log(msg):
    unreal.log("[NT_WEATHER] " + str(msg))

def nt_warn(msg):
    unreal.log_warning("[NT_WEATHER] " + str(msg))

def nt_err(msg):
    unreal.log_error("[NT_WEATHER] " + str(msg))

def save_json(path, payload):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

def diagnostics_path():
    return os.path.join(OUTPUT_DIR, "phase1_diagnostics.json")

def all_level_actors():
    return unreal.EditorLevelLibrary.get_all_level_actors()

def find_actor_by_label(label):
    for actor in all_level_actors():
        try:
            if actor.get_actor_label() == label:
                return actor
        except Exception:
            pass
    return None

def safe_set(obj, prop_name, value):
    try:
        obj.set_editor_property(prop_name, value)
        return True
    except Exception as exc:
        nt_warn(f"Could not set property '{prop_name}' on {obj}: {exc}")
        return False

def get_or_spawn_actor(actor_class, label, location=None, rotation=None):
    existing = find_actor_by_label(label)
    if existing:
        nt_log(f"Reusing actor: {label}")
        return existing

    if location is None:
        location = unreal.Vector(0.0, 0.0, 0.0)
    if rotation is None:
        rotation = unreal.Rotator(0.0, 0.0, 0.0)

    actor = unreal.EditorLevelLibrary.spawn_actor_from_class(actor_class, location, rotation)
    actor.set_actor_label(label, True)
    CREATED_ACTORS.append(label)
    nt_log(f"Spawned actor: {label}")
    return actor

def try_get_component(actor, comp_class):
    try:
        comp = actor.get_component_by_class(comp_class)
        return comp
    except Exception:
        return None

def compute_scene_anchor():
    locs = []
    for actor in all_level_actors():
        try:
            cls_name = actor.get_class().get_name()
            if cls_name in ["WorldSettings", "Brush"]:
                continue
            loc = actor.get_actor_location()
            locs.append(loc)
        except Exception:
            pass

    if not locs:
        return unreal.Vector(0.0, 0.0, 0.0)

    x = sum([v.x for v in locs]) / len(locs)
    y = sum([v.y for v in locs]) / len(locs)
    z = sum([v.z for v in locs]) / len(locs)
    return unreal.Vector(x, y, z)

def setup_post_process(anchor):
    pp = get_or_spawn_actor(unreal.PostProcessVolume, "NT_WEATHER_PostProcess", anchor)

    safe_set(pp, "unbound", True)
    safe_set(pp, "priority", 9999.0)
    safe_set(pp, "blend_weight", 1.0)

    settings = pp.get_editor_property("settings")

    # Exposure / bloom / vignette
    safe_set(settings, "b_override_auto_exposure_bias", True)
    safe_set(settings, "auto_exposure_bias", -0.40)

    safe_set(settings, "b_override_bloom_intensity", True)
    safe_set(settings, "bloom_intensity", 1.10)

    safe_set(settings, "b_override_vignette_intensity", True)
    safe_set(settings, "vignette_intensity", 0.28)

    safe_set(settings, "b_override_lens_flare_intensity", True)
    safe_set(settings, "lens_flare_intensity", 0.15)

    safe_set(settings, "b_override_scene_color_tint", True)
    safe_set(settings, "scene_color_tint", unreal.LinearColor(0.92, 0.96, 1.00, 1.00))

    safe_set(settings, "b_override_film_slope", True)
    safe_set(settings, "film_slope", 0.95)

    safe_set(settings, "b_override_film_toe", True)
    safe_set(settings, "film_toe", 0.55)

    safe_set(settings, "b_override_film_shoulder", True)
    safe_set(settings, "film_shoulder", 0.22)

    safe_set(pp, "settings", settings)
    return pp

def setup_exponential_fog(anchor):
    fog = get_or_spawn_actor(unreal.ExponentialHeightFog, "NT_WEATHER_ExpHeightFog", anchor)
    fog_comp = try_get_component(fog, unreal.ExponentialHeightFogComponent)

    if fog_comp is None:
        nt_warn("ExponentialHeightFogComponent was not found.")
        return fog

    safe_set(fog_comp, "fog_density", 0.018)
    safe_set(fog_comp, "fog_height_falloff", 0.18)
    safe_set(fog_comp, "fog_max_opacity", 0.75)
    safe_set(fog_comp, "start_distance", 0.0)
    safe_set(fog_comp, "fog_cutoff_distance", 0.0)
    safe_set(fog_comp, "volumetric_fog", True)
    safe_set(fog_comp, "volumetric_fog_extinction_scale", 1.4)
    safe_set(fog_comp, "volumetric_fog_scattering_distribution", 0.25)
    safe_set(fog_comp, "directional_inscattering_exponent", 8.0)
    safe_set(fog_comp, "directional_inscattering_start_distance", 0.0)
    safe_set(fog_comp, "fog_inscattering_color", unreal.LinearColor(0.63, 0.68, 0.76, 1.0))

    return fog

def setup_wind(anchor):
    if not hasattr(unreal, "WindDirectionalSource"):
        nt_warn("WindDirectionalSource class not available in this UE build.")
        return None

    wind = get_or_spawn_actor(
        unreal.WindDirectionalSource,
        "NT_WEATHER_Wind",
        unreal.Vector(anchor.x, anchor.y, anchor.z + 250.0),
        unreal.Rotator(0.0, 110.0, 0.0)
    )

    comp = try_get_component(wind, unreal.WindDirectionalSourceComponent)
    if comp:
        safe_set(comp, "strength", 0.22)
        safe_set(comp, "speed", 0.35)
    else:
        nt_warn("WindDirectionalSourceComponent not found.")

    return wind

def setup_local_fog_pockets(anchor):
    created = []

    if not hasattr(unreal, "LocalFogVolume"):
        nt_warn("LocalFogVolume is not available. Skipping local fog pockets.")
        return created

    offsets = [
        unreal.Vector(  0.0,   0.0,  40.0),
        unreal.Vector(300.0,  70.0,  35.0),
        unreal.Vector(650.0, -40.0,  35.0),
        unreal.Vector(980.0,  55.0,  45.0),
    ]
    scales = [
        unreal.Vector(1.4, 1.0, 0.7),
        unreal.Vector(1.2, 1.0, 0.6),
        unreal.Vector(1.1, 1.1, 0.6),
        unreal.Vector(1.5, 1.2, 0.8),
    ]

    for idx, (ofs, sc) in enumerate(zip(offsets, scales), start=1):
        label = f"NT_WEATHER_LocalFog_{idx:02d}"
        actor = get_or_spawn_actor(
            unreal.LocalFogVolume,
            label,
            unreal.Vector(anchor.x + ofs.x, anchor.y + ofs.y, anchor.z + ofs.z),
            unreal.Rotator(0.0, 0.0, 0.0)
        )
        try:
            actor.set_actor_scale3d(sc)
        except Exception as exc:
            nt_warn(f"Could not scale {label}: {exc}")

        comp = try_get_component(actor, unreal.LocalFogVolumeComponent)
        if comp:
            safe_set(comp, "radial_fog_extinction", 0.8)
            safe_set(comp, "height_fog_extinction", 0.22)
            safe_set(comp, "height_fog_falloff", 0.18)
            safe_set(comp, "fog_phase_g", 0.20)
            safe_set(comp, "scattering_distribution", 0.10)
        else:
            nt_warn(f"LocalFogVolumeComponent not found for {label}")

        created.append(actor)

    return created

def list_game_assets():
    try:
        return unreal.EditorAssetLibrary.list_assets("/Game", recursive=True, include_folder=False)
    except Exception as exc:
        nt_warn(f"Could not list /Game assets: {exc}")
        return []

def find_first_niagara_asset_by_keywords(keyword_list):
    assets = list_game_assets()
    keyword_list = [k.lower() for k in keyword_list]

    for asset_path in assets:
        low = asset_path.lower()
        if not any(k in low for k in keyword_list):
            continue

        try:
            asset = unreal.EditorAssetLibrary.load_asset(asset_path)
            if asset and asset.get_class().get_name() == "NiagaraSystem":
                return asset_path, asset
        except Exception:
            pass

    return None, None

def spawn_niagara_if_found(label, keywords, location, rotation, scale):
    if not hasattr(unreal, "NiagaraActor") or not hasattr(unreal, "NiagaraComponent"):
        nt_warn("Niagara classes are unavailable. Skipping optional particle system: " + label)
        return None

    asset_path, asset = find_first_niagara_asset_by_keywords(keywords)
    FOUND_VFX[label] = asset_path

    if not asset:
        nt_warn(f"No Niagara system found for {label} keywords: {keywords}")
        return None

    actor = get_or_spawn_actor(unreal.NiagaraActor, label, location, rotation)
    comp = try_get_component(actor, unreal.NiagaraComponent)
    if comp is None:
        nt_warn(f"NiagaraComponent not found for {label}")
        return actor

    try:
        comp.set_asset(asset)
    except Exception as exc:
        nt_warn(f"Could not assign Niagara asset to {label}: {exc}")

    try:
        actor.set_actor_scale3d(scale)
    except Exception as exc:
        nt_warn(f"Could not scale Niagara actor {label}: {exc}")

    try:
        comp.activate(True)
    except Exception:
        pass

    nt_log(f"Assigned Niagara asset to {label}: {asset_path}")
    return actor

def setup_optional_weather_vfx(anchor):
    # These only work if Niagara systems already exist somewhere under /Game.
    # The script auto-detects them by keywords.
    created = []

    rain = spawn_niagara_if_found(
        "NT_WEATHER_Rain",
        ["rain", "storm", "drizzle"],
        unreal.Vector(anchor.x + 450.0, anchor.y, anchor.z + 550.0),
        unreal.Rotator(0.0, 0.0, 0.0),
        unreal.Vector(1.5, 1.2, 1.5)
    )
    if rain:
        created.append(rain)

    mist = spawn_niagara_if_found(
        "NT_WEATHER_Mist",
        ["mist", "fog", "steam", "smoke"],
        unreal.Vector(anchor.x + 340.0, anchor.y + 20.0, anchor.z + 40.0),
        unreal.Rotator(0.0, 0.0, 0.0),
        unreal.Vector(1.0, 1.0, 1.0)
    )
    if mist:
        created.append(mist)

    dust = spawn_niagara_if_found(
        "NT_WEATHER_Dust",
        ["dust", "debris", "wind"],
        unreal.Vector(anchor.x + 620.0, anchor.y - 20.0, anchor.z + 25.0),
        unreal.Rotator(0.0, 0.0, 0.0),
        unreal.Vector(1.0, 1.0, 1.0)
    )
    if dust:
        created.append(dust)

    return created

def save_level():
    level_subsys = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    try:
        level_subsys.save_current_level()
        nt_log("Level saved successfully.")
    except Exception as exc:
        nt_warn(f"save_current_level() failed: {exc}")
        try:
            unreal.EditorLoadingAndSavingUtils.save_dirty_packages(False, True)
            nt_log("Fallback save_dirty_packages() completed.")
        except Exception as exc2:
            nt_warn(f"Fallback package save failed: {exc2}")

def build_success_payload(anchor):
    return {
        "success": True,
        "profile": WEATHER_PRESET,
        "branch": TARGET_BRANCH,
        "level_path": LEVEL_PATH,
        "output_dir": OUTPUT_DIR,
        "scene_anchor": {"x": anchor.x, "y": anchor.y, "z": anchor.z},
        "created_actor_labels": CREATED_ACTORS,
        "optional_vfx_found": FOUND_VFX,
        "notes": [
            "This pass adds atmosphere / weather mood only.",
            "It does not rebuild source meshes or source texture authoring.",
            "If Niagara rain/mist/dust systems exist under /Game, they are auto-attached."
        ]
    }

def build_failure_payload(message):
    return {
        "success": False,
        "profile": WEATHER_PRESET,
        "branch": TARGET_BRANCH,
        "level_path": LEVEL_PATH,
        "output_dir": OUTPUT_DIR,
        "created_actor_labels": CREATED_ACTORS,
        "optional_vfx_found": FOUND_VFX,
        "error": message
    }

def main():
    if not OUTPUT_DIR:
        raise RuntimeError("NT_OUTPUT_DIR is not set.")
    if not REPO_ROOT:
        raise RuntimeError("NT_REPO_ROOT is not set.")

    nt_log("Loading level: " + LEVEL_PATH)
    level_subsys = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    level_subsys.load_level(LEVEL_PATH)

    anchor = compute_scene_anchor()
    nt_log(f"Computed scene anchor: ({anchor.x:.2f}, {anchor.y:.2f}, {anchor.z:.2f})")

    setup_post_process(anchor)
    setup_exponential_fog(anchor)
    setup_wind(anchor)
    setup_local_fog_pockets(anchor)
    setup_optional_weather_vfx(anchor)

    save_level()

    payload = build_success_payload(anchor)
    save_json(diagnostics_path(), payload)
    nt_log("Diagnostics saved to: " + diagnostics_path())
    nt_log("Phase 1 completed successfully.")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        tb = traceback.format_exc()
        nt_err(str(exc))
        nt_err(tb)
        try:
            save_json(diagnostics_path(), build_failure_payload(str(exc)))
        except Exception:
            pass
        raise