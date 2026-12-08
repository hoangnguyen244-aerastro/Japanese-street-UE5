# -*- coding: utf-8 -*-
"""NeoTokyo weather V1: reversible, editor-driven UE 5.4 scene pass.

- Reuses the existing HeightFog actor (never stacks a second global fog).
- Generates ORIGINAL rain, steam and dust alpha textures via stdlib PNG.
- Builds lightweight unlit translucent animated card materials with a Panner.
- Spawns a bounded number of collision-free StaticMeshActor sheets along road.
- If a compatible Niagara weather system is already present, report its path;
  the procedural sheets remain the guaranteed fallback (no plugin dependency).
- Does not touch original buildings, road mesh, camera, or MRQ settings.
"""
import json
import math
import os
import random
import struct
import traceback
import zlib
import unreal

PREFIX = "NTWX_V1_"
CONTENT = "/Game/NeoTokyo/Weather/V1"
OUT = os.path.join(unreal.Paths.project_saved_dir(), "NeoTokyoAudit", "weather_v1_report.json")
ASSET_DIR = os.path.join(unreal.Paths.project_saved_dir(), "NeoTokyoWeatherSources")
PRESET = {
    "name": "TokyoAfterRain_Atmosphere_V1",
    "fog_density": 0.012,  # Conservative; avoids obscuring storefronts.
    "fog_height_falloff": 0.18,
    "fog_start_distance": 120.0,
    "rain_sheet_count": 16,
    "steam_sheet_count": 3,
    "dust_sheet_count": 4,
    "wind_direction": 0.15,
    "rain_speed_u": 0.05,
    "rain_speed_v": -1.25,
    "steam_speed_u": 0.024,
    "steam_speed_v": 0.12,
    "dust_speed_u": 0.035,
    "dust_speed_v": -0.035,
}
report = {"status": "starting", "preset": PRESET, "created_actors": [],
          "reused_actors": [], "created_assets": [], "reused_assets": [],
          "errors": [], "warnings": [], "niagara_candidates": [],
          "effects": {}, "notes": [
              "Rain/steam/dust use animated translucent cards, NOT a Niagara simulation.",
              "The imported street/buildings/collision and cinematic route are unchanged.",
              "Assets and actors are isolated by NTWX_V1_ prefix for easy rollback.",
              "VFX edits become binary .uasset/.umap changes only after running Unreal."
          ]}

def log(message):
    unreal.log("NEOTOKYO WEATHER: " + str(message))

def warn(message):
    report["warnings"].append(str(message))
    unreal.log_warning("NEOTOKYO WEATHER: " + str(message))

def write():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2, default=str)

def png_chunk(tag, payload):
    chunk = tag + payload
    return (struct.pack(">I", len(payload)) + chunk +
            struct.pack(">I", zlib.crc32(chunk) & 0xFFFFFFFF))

def generate_rgba_png(path, effect, width=256, height=512):
    """Deterministic original textures; no copyrighted image assets."""
    rng = random.Random({"Rain": 1729, "Steam": 2461, "Dust": 3109}[effect])
    alpha = bytearray(width * height)
    if effect == "Rain":
        for _ in range(165):
            x = rng.randrange(width)
            y = rng.randrange(height)
            length = rng.randrange(13, 69)
            opacity = rng.randrange(50, 128)
            drift = rng.choice((-1, 0, 0, 0, 1))
            for j in range(length):
                xx = (x + (drift * j) // 13) % width
                yy = (y + j) % height
                # Taper rain streak ends, no uniform grid pattern.
                fade = min(1.0, j / 5.0, (length - j) / 8.0)
                offset = yy * width + xx
                alpha[offset] = max(alpha[offset], int(opacity * max(0, fade)))
    elif effect == "Steam":
        blobs = [(rng.uniform(0, width), rng.uniform(0, height),
                  rng.uniform(24, 72), rng.uniform(42, 105),
                  rng.uniform(10, 26)) for _ in range(14)]
        for y in range(height):
            for x in range(width):
                a = 0.0
                for cx, cy, rx, ry, strength in blobs:
                    dx = min(abs(x-cx), width-abs(x-cx))/rx
                    dy = min(abs(y-cy), height-abs(y-cy))/ry
                    a += strength * math.exp(-2.2*(dx*dx + dy*dy))
                a *= math.sin(math.pi * (x+0.5)/width)**0.4
                alpha[y*width+x] = min(52, int(a * .55))
    else:  # Dust: subtle small drifting flecks, not visible snowflakes.
        for _ in range(115):
            x = rng.randrange(width)
            y = rng.randrange(height)
            alpha[y*width+x] = rng.randrange(20, 85)
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            a = alpha[y*width+x]
            raw.extend((255, 255, 255, a))
    png = (b"\x89PNG\r\n\x1a\n" +
           png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)) +
           png_chunk(b"IDAT", zlib.compress(bytes(raw), 6)) +
           png_chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as file:
        file.write(png)

