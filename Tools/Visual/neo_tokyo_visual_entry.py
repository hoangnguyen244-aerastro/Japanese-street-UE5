# -*- coding: utf-8 -*-
"""Safe cinematic look-development entry for Unreal Engine 5.4.4.

Retains the 20mm / 180-second camera source and injects render-scoped CVars.
Checks source contract before starting the costly Movie Render Queue.
On bootstrap failure, writes pipeline_status.json and requests Editor exit.
"""
import ast
import importlib.util
import json
import os
import traceback
import unreal

output_dir = os.environ.get(
    "NEOTOKYO_OUTPUT_DIR",
    os.path.join(unreal.Paths.project_saved_dir(), "NeoTokyoRenders", "Latest"))
os.makedirs(output_dir, exist_ok=True)
status_path = os.path.join(output_dir, "pipeline_status.json")


def fail_before_render(error):
    report = {
        "stage": "error",
        "component": "visual_entry_bootstrap",
        "message": str(error),
        "traceback": traceback.format_exc(),
        "expected_fps": 24,
        "expected_frames": 4320,
    }
    with open(status_path, "w", encoding="utf-8") as file:
        json.dump(report, file, indent=2, ensure_ascii=False)
    unreal.log_error("NEOTOKYO VISUAL ENTRY FAILED:\n" + report["traceback"])
    try:
        unreal.SystemLibrary.quit_editor()
    except Exception:
        pass


def assert_camera_contract(source):
    """Catch the exact 2-vs-3-value descriptor bug before MRQ."""
    tree = ast.parse(source, filename="neo_tokyo_build_and_render.py")
    funcs = {node.name: node for node in tree.body
             if isinstance(node, ast.FunctionDef)}
    route = funcs.get("choose_camera_route")
    desc = funcs.get("_find_world_descriptors")
    if route is None or desc is None:
        raise RuntimeError("Camera route/descriptor function missing")
    descriptor_calls = [node for node in ast.walk(route)
                        if isinstance(node, ast.Assign)
                        and isinstance(node.value, ast.Call)
                        and isinstance(node.value.func, ast.Name)
                        and node.value.func.id == "_find_world_descriptors"]
    if len(descriptor_calls) != 1:
        raise RuntimeError("Expected exactly one descriptor assignment in camera route")
    targets = descriptor_calls[0].targets
    if len(targets) != 1 or not isinstance(targets[0], (ast.Tuple, ast.List)):
        raise RuntimeError("Unexpected World Partition descriptor assignment shape")
    expected = len(targets[0].elts)
    returned = {len(node.value.elts)
                for node in ast.walk(desc)
                if isinstance(node, ast.Return)
                and isinstance(node.value, ast.Tuple)}
    if expected != 2 or returned != {2}:
        raise RuntimeError(
            "Camera route contract mismatch: assignment expects {} values, "
            "descriptor function returns {}. Pull latest branch before rendering."
            .format(expected, sorted(returned)))
    for symbol in ("DURATION_SECONDS = 180", "FRAME_COUNT = FPS * DURATION_SECONDS",
                   "FOCAL_LENGTH_MM = 20.0"):
        if symbol not in source:
            raise RuntimeError("Expected tested 3-minute wide camera setting: " + symbol)


try:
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

    assert_camera_contract(original)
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
    compiled = compile(patched, cinematic_path, "exec")
    unreal.log("NEOTOKYO VISUAL ENTRY: preflight passed, starting 4320-frame cinematic")
    exec(compiled, namespace)

except Exception as exc:
    fail_before_render(exc)
    raise
