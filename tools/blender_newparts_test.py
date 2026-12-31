"""Adds parts to an imported car in a background Blender, exports, and checks they arrive.

    blender -b --factory-startup --python tools/blender_newparts_test.py -- <car.model> <out folder>

1. A new object (a cube with a new Blur material and a new picture) under an element.
2. A material slot added to an imported mesh, with some of its faces moved into it, and
   the same slot in the mesh of the next detail level, with fewer faces.
3. An existing part's slot switched to another effect the model has (a new part takes
   its faces, the old one stops being drawn).
4. An effect the model doesn't have, on a new object: must be reported and skipped.
5. A part switched to an effect of the game's cars that the model doesn't have: it is added, no face is lost, and an
   empty texture slot is plain.
6. A part switched to an effect that nothing in the model is like: it keeps its faces.
The result must read back, hold the new parts with the right effects and import again.
"""

import importlib.util
import os
import sys

import bmesh
import bpy
import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from blur import chunks, parts, scene  # noqa: E402


def load_addon():
    spec = importlib.util.spec_from_file_location("blur_model_tools", os.path.join(REPO, "__init__.py"),
                                                  submodule_search_locations=[REPO])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["blur_model_tools"] = mod
    spec.loader.exec_module(mod)
    mod.register()
    return mod


def read_scene(path):
    data = open(path, "rb").read()
    p = chunks.find_path(chunks.parse(data), "Scene")[-1]
    return scene.read(data, p.payload_offset, p.offset + p.size)


def effect_of(s, p):
    table = p.rl["values"] if "values" in p.rl else p.rl["materials"]["values"]
    return p.rl["materials"]["types"][table["sets"][p.values]["type"]]["effect"]


def drawn_faces(meshes):
    return sum(len(o.data.polygons) for o in meshes)


def pictures(mod, objects, effect):
    """What the textures of the materials with this effect are called, for each input."""
    out = {}
    for obj in objects:
        for slot in obj.material_slots:
            if mod.materials.material_effect(slot.material).lower() == effect.lower():
                for node in slot.material.node_tree.nodes:
                    if node.type == "TEX_IMAGE" and node.image:
                        out.setdefault(node.name, set()).add(node.image.name.split(".")[0])
    return out


