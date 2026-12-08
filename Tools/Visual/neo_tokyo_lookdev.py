# -*- coding: utf-8 -*-
"""NeoTokyo Ghostwire-inspired look-development passes, UE5.4.4.

This is an original Tokyo-after-rain aesthetic, not a reproduction of game
assets. It operates on supported UE5 API and never writes to the original
Level2_Tokyo map when applying the MRQ render-only profile.
"""
import json
import os
import unreal

PROFILE_NAME = "NeoTokyo_AfterRain_Cinematic_v3_Stable1080p"

# Favor reflections / contact depth over costly hardware ray tracing.
# These are per-render CVars, restored by MRQ when it finishes.
# RTX 3060 Laptop 6 GB: 1080p with one spatial sample and disabled dynamic res.
CINEMATIC_CVARS = {
    "r.Lumen.Reflections.Allow": 1.0,
    "r.Lumen.Reflections.Quality": 3.0,
    "r.BloomQuality": 4.0,
    "r.Tonemapper.Sharpen": 0.30,
    "r.VolumetricFog": 1.0,
    "r.VolumetricFog.GridPixelSize": 12.0,
    "r.VolumetricFog.GridSizeZ": 64.0,
    "r.AmbientOcclusionMaxQuality": 90.0,
    "r.MotionBlurQuality": 3.0,
    "r.MaxAnisotropy": 16.0,
    "r.Streaming.PoolSize": 1100.0,
    # Explicitly disable dynamic resolution for MRQ/PIE renderer.
    "r.DynamicRes.OperationMode": 0.0,
}

PLAYABLE_CVARS = {
    "r.Lumen.Reflections.Allow": 1.0,
    "r.Lumen.Reflections.Quality": 1.0,
    "r.BloomQuality": 3.0,
    "r.Tonemapper.Sharpen": 0.25,
    "r.VolumetricFog": 1.0,
    "r.VolumetricFog.GridPixelSize": 16.0,
    "r.VolumetricFog.GridSizeZ": 48.0,
    "r.MotionBlurQuality": 0.0,
}


def apply_mrq_profile(config, profile="cinematic"):
    """Register CVar overrides only for this MRQ job; never change map assets."""
    if profile not in ("cinematic", "playable"):
        raise ValueError("Unknown NeoTokyo profile: {}".format(profile))
    values = CINEMATIC_CVARS if profile == "cinematic" else PLAYABLE_CVARS
    setting = config.find_or_add_setting_by_class(
        unreal.MoviePipelineConsoleVariableSetting)
    for name, value in values.items():
        ok = setting.add_or_update_console_variable(name, float(value))
        if not ok:
            unreal.log_warning("NeoTokyo: MRQ did not accept CVar: " + name)
    # Cinematic quality affects MRQ only; no global Engine or source material
    # changes and no resolution increase for the playable profile.
    render_details = {}
    if profile == "cinematic":
        output = config.find_or_add_setting_by_class(
            unreal.MoviePipelineOutputSetting)
        output.set_editor_property(
            "output_resolution", unreal.IntPoint(x=1920, y=1080))
        aa = config.find_or_add_setting_by_class(
            unreal.MoviePipelineAntiAliasingSetting)
        aa.set_editor_property("spatial_sample_count", 1)
        aa.set_editor_property("temporal_sample_count", 1)
        # One spatial sample preserves the stable earlier MRQ sampling path.
        # The previous 1080p + two-sample MRQ crashed mid-render.
        render_details = {
            "resolution": [1920, 1080],
            "spatial_samples": 1,
            "temporal_samples": 1,
        }
    unreal.log("NeoTokyo: MRQ visual profile {} loaded; quality={} CVars={}".format(
        profile, render_details, len(values)))
    return dict(values, **{"_mrq_quality": render_details})


def record_profile(destination, profile, cvars):
    os.makedirs(destination, exist_ok=True)
    file_path = os.path.join(destination, "visual_profile.json")
    with open(file_path, "w", encoding="utf-8") as file:
        json.dump({
            "name": PROFILE_NAME,
            "profile": profile,
            "cvars": cvars,
            "scope": "Movie Render Queue job only; original map unchanged",
            "lighting_and_materials": "Existing scene; not yet rebuilt",
            "note": "Night sky/wet asphalt require separate in-editor asset authoring",
        }, file, indent=2)
    return file_path
