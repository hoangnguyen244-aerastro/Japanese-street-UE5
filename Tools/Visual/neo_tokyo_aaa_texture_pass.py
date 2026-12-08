# -*- coding: utf-8 -*-
"""UE5.4.4 material/texture import pass, reversible via Git.

Runs from existing headless Phase 1. Never changes meshes, collision, camera,
render profile or any source image. Reports every modified asset.
Names are classified conservatively; ambiguous assets are skipped.
"""
import json
import os
import re
import unreal

ROOT = "/Game/MyAsset/Tokyo"
DEST = os.path.join(unreal.Paths.project_saved_dir(), "NeoTokyoAudit", "aaa_texture_pass.json")
TOKEN_RE = re.compile(r"(^|[_./-])([a-z0-9]+)(?=$|[_./-])")
NORMAL = {"normal", "normals", "nrm"}
COLOR = {"basecolor", "albedo", "diffuse", "color"}
MASK = {"roughness", "metallic", "metalness", "ao", "ambientocclusion", "opacity", "mask"}
HEIGHT = {"height", "displacement"}

def classify(path):
    name = path.split("/")[-1].split(".")[0].lower()
    parts = set(TOKEN_RE.findall(name))  # tokens extracted below
    tokens = {x[1] for x in parts}
    # Long names containing suffixes with no word separators are not guessed.
    found = [role for role, tags in (("normal", NORMAL), ("color", COLOR),
                                     ("mask", MASK), ("height", HEIGHT))
             if tokens.intersection(tags)]
    return found[0] if len(found) == 1 else None

def apply():
    rows = []
    skipped = []
    paths = unreal.EditorAssetLibrary.list_assets(ROOT, recursive=True, include_folder=False)
    for path in sorted(paths):
        role = classify(path)
        if not role:
            continue
        try:
            asset = unreal.EditorAssetLibrary.load_asset(path)
            if not isinstance(asset, unreal.Texture2D):
                continue
            before = {}
            after = {}
            # Only change the two settings with a defensible technical
            # interpretation from a verified filename; never guess channel
            # packing or rewrite source pixels.
            props = {
                "color": {"srgb": True},
                "normal": {"srgb": False, "compression_settings":
                           unreal.TextureCompressionSettings.TC_NORMALMAP},
                "mask": {"srgb": False, "compression_settings":
                         unreal.TextureCompressionSettings.TC_MASKS},
                "height": {"srgb": False},
            }[role]
            for key, value in props.items():
                previous = asset.get_editor_property(key)
                before[key] = str(previous)
                if previous != value:
                    asset.set_editor_property(key, value)
                    after[key] = str(value)
            if after:
                if not unreal.EditorAssetLibrary.save_loaded_asset(asset):
                    raise RuntimeError("Save failed; do not assume modified texture was persisted")
                rows.append({"path": path, "role": role, "before": before, "changed": after})
        except Exception as exc:
            skipped.append({"path": path, "role": role, "error": str(exc)})
            unreal.log_warning("AAA texture correction skipped {}: {}".format(path, exc))
    result = {"root": ROOT, "modified": rows, "skipped": skipped,
              "modified_count": len(rows),
              "notes": [
                  "Only clearly named and classified texture assets are altered.",
                  "Normal maps: linear color and normal compression, not scalar normal strength.",
                  "Masks: linear and masks compression, without assuming channel packing.",
                  "Source texture pixels and imported static meshes unchanged.",
                  "Changes to cooked packages require committing generated .uasset files."
              ]}
    os.makedirs(os.path.dirname(DEST), exist_ok=True)
    with open(DEST, "w", encoding="utf-8") as file:
        json.dump(result, file, indent=2, ensure_ascii=False)
    unreal.log("AAA texture pass modified {} textures; skipped {}.".format(
        len(rows), len(skipped)))
    return result
