# -*- coding: utf-8 -*-
"""Build a modest wet-asphalt PBR master from *existing* Tokyo textures.

Creates M_NT_WetAsphalt_Lookdev; optionally assigns to one loaded road actor.
Does not delete or overwrite imported materials/textures.
This first-pass wetness is spatially uniform unless a ground mask exists;
localized puddles/decals are a separate future authoring step.
"""
import unreal

MATERIAL_PATH = "/Game/NeoTokyo/Materials/M_NT_WetAsphalt_Lookdev"
ROAD_PACKAGE = "/Game/MyAsset/Tokyo/TokyoStreet_UVremapping_Streets_ground"


def find_texture(candidates, suffixes):
    for suffix in suffixes:
        options = [p for p in candidates if
                   "street" in p.lower() and "ground" in p.lower()
                   and suffix in p.lower()]
        if options:
            return unreal.EditorAssetLibrary.load_asset(sorted(options)[0])
    return None


def _find_loaded_road_components():
    """Find loaded road by actor label or Static Mesh path.

    The original mesh may be replaced by a collision-copy mesh.
    """
    matches = []
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors()
    for actor in actors:
        label = actor.get_actor_label().lower()
        for comp in actor.get_components_by_class(unreal.StaticMeshComponent):
            mesh = comp.get_editor_property("static_mesh")
            mesh_path = mesh.get_path_name().split(".")[0].lower() if mesh else ""
            if ("tokyostreet_uvremapping_streets_ground" in label or
                    mesh_path == ROAD_PACKAGE.lower() or
                    "streetsground_collision" in mesh_path):
                matches.append((actor, comp))
    return matches


def _load_road_partition_actor():
    """Load only the road's World Partition actor by GUID (UE 5.4)."""
    details = {"descriptors": 0, "matching_descriptors": 0, "load_error": None}
    try:
        lib = unreal.WorldPartitionBlueprintLibrary
        descs = list(lib.get_actor_descs() or [])
        details["descriptors"] = len(descs)
        matches = []
        for desc in descs:
            fragments = []
            for key in ("label", "name", "actor_label", "actor_name"):
                try:
                    fragments.append(str(desc.get_editor_property(key)))
                except Exception:
                    pass
            if "tokyostreet_uvremapping_streets_ground" in " ".join(fragments).lower():
                matches.append(desc)
        details["matching_descriptors"] = len(matches)
        if len(matches) == 1:
            guid = matches[0].get_editor_property("guid")
            lib.load_actors([guid])
            unreal.log("NeoTokyo: requested World Partition road actor load {}".format(guid))
        elif len(matches) > 1:
            details["load_error"] = "Ambiguous road descriptors"
    except Exception as err:
        details["load_error"] = str(err)
        unreal.log_warning("NeoTokyo: World Partition road load failed: {}".format(err))
    return details


