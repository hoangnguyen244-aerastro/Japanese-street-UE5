# -*- coding: utf-8 -*-
"""Build four reusable PBR material masters in UE5.4.4 without overwriting art.

Created materials are intentionally NOT assigned in bulk to existing actors:
actor/material-slot semantics cannot be inferred safely from filenames.
Any existing material is preserved. The road retains its tested wet-asphalt
material until v2 road A/B validation.
"""
import json
import os
import unreal

FOLDER = "/Game/NeoTokyo/Materials/AAA"
REPORT = os.path.join(unreal.Paths.project_saved_dir(), "NeoTokyoAudit", "aaa_material_library.json")
DEFINITIONS = {
    "M_NT_Master_UrbanSurface": {"base": (0.23, 0.24, 0.25), "rough": 0.76, "metal": 0.0, "grime": 0.13},
    "M_NT_Master_Metal": {"base": (0.27, 0.30, 0.33), "rough": 0.46, "metal": 0.9, "grime": 0.09},
    "M_NT_Master_AsphaltWet": {"base": (0.075, 0.082, 0.095), "rough": 0.37, "metal": 0.0, "grime": 0.12},
    "M_NT_Master_GlassNeon": {"base": (0.09, 0.14, 0.20), "rough": 0.23, "metal": 0.0, "grime": 0.045},
}

def add_param(mat, cls, name, default, x, y):
    p = unreal.MaterialEditingLibrary.create_material_expression(mat, cls, x, y)
    p.set_editor_property("parameter_name", name)
    p.set_editor_property("default_value", default)
    return p

def link(a, to, target=""):
    unreal.MaterialEditingLibrary.connect_material_expressions(a, "", to, target)

def create():
    asset = unreal.EditorAssetLibrary
    asset.make_directory(FOLDER)
    created = []
    existing = []
    failures = []
    for name, cfg in DEFINITIONS.items():
        path = FOLDER + "/" + name
        if asset.does_asset_exist(path):
            existing.append(path)
            continue
        try:
            mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
                name, FOLDER, unreal.Material, unreal.MaterialFactoryNew())
            if not mat:
                raise RuntimeError("create_asset returned None")
            editor = unreal.MaterialEditingLibrary
            color = add_param(mat, unreal.MaterialExpressionVectorParameter,
                              "BaseColorTint",
                              unreal.LinearColor(cfg["base"][0], cfg["base"][1], cfg["base"][2], 1),
                              -700, -350)
            rough = add_param(mat, unreal.MaterialExpressionScalarParameter,
                              "Roughness", float(cfg["rough"]), -700, -100)
            metal = add_param(mat, unreal.MaterialExpressionScalarParameter,
                              "Metallic", float(cfg["metal"]), -700, 100)
            grime = add_param(mat, unreal.MaterialExpressionScalarParameter,
                              "GrimeAmount", float(cfg["grime"]), -700, 300)
            # Procedural low-frequency modulation to break up perfectly uniform
            # roughness. Noise is modest, and the scalar remains physically valid.
            noise = editor.create_material_expression(
                mat, unreal.MaterialExpressionNoise, -700, 500)
            # Clamp noise to [0,1]; grime only affects roughness, not metallic.
            multiply = editor.create_material_expression(
                mat, unreal.MaterialExpressionMultiply, -400, 380)
            editor.connect_material_expressions(noise, "", multiply, "A")
            editor.connect_material_expressions(grime, "", multiply, "B")
            addition = editor.create_material_expression(
                mat, unreal.MaterialExpressionAdd, -200, -50)
            editor.connect_material_expressions(rough, "", addition, "A")
            editor.connect_material_expressions(multiply, "", addition, "B")
            clamp = editor.create_material_expression(
                mat, unreal.MaterialExpressionClamp, 0, -50)
            clamp.set_editor_property("min_default", 0.04)
            clamp.set_editor_property("max_default", 0.96)
            editor.connect_material_expressions(addition, "", clamp, "Input")
            editor.connect_material_property(color, "", unreal.MaterialProperty.MP_BASE_COLOR)
            editor.connect_material_property(clamp, "", unreal.MaterialProperty.MP_ROUGHNESS)
            editor.connect_material_property(metal, "", unreal.MaterialProperty.MP_METALLIC)
            editor.recompile_material(mat)
            if not asset.save_loaded_asset(mat):
                raise RuntimeError("Could not save master material")
            created.append(path)
        except Exception as exc:
            failures.append({"name": name, "error": str(exc)})
            unreal.log_warning("AAA master material {} failed: {}".format(name, exc))
    result = {"created": created, "existing_preserved": existing, "errors": failures,
              "assigned_to_scene": False,
              "note": "Material palette prototypes only. No replacement of imported art or tested road material."}
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
    return result