def load_or_create_texture(effect):
    name = "T_NTWX_V1_" + effect
    path = CONTENT + "/" + name
    lib = unreal.EditorAssetLibrary
    if lib.does_asset_exist(path):
        report["reused_assets"].append(path)
        return lib.load_asset(path)
    local_file = os.path.join(ASSET_DIR, name + ".png")
    generate_rgba_png(local_file, effect)
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", local_file)
    task.set_editor_property("destination_path", CONTENT)
    task.set_editor_property("destination_name", name)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", False)
    task.set_editor_property("save", True)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    tex = lib.load_asset(path)
    if not isinstance(tex, unreal.Texture2D):
        raise RuntimeError("Weather alpha PNG did not import: " + path)
    tex.set_editor_property("srgb", False)
    tex.set_editor_property("never_stream", True) # three tiny 256x512 textures.
    if not lib.save_loaded_asset(tex):
        raise RuntimeError("Could not save weather texture: " + path)
    report["created_assets"].append(path)
    return tex

def make_material(effect, texture):
    name = "M_NTWX_V1_" + effect
    path = CONTENT + "/" + name
    lib = unreal.EditorAssetLibrary
    if lib.does_asset_exist(path):
        report["reused_assets"].append(path)
        return lib.load_asset(path)
    mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        name, CONTENT, unreal.Material, unreal.MaterialFactoryNew())
    if not mat:
        raise RuntimeError("Material creation failed: " + path)
    edit = unreal.MaterialEditingLibrary
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    sample = edit.create_material_expression(
        mat, unreal.MaterialExpressionTextureSample, -500, 60)
    sample.set_editor_property("texture", texture)
    uv = edit.create_material_expression(
        mat, unreal.MaterialExpressionTextureCoordinate, -900, 0)
    panner = edit.create_material_expression(
        mat, unreal.MaterialExpressionPanner, -710, 0)
    speeds = {
        "Rain": (PRESET["rain_speed_u"], PRESET["rain_speed_v"]),
        "Steam": (PRESET["steam_speed_u"], PRESET["steam_speed_v"]),
        "Dust": (PRESET["dust_speed_u"], PRESET["dust_speed_v"]),
    }
    u, v = speeds[effect]
    panner.set_editor_property("speed_x", float(u))
    panner.set_editor_property("speed_y", float(v))
    edit.connect_material_expressions(uv, "", panner, "Coordinate")
    edit.connect_material_expressions(panner, "", sample, "Coordinates")
    scalar = edit.create_material_expression(
        mat, unreal.MaterialExpressionScalarParameter, -480, 300)
    scalar.set_editor_property("parameter_name", "OpacityMultiplier")
    scalar.set_editor_property(
        "default_value", {"Rain": 0.52, "Steam": 0.35, "Dust": 0.30}[effect])
    opacity = edit.create_material_expression(
        mat, unreal.MaterialExpressionMultiply, -210, 140)
    edit.connect_material_expressions(sample, "A", opacity, "A")
    edit.connect_material_expressions(scalar, "", opacity, "B")
    color = edit.create_material_expression(
        mat, unreal.MaterialExpressionVectorParameter, -380, -230)
    color.set_editor_property("parameter_name", "Tint")
    rgb = {"Rain": (.38, .52, .69), "Steam": (.23, .29, .41),
           "Dust": (.27, .23, .22)}[effect]
    color.set_editor_property("default_value",
                              unreal.LinearColor(*rgb, 1.0))
    edit.connect_material_property(color, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    edit.connect_material_property(opacity, "", unreal.MaterialProperty.MP_OPACITY)
    edit.recompile_material(mat)
    if not lib.save_loaded_asset(mat):
        raise RuntimeError("Material save failed: " + path)
    report["created_assets"].append(path)
    return mat

def find_road():
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors()
    for actor in actors:
        if "tokyostreet_uvremapping_streets_ground" in actor.get_actor_label().lower():
            try:
                c, e = actor.get_actor_bounds(False)
                return c, e
            except Exception:
                pass
    # From the already measured Level2_Tokyo road bounds.
    warn("Road not loaded; using previously measured Level2_Tokyo bounds.")
    return unreal.Vector(1391.615, 1024.670, 11.820), unreal.Vector(2159.765, 3998.31, 14.06)

def get_or_spawn(label, cls, position, rotation=None):
    api = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    found = [a for a in api.get_all_level_actors() if a.get_actor_label() == label]
    if len(found) > 1:
        raise RuntimeError("Duplicate weather actor label: " + label)
    if found:
        actor = found[0]
        report["reused_actors"].append(label)
    else:
        actor = api.spawn_actor_from_class(
            cls, position, rotation or unreal.Rotator(0.0, 0.0, 0.0))
        if not actor:
            raise RuntimeError("Unable to spawn " + label)
        actor.set_actor_label(label)
        report["created_actors"].append(label)
    try:
        actor.set_editor_property("is_spatially_loaded", False)
    except Exception:
        pass
    return actor

def apply_fog(center):
    # Reuse pre-existing ExponentialHeightFog; avoid double atmospheric stacking.
    api = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    existing = [a for a in api.get_all_level_actors()
                if isinstance(a, unreal.ExponentialHeightFog)]
    if not existing:
        fog = get_or_spawn(PREFIX+"GlobalFog", unreal.ExponentialHeightFog,
                           center)
    elif len(existing) == 1:
        fog = existing[0]
    else:
        warn("Multiple HeightFog actors detected; leaving original fog untouched")
        return {"result": "skipped_ambiguous"}
    comp = fog.get_component_by_class(unreal.ExponentialHeightFogComponent)
    if comp is None:
        raise RuntimeError("ExponentialHeightFogComponent unavailable")
    changes = {
        "fog_density": PRESET["fog_density"],
        "fog_height_falloff": PRESET["fog_height_falloff"],
        "start_distance": PRESET["fog_start_distance"],
        "volumetric_fog": True,
    }
    original = {}
    for prop, value in changes.items():
        try:
            original[prop] = str(comp.get_editor_property(prop))
            comp.set_editor_property(prop, value)
        except Exception as err:
            warn("Fog property {} unavailable: {}".format(prop, err))
    return {"result": "configured", "actor": fog.get_actor_label(),
            "before": original, "requested": changes}

def spawn_sheet(label, material, plane, location, scale, roll=90.0):
    actor = get_or_spawn(label, unreal.StaticMeshActor, location,
                         unreal.Rotator(0.0, 0.0, roll))
    actor.set_actor_location(location, False, False)
    actor.set_actor_rotation(unreal.Rotator(0.0, 0.0, roll), False)
    actor.set_actor_scale3d(scale)
    mesh = actor.get_component_by_class(unreal.StaticMeshComponent)
    mesh.set_static_mesh(plane)
    mesh.set_material(0, material)
    actor.set_actor_enable_collision(False)
    try:
        mesh.set_editor_property("cast_shadow", False)
    except Exception:
        pass
    return actor

def apply_wind(center):
    # Directional wind is modest. Shader sheets use their own UV panning
    # because Unreal WindDirectionalSource does not move static mesh cards.
    if not hasattr(unreal, "WindDirectionalSource"):
        warn("WindDirectionalSource not available in this Unreal build")
        return {"result": "not_supported"}
    actor = get_or_spawn(PREFIX+"Wind", unreal.WindDirectionalSource,
                         unreal.Vector(center.x, center.y, center.z + 300),
                         unreal.Rotator(0.0, 25.0, 0.0))
    comp = actor.get_component_by_class(unreal.WindDirectionalSourceComponent)
    if comp:
        for name, value in (("strength", 0.16), ("speed", 0.30)):
            try:
                comp.set_editor_property(name, value)
            except Exception as error:
                warn("Wind {}: {}".format(name, error))
    return {"result": "configured", "actor": actor.get_actor_label(),
            "intended_intensity": "light_gust"}


def camera_lane_x(road_center, road_extent):
    # The proven cinematic follows the PlayerStart lane rather than the
    # bounding-box center of the imported street (which includes sidewalks).
    api = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for actor in api.get_all_level_actors():
        if isinstance(actor, unreal.PlayerStart):
            x = float(actor.get_actor_location().x)
            if abs(x - road_center.x) < road_extent.x * .7:
                return x
    return float(road_center.x)


def report_niagara_candidates():
    # Report only: avoid arbitrary rain VFX imported from unrelated packs.
    try:
        for path in unreal.EditorAssetLibrary.list_assets(
                "/Game", recursive=True, include_folder=False):
            if any(k in path.lower() for k in ("niagara", "ns_rain", "ns_steam")):
                report["niagara_candidates"].append(path)
                if len(report["niagara_candidates"]) >= 25:
                    break
    except Exception as error:
        warn("Niagara asset inventory unavailable: {}".format(error))

def apply():
    write()
    lib = unreal.EditorAssetLibrary
    lib.make_directory(CONTENT)
    center, ext = find_road()
    report["road_bounds"] = {
        "center": [center.x, center.y, center.z],
        "extents": [ext.x, ext.y, ext.z]}
    lane_x = camera_lane_x(center, ext)
    report["camera_lane_x"] = lane_x
    # Create one original animated alpha material per effect.
    mats = {}
    for effect in ("Rain", "Steam", "Dust"):
        try:
            mats[effect] = make_material(effect, load_or_create_texture(effect))
        except Exception as e:
            report["errors"].append({"effect": effect, "error": str(e),
                                     "traceback": traceback.format_exc()})
            warn(effect + " visual cards unavailable: " + str(e))
    try:
        report["effects"]["fog"] = apply_fog(center)
    except Exception as e:
        report["errors"].append({"effect": "fog", "error": str(e)})
    try:
        report["effects"]["wind"] = apply_wind(center)
    except Exception as e:
        report["errors"].append({"effect": "wind", "error": str(e)})
    plane = lib.load_asset("/Engine/BasicShapes/Plane.Plane")
    if not plane:
        warn("Engine plane unavailable; generated animated materials only")
    else:
        # Camera follows the long road Y direction, no need to tick the effect actors.
        count = PRESET["rain_sheet_count"]
        if "Rain" in mats:
            for i in range(count):
                y = center.y + ((i + .5)/count * 1.8 - .9) * ext.y
                x = lane_x + (-135.0 if i % 2 else 135.0)
                spawn_sheet(PREFIX+"Rain_{:02d}".format(i),
                            mats["Rain"], plane,
                            unreal.Vector(x, y, center.z + 290.0),
                            unreal.Vector(4.0, 6.0, 1.0))
            report["effects"]["rain"] = {"type": "animated_alpha_card",
                                          "count": count}
        if "Steam" in mats:
            for i in range(PRESET["steam_sheet_count"]):
                y = center.y + (i-1)*min(1200.0, ext.y*0.4)
                spawn_sheet(PREFIX+"Steam_{:02d}".format(i),
                            mats["Steam"], plane,
                            unreal.Vector(lane_x + 185, y, center.z + 100),
                            unreal.Vector(3.2, 1.9, 1.0))
            report["effects"]["steam"] = {"type": "animated_alpha_card",
                                           "count": PRESET["steam_sheet_count"]}
        if "Dust" in mats:
            for i in range(PRESET["dust_sheet_count"]):
                y = center.y + (i-1.5)*min(1400.0, ext.y*0.4)
                spawn_sheet(PREFIX+"Dust_{:02d}".format(i),
                            mats["Dust"], plane,
                            unreal.Vector(lane_x - 160, y, center.z + 125),
                            unreal.Vector(3.4, 2.8, 1.0))
            report["effects"]["dust"] = {"type": "animated_alpha_card",
                                          "count": PRESET["dust_sheet_count"]}
    report_niagara_candidates()
    # Gate MRQ on actual atmospheric fog AND visible rain sheets.  Wind
    # alone is never considered a successfully configured weather scene.
    have_fog = report["effects"].get("fog", {}).get("result") == "configured"
    have_rain = report["effects"].get("rain", {}).get("count", 0) > 0
    report["status"] = "configured" if have_fog and have_rain else "incomplete"
    write()
    log("Effects configured: {}; report: {}".format(report["effects"], OUT))
    return {"status": report["status"], "effects": report["effects"],
            "created_actors": len(report["created_actors"]),
            "errors": report["errors"], "report_path": OUT}
