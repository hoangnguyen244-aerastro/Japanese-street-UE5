# -*- coding: utf-8 -*-
"""NeoTokyo non-destructive rendering hook for the user's tested 3-minute camera.

This bootstraps the *existing* 3-minute cinematic script in memory. It injects
MRQ CVars immediately after obtaining the job configuration, leaving camera
movement, speed, keyframes, Level Sequence, and source files unchanged.

Expected local renderer: Tools/Cinematic/neo_tokyo_build_and_render.py
(180 sec / 4320 frames, already tested by the user).
"""
import importlib.util
import os
import traceback
import unreal

project_dir = unreal.Paths.project_dir()
cinematic_path = os.path.join(
    project_dir, "Tools", "Cinematic", "neo_tokyo_build_and_render.py")
lookdev_path = os.path.join(
    project_dir, "Tools", "Visual", "neo_tokyo_lookdev.py")
if not os.path.isfile(cinematic_path):
    raise RuntimeError("Cinematic renderer missing: " + cinematic_path)

with open(cinematic_path, "r", encoding="utf-8-sig") as file:
    original = file.read()
if "DURATION_SECONDS = 180" not in original or "FRAME_COUNT = FPS * DURATION_SECONDS" not in original:
    raise RuntimeError(
        "Expected the tested 3-minute renderer. Current GitHub base may still "
        "contain the old 24-second script. Keep the tested local 3-minute renderer "
        "in Tools/Cinematic/neo_tokyo_build_and_render.py.")

spec = importlib.util.spec_from_file_location("neo_tokyo_visual_profile", lookdev_path)
lookdev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lookdev)
needle = "    config = job.get_configuration()"
if original.count(needle) != 1:
    raise RuntimeError("Cinematic API changed: expected exactly one MRQ config statement")
patch = (
    needle + "\n"
    "    _nt_visual = _nt_lookdev.apply_mrq_profile(config, profile='cinematic')\n"
    "    _nt_lookdev.record_profile(OUTPUT, 'cinematic', _nt_visual)"
)
patched = original.replace(needle, patch, 1)
unreal.log("NEOTOKYO: applying film look MRQ settings without modifying camera script")
namespace = {
    "__name__": "__main__",
    "__file__": cinematic_path,
    "_nt_lookdev": lookdev,
}
exec(compile(patched, cinematic_path, "exec"), namespace)
