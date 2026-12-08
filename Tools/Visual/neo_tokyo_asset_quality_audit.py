# -*- coding: utf-8 -*-
"""Read-only asset quality audit for UE5.4.4 Japanese street environment.

Records source mesh LODs, bounds, and texture dimensions when exposed by the
running Unreal Python API. Does NOT modify imported meshes, texture settings,
materials, or Level2_Tokyo. Unavailable properties are reported as null.
"""
import json
import os
import unreal

SCAN_ROOT = "/Game/MyAsset/Tokyo"
REPORT_PATH = os.path.join(
    unreal.Paths.project_saved_dir(), "NeoTokyoAudit",
    "asset_quality_audit.json")


def safe_call(obj, name):
    try:
        method = getattr(obj, name, None)
        return method() if callable(method) else None
    except Exception:
        return None


def audit_assets():
    items = unreal.EditorAssetLibrary.list_assets(
        SCAN_ROOT, recursive=True, include_folder=False)
    report = {
        "scan_root": SCAN_ROOT,
        "asset_count": len(items),
        "meshes": [],
        "textures": [],
        "notes": [
            "File size is not a polygon-count metric.",
            "LOD information may be unavailable from the active Python API.",
            "A texture's import resolution is different from the streaming mip resident in VRAM.",
            "No assets or map geometry were modified by this audit."
        ]
    }
    for path in sorted(items):
        try:
            asset = unreal.EditorAssetLibrary.load_asset(path)
            if isinstance(asset, unreal.StaticMesh):
                record = {
                    "path": path,
                    "num_lods": safe_call(asset, "get_num_lods"),
                    "num_vertices_lod0": None,
                    "num_triangles_lod0": None,
                    "nanite_enabled": None,
                }
                # EditorStaticMeshLibrary functions differ across UE releases.
                for field, method in (
                        ("num_vertices_lod0", "get_number_verts"),
                        ("num_triangles_lod0", "get_number_triangles")):
                    fn = getattr(unreal.EditorStaticMeshLibrary, method, None)
                    if callable(fn):
                        try:
                            record[field] = fn(asset, 0)
                        except Exception:
                            pass
                try:
                    settings = asset.get_editor_property("nanite_settings")
                    record["nanite_enabled"] = bool(settings.enabled)
                except Exception:
                    pass
                report["meshes"].append(record)
            elif isinstance(asset, unreal.Texture2D):
                width = safe_call(asset, "blueprint_get_size_x")
                height = safe_call(asset, "blueprint_get_size_y")
                record = {
                    "path": path, "width": width, "height": height,
                    "lod_bias": None, "never_stream": None
                }
                for prop in ("lod_bias", "never_stream"):
                    try:
                        record[prop] = asset.get_editor_property(prop)
                    except Exception:
                        pass
                report["textures"].append(record)
        except Exception as error:
            unreal.log_warning("NeoTokyo asset audit skipped {}: {}".format(path, error))
    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)
    with open(REPORT_PATH, "w", encoding="utf-8") as file:
        json.dump(report, file, indent=2, ensure_ascii=False, default=str)
    unreal.log("NEOTOKYO ASSET AUDIT: {} meshes, {} textures saved to {}".format(
        len(report["meshes"]), len(report["textures"]), REPORT_PATH))
    return {"meshes": len(report["meshes"]),
            "textures": len(report["textures"]), "report_path": REPORT_PATH}
