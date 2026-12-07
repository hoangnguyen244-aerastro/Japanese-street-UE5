# -*- coding: utf-8 -*-
"""UE5.4 read-only audit for visual cleanup (World Partition loaded actors only)."""
import json
import os
import unreal

world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
if not world or "Level2_Tokyo" not in world.get_path_name():
    raise RuntimeError("Open Level2_Tokyo outside PIE")
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors()
report = {"world": world.get_path_name(), "loaded_actor_count": len(actors),
          "lights": [], "meshes": [], "player_starts": [], "warnings": [],
          "scope": "Loaded actors only; read-only"}
def read(obj, key):
    try:
        return str(obj.get_editor_property(key))
    except Exception:
        return "unavailable"
for actor in actors:
    name = actor.get_actor_label()
    if isinstance(actor, unreal.PlayerStart):
        p = actor.get_actor_location()
        report["player_starts"].append({"name": name, "location_cm": [p.x,p.y,p.z]})
    for comp in actor.get_components_by_class(unreal.LightComponentBase):
        report["lights"].append({"actor": name, "component": comp.get_name(),
            "class": comp.get_class().get_name(), "intensity": read(comp,"intensity"),
            "cast_shadows": read(comp,"cast_shadows"),
            "attenuation_radius": read(comp,"attenuation_radius")})
    for comp in actor.get_components_by_class(unreal.StaticMeshComponent):
        mesh = comp.get_editor_property("static_mesh")
        if not mesh:
            continue
        center, half = actor.get_actor_bounds(False)
        mats = []
        for i in range(comp.get_num_materials()):
            mat = comp.get_material(i)
            mats.append(mat.get_path_name() if mat else "None")
        report["meshes"].append({"actor": name, "mesh": mesh.get_path_name(),
             "half_bounds_cm": [half.x,half.y,half.z],
             "center_cm": [center.x,center.y,center.z], "materials": mats})
        if not mats or any(m=="None" for m in mats):
            report["warnings"].append({"actor":name,"reason":"Unassigned material slot"})
        if max(half.x,half.y,half.z)>4000:
            report["warnings"].append({"actor":name,"reason":"Very large mesh bounds; inspect background/proxy"})
out = os.path.join(unreal.Paths.project_saved_dir(),"NeoTokyoAudit")
os.makedirs(out,exist_ok=True)
path = os.path.join(out,"visual_scene_audit.json")
with open(path,"w",encoding="utf-8") as f:
    json.dump(report,f,indent=2,ensure_ascii=False)
unreal.log("NEOTOKYO VISUAL AUDIT: " + path)
unreal.log("Loaded lights {} meshes {} candidate warnings {}".format(
    len(report["lights"]),len(report["meshes"]),len(report["warnings"])))