def switch(mod, path, out, effect, wanted):
    """Imports `path`, gives one part of its body another effect, exports: (faces before, meshes after, the notes)."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    bpy.ops.import_scene.blur_model(filepath=path)
    root = next(o for o in bpy.data.objects if "blur_model" in o)
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and "blur_parts" in o and not o.get("blur_shadow")]
    obj, slot = next((o, i) for o in meshes for i, s in enumerate(o.material_slots)
                     if mod.materials.material_effect(s.material).lower().startswith(wanted)
                     and any(p.material_index == i for p in o.data.polygons))
    mat = obj.material_slots[slot].material.copy()
    obj.material_slots[slot].material = mat
    mod.materials.setup_material(mat, effect)
    for node in mat.node_tree.nodes:
        if node.type == "TEX_IMAGE" and node.name != mod.materials.PREVIEW_NODE:
            node.image = None
    before = drawn_faces(meshes)
    _summary, notes = mod.exporter.export_model(bpy.context, root, path, out)
    for note in notes:
        print("  note:", note)
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    for img in list(bpy.data.images):
        bpy.data.images.remove(img)
    bpy.ops.import_scene.blur_model(filepath=out)
    after = [o for o in bpy.data.objects if o.type == "MESH" and "blur_parts" in o and not o.get("blur_shadow")]
    return before, after, notes


def check(label, ok):
    print(("PASS " if ok else "FAIL ") + label)


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    path, out_dir = args[0], args[1]
    os.makedirs(out_dir, exist_ok=True)
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    mod = load_addon()
    bpy.ops.import_scene.blur_model(filepath=path, all_lods=True)
    root = next(o for o in bpy.data.objects if "blur_model" in o)
    coll = root.users_collection[0]
    bpy.context.view_layer.objects.active = root

    # 1. a new cube under the exterior element, Default effect with a new picture
    exterior = next(o for o in bpy.data.objects if o.type == "EMPTY" and o.name.lower() == "e_exterior")
    me = bpy.data.meshes.new("my_spoiler")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=0.4)
    bm.to_mesh(me)
    bm.free()
    me.uv_layers.new(name="UVMap")
    cube = bpy.data.objects.new("my_spoiler", me)
    coll.objects.link(cube)
    cube.parent = exterior
    cube.location = (0, -2.0, 1.2)
    mat = mod.materials.new_material("veh_Default_b_c_f_h.fx", "my spoiler mat")
    pic = bpy.data.images.new("spoiler_carbon", 64, 64)
    pic.generated_color = (0.1, 0.1, 0.1, 1)
    mod.materials.assign_image(mat, "g_MeshTexture", pic)
    me.materials.append(mat)

    # 2. a new slot on the bonnet mesh: half its faces become glass, and seen from farther away a tenth
    everything = [o for o in bpy.data.objects if o.type == "MESH" and "blur_parts" in o and not o.get("blur_shadow")]
    meshes = [o for o in everything if o["blur_lod"] == 0]
    bonnet = next(o for o in meshes if "bonnet" in o.name.lower())
    bonnet_element = bonnet["blur_element"]
    farther = next(o for o in everything if o["blur_lod"] == 1 and o["blur_element"] == bonnet_element)
    glass = next(m for m in bpy.data.materials if mod.materials.material_effect(m).lower().startswith("veh_glass"))
    glass_faces = []
    for mesh, share in ((bonnet, 2), (farther, 10)):
        mesh.data.materials.append(glass)
        chosen = mesh.data.polygons[: len(mesh.data.polygons) // share]
        for poly in chosen:
            poly.material_index = len(mesh.data.materials) - 1
        glass_faces.append(len(chosen))

    # 3. switch a door's first slot to the Matt effect (tyres use it)
    door = next(o for o in meshes if "door_left" in o.name.lower())
    matt = next(m for m in bpy.data.materials if mod.materials.material_effect(m).lower().startswith("veh_matt"))
    switched_key = str(door["blur_parts"]).split(";")[0]
    door.material_slots[0].material = matt

    # 4. an effect the car doesn't use
    me2 = bpy.data.meshes.new("water_test")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=0.2)
    bm.to_mesh(me2)
    bm.free()
    w = bpy.data.objects.new("water_test", me2)
    coll.objects.link(w)
    w.parent = root
    me2.materials.append(mod.materials.new_material("Water_NL_NV.fx"))

    out = os.path.join(out_dir, "newparts.model")
    print("EXPORT", bpy.ops.export_scene.blur_model(filepath=out, source=path))

    a, b = read_scene(path), read_scene(out)
    pa = [p for p in parts.parts(a) if p.kind == "static"]
    pb = [p for p in parts.parts(b) if p.kind == "static"]
    # the spoiler, the bonnet's glass slot, the door slot moved to another effect
    check(f"three new parts ({len(pa)} -> {len(pb)})", len(pb) == len(pa) + 3)
    effects_b = [effect_of(b, p) for p in pb]
    check("a new veh_Default_b_c_f_h part exists",
          sum(e.lower() == "veh_default_b_c_f_h.fx" for e in effects_b) > sum(
              effect_of(a, p).lower() == "veh_default_b_c_f_h.fx" for p in pa))
    old_switched = next(p for p in parts.parts(a) if p.key == switched_key)
    still = [p for p in pb if p.record["w"][4] == old_switched.record["w"][4]
             and effect_of(b, p) == effect_of(a, old_switched) and p.lods[0][1]]
    check("the switched door part isn't drawn with its old effect any more", not any(
        p.lods[0][1] and p.lods[0][2] == old_switched.lods[0][2] and p.lods[0][1] == old_switched.lods[0][1]
        for p in still))
    rl = parts.render_lists(b)[0][1]
    six_sum = sum(x["w"][0] for x in rl["six"]["items"])
    check(f"buckets add up ({six_sum} == {len(rl['static']['items'])})", six_sum == len(rl["static"]["items"]))
    check("one box per part", len(rl["bounds_a"]["items"]) == len(rl["static"]["items"]))
    lod = rl["lod_a"]
    check("visibility rows have a bit per part", lod["b"] == (len(rl["static"]["items"]) + 7) // 8)
    pane = next(p for p in pb if p.element == bonnet_element and effect_of(b, p).lower().startswith("veh_glass"))
    indices = np.frombuffer(parts.index_buffer(b, pane.ib)["blob"]["data"], np.uint16)
    drawn = [len(parts.triangles(indices[start:start + count], pane.primitive)) for start, count, _, _ in pane.lods]
    check(f"the new glass has detail levels of its own ({glass_faces} faces -> {drawn})", drawn[:2] == glass_faces and set(drawn[2:]) == {drawn[1]})
    check("the new picture is stored", any(t["name"] == "spoiler_carbon" for t in b["scene"]["keyed"]))

    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    print("REIMPORT", bpy.ops.import_scene.blur_model(filepath=out))
    names = {n.image.name.split(".")[0] for m in bpy.data.materials if m.node_tree
             for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image}
    check("re-imported: the spoiler's picture is used", "spoiler_carbon" in names)
    ext = [o for o in bpy.data.objects if o.type == "MESH" and o.name.lower().startswith("e_exterior")]
    zs = [max((o.matrix_world @ v.co).z for v in o.data.vertices) for o in ext]
    print("  exterior mesh top", np.round(zs, 2))

    # 5. an effect of other cars
    has = {e.lower() for e in mod.exporter.effects_of(path)}
    absent = next(e for e in mod.materials.presets() if e.lower().startswith("veh_matt") and e.lower() not in has
                  and mod.materials.texture_inputs(e) == ["g_MeshTexture"] and "_c_" in e.lower())
    before, after, notes = switch(mod, path, out, absent, "veh_neon")
    check(f"{absent}, which the model doesn't have: no face is lost ({before} -> {drawn_faces(after)})", before == drawn_faces(after))
    check("... it is in the model now", absent.lower() in {e.lower() for e in mod.exporter.effects_of(out)})
    check("... and the export says so", any("added to the model as a new effect" in n for n in notes))
    shown = pictures(mod, after, absent)
    check(f"... and its empty slot is plain ({shown})", shown.get("g_MeshTexture") == {"plain_grey"})
    before, after, notes = switch(mod, path, out, "veh_Matt_c_f_h.fx", "veh_neon")
    check("an empty slot for bumps is flat", "plain_nrm" in pictures(mod, after, "veh_Matt_c_f_h.fx").get("g_BumpTexture", ()))

    # 6. nothing in the model is like it
    before, after, notes = switch(mod, path, out, "Water_NL_NV.fx", "veh_neon")
    check(f"nothing like it in the model: the part stays ({before} -> {drawn_faces(after)})", before == drawn_faces(after))
    check("... and the export says so", any("it keeps veh_Neon".lower() in n.lower() for n in notes))


main()