def build_wet_asphalt():
    assets = unreal.EditorAssetLibrary
    paths = assets.list_assets("/Game/MyAsset/Tokyo", recursive=True, include_folder=False)
    base = find_texture(paths, ("basecolor", "base_color", "albedo", "diffuse"))
    normal = find_texture(paths, ("_normal", "_n."))
    roughness = find_texture(paths, ("roughness",))
    if not isinstance(base, unreal.Texture2D):
        unreal.log_warning("NeoTokyo: ground albedo not found; leaving street material unchanged")
        return {"result": "skipped", "reason": "No verified ground albedo"}
    if assets.does_asset_exist(MATERIAL_PATH):
        mat = assets.load_asset(MATERIAL_PATH)
        if not isinstance(mat, unreal.Material):
            raise RuntimeError("Existing wet asphalt path is not a Material")
    else:
        folder, name = MATERIAL_PATH.rsplit("/", 1)
        assets.make_directory(folder)
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            name, folder, unreal.Material, unreal.MaterialFactoryNew())
        if not mat:
            raise RuntimeError("Cannot create new asphalt material")
        edit = unreal.MaterialEditingLibrary
        albedo = edit.create_material_expression(
            mat, unreal.MaterialExpressionTextureSampleParameter2D, -800, -350)
        albedo.set_editor_property("parameter_name", "AsphaltBaseColor")
        albedo.set_editor_property("texture", base)
        if not edit.connect_material_property(
                albedo, "RGB", unreal.MaterialProperty.MP_BASE_COLOR):
            raise RuntimeError("Could not connect base color to asphalt material")
        if isinstance(normal, unreal.Texture2D):
            norm = edit.create_material_expression(
                mat, unreal.MaterialExpressionTextureSampleParameter2D, -800, 0)
            norm.set_editor_property("parameter_name", "AsphaltNormal")
            norm.set_editor_property("texture", normal)
            try:
                norm.set_editor_property(
                    "sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
            except Exception:
                unreal.log_warning("NeoTokyo: normal sampler defaulting to texture's type")
            edit.connect_material_property(norm, "RGB", unreal.MaterialProperty.MP_NORMAL)
        def scalar(name, value, x, y):
            node = edit.create_material_expression(
                mat, unreal.MaterialExpressionScalarParameter, x, y)
            node.set_editor_property("parameter_name", name)
            node.set_editor_property("default_value", float(value))
            return node
        dry = scalar("DryRoughness", 0.66, -760, 250)
        wet = scalar("WetRoughness", 0.17, -760, 430)
        amount = scalar("Wetness", 0.60, -760, 600)
        lerp = edit.create_material_expression(
            mat, unreal.MaterialExpressionLinearInterpolate, -200, 320)
        edit.connect_material_expressions(dry, "", lerp, "A")
        edit.connect_material_expressions(wet, "", lerp, "B")
        if isinstance(roughness, unreal.Texture2D):
            mask = edit.create_material_expression(
                mat, unreal.MaterialExpressionTextureSampleParameter2D, -760, 800)
            mask.set_editor_property("parameter_name", "GroundWetnessMask")
            mask.set_editor_property("texture", roughness)
            multiply = edit.create_material_expression(
                mat, unreal.MaterialExpressionMultiply, -380, 660)
            edit.connect_material_expressions(mask, "R", multiply, "A")
            edit.connect_material_expressions(amount, "", multiply, "B")
            edit.connect_material_expressions(multiply, "", lerp, "Alpha")
        else:
            edit.connect_material_expressions(amount, "", lerp, "Alpha")
        if not edit.connect_material_property(
                lerp, "", unreal.MaterialProperty.MP_ROUGHNESS):
            raise RuntimeError("Could not connect wet roughness")
        edit.recompile_material(mat)
        if not assets.save_loaded_asset(mat):
            raise RuntimeError("Could not save wet asphalt material")

    targets = _find_loaded_road_components()
    load_report = {"attempted": False}
    if not targets:
        load_report = _load_road_partition_actor()
        load_report["attempted"] = True
        targets = _find_loaded_road_components()
    unreal.log("NeoTokyo: {} road component candidates after WP load".format(len(targets)))
    original = []
    if len(targets) == 1:
        actor, component = targets[0]
        if component.get_num_materials() == 1:
            prior = component.get_material(0)
            original.append(prior.get_path_name() if prior else None)
            component.modify()
            component.set_material(0, mat)
            unreal.log("NeoTokyo: wet asphalt assigned to loaded street actor")
            return {"result": "assigned", "material": MATERIAL_PATH,
                    "original_materials": original, "actor": actor.get_actor_label(),
                    "world_partition": load_report}
    unreal.log_warning(
        "NeoTokyo: material created but not assigned; found {} loaded street components. "
        "World Partition may not have loaded the street.".format(len(targets)))
    return {"result": "created_unassigned", "material": MATERIAL_PATH,
            "street_components_found": len(targets),
            "world_partition": load_report}
