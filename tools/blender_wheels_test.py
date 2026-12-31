"""Make Wheels on a car whose wheels are whole: a rim of the game is put back on its car, cut off again, and compared.

    blender -b --factory-startup --python tools/blender_wheels_test.py -- <renault_meganetrophy_stock.model> <its file of models/vehicles/wheels> <out folder>
"""

import importlib.util
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("blur_model_tools", os.path.join(REPO, "__init__.py"), submodule_search_locations=[REPO])
addon = importlib.util.module_from_spec(spec)
sys.modules["blur_model_tools"] = addon
spec.loader.exec_module(addon)
addon.register()
from blur_model_tools import animation, donor, editing, exporter, wheels  # noqa: E402
from blur_model_tools.blur import names  # noqa: E402

car_path, rim_path, folder = sys.argv[sys.argv.index("--") + 1:]
os.makedirs(folder, exist_ok=True)
SCALE, DEPTH = {"front": 0.507, "back": 0.507}, {"front": 0.107, "back": 0.113}       # how this car has them, in the data of the game
failed = []


def check(label, ok, saw=""):
    print(("PASS " if ok else "FAIL ") + label + f"   {saw}")
    if not ok:
        failed.append(label)


def bring(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.blur_model(filepath=path)
    return next(o for o in bpy.data.objects if "blur_model" in o and o not in before)


def own(name, mesh, matrix, coll):
    """A mesh the way it comes from another program: without anything of Blur but its name."""
    obj = bpy.data.objects.new(name, mesh.copy())
    obj.data.transform(matrix)
    if matrix.is_negative:
        obj.data.flip_normals()
    coll.objects.link(obj)
    return obj


for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj)
giver, rim_root = bring(car_path), bring(rim_path)
rim = next(o for o in rim_root.users_collection[0].all_objects if o.type == "MESH" and animation.part_name(o.parent).lower() == "m_alloy")
mine = bpy.data.collections.new("Whole Wheels")
bpy.context.scene.collection.children.link(mine)
bpy.context.view_layer.update()
to_car = giver.matrix_world.inverted()
hubs = {names.meaning(animation.part_name(p))[1]: (to_car @ p.matrix_world).translation for p in animation.part_objects(giver)
        if (names.meaning(animation.part_name(p)) or ("",))[0] == "wheel"}
rings, body = {}, None
for obj in donor.drawn_meshes(giver):
    part = animation.part_name(animation.part_of(obj.parent))
    kind = names.meaning(part)
    if obj.get("blur_lod"):
        continue
    if kind and kind[0] in ("tyre", "alloyrim") and kind[1] in wheels.CORNERS:
        made = own(part, obj.data, to_car @ obj.matrix_world, mine)
        if kind[0] == "alloyrim":
            rings[kind[1]] = rings.get(kind[1], 0) + len(made.data.polygons)
    elif part.lower() == "e_exterior":
        own("body", obj.data, to_car @ obj.matrix_world, mine)
for corner, outwards in wheels.CORNERS.items():
    end = "front" if corner.startswith("front") else "back"
    place = Matrix.Translation(hubs[corner] + Vector((outwards * DEPTH[end], 0, 0))) @ Matrix.Diagonal((outwards * SCALE[end], SCALE[end], SCALE[end], 1))
    own("e_AlloyRim_" + {"frontright": "FrontRight", "frontleft": "FrontLeft", "backright": "BackRight", "backleft": "BackLeft"}[corner],
        rim.data, place, mine)
spokes = len(rim.data.polygons)

chosen = bpy.context.scene.blur_car
chosen.donor, chosen.car = giver.users_collection[0], mine
bpy.ops.scene.blur_add_missing()
root = donor.root_in(mine)
check("the check says that the spokes are still in the car", any("click Make Wheels" in text for _i, text, _o in editing.check(bpy.context, root)))
print("MAKE", bpy.ops.scene.blur_make_wheels(filepath=rim_path))
for line in editing._found["lines"]:
    print("  ", line[1])
check("and doesn't afterwards", not any("click Make Wheels" in text for _i, text, _o in editing.check(bpy.context, root)))



def alloy():
    """The meshes of the rim that was made, those for near by."""
    root_there = next(o for o in bpy.data.objects if o.get("blur_rims_of") == root.name)
    return [o for o in root_there.users_collection[0].all_objects
            if o.type == "MESH" and animation.part_name(o.parent).lower() == "m_alloy" and not o.get("blur_lod")]


numbers = {}
for line in bpy.data.texts["Whole Wheels numbers"].as_string().splitlines():
    if " = " in line:
        field, value = line.strip().split(" = ")
        numbers[field] = float(value)
print("  ", numbers)
for word, end in (("Front", "front"), ("Rear", "back")):
    check(f"the size of the {end} rims is that of the game", abs(numbers[f"wheelScale{word}"] / SCALE[end] - 1) < 0.02, numbers[f"wheelScale{word}"])
    # how far out the zero point of the file is may be another one: what counts is where the lip is
    lip = max(v.co.x for v in rim.data.vertices) * SCALE[end] + DEPTH[end]
    mine_lip = max(v.co.x for o in alloy() for v in o.data.vertices) * numbers[f"wheelScale{word}"] + numbers[f"wheelDepth{word}"]
    check(f"the {end} lip stands where it stood", abs(mine_lip - lip) < 0.005, (round(mine_lip, 4), round(lip, 4)))
check("the hubs are where they were", abs(numbers["wheelBase"] - (hubs["frontleft"].y - hubs["backleft"].y)) < 0.002, numbers["wheelBase"])
left = {}
for corner, objects in wheels._rims(root).items():
    left[corner] = sum(len(o.data.polygons) for o in objects)
check("the rings stay in the car", all(left[c] >= 0.75 * rings[c] for c in rings), (left, rings))
check("the spokes are all in the rim file", sum(len(o.data.polygons) for o in alloy()) >= 0.9 * spokes, (sum(len(o.data.polygons) for o in alloy()), spokes))

first = [len(o.data.polygons) for o in alloy()]
bpy.ops.scene.blur_make_wheels(filepath=rim_path)
made_roots = [o for o in bpy.data.objects if o.get("blur_rims_of") == root.name]
check("a second click begins with the whole rims again", len(made_roots) == 1 and [len(o.data.polygons) for o in alloy()] == first, first)

bpy.context.view_layer.update()
beside = [made_roots[0].matrix_world @ v.co for o in alloy() for v in o.data.vertices]
check("the large rim stands beside the car", min(v.x for v in beside) > max((o.matrix_world @ v.co).x for o in donor.drawn_meshes(root) for v in o.data.vertices))
out = os.path.join(folder, "rims.model")
exporter.export_model(bpy.context, made_roots[0], rim_path, out)
known, result = donor.Donor(rim_path), donor.Donor(out)
sizes = [[sum(len(car.sd.triangles(p, level)) for p in car.sd.parts
              if level < len(p.lods) and car.elements[p.element].name.lower() == "m_alloy") for level in range(4)] for car in (known, result)]
middle = [np.abs(car.whole).max() for car in (known, result)]
check("and in its file it is where the game wants it", abs(middle[0] - middle[1]) < 0.05, middle)
check("the rim file has a rim at each distance, simpler and simpler", all(sizes[1]) and sizes[1] == sorted(sizes[1], reverse=True), sizes)
print("FAILED:" if failed else "ALL PASSED", *failed)
sys.exit(1 if failed else 0)
