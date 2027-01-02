"""Lights in the cabin: where a light hangs, what the file says about it, and that the model stays the same.

    blender -b --factory-startup --python tools/blender_lamps_test.py -- <car.model> <out folder>
"""

import importlib.util
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("blur_model_tools", os.path.join(REPO, "__init__.py"), submodule_search_locations=[REPO])
addon = importlib.util.module_from_spec(spec)
sys.modules["blur_model_tools"] = addon
spec.loader.exec_module(addon)
addon.register()
from blur_model_tools import editing, exporter, lamps  # noqa: E402

path, folder = sys.argv[sys.argv.index("--") + 1:]
os.makedirs(folder, exist_ok=True)
failed = []


def check(label, ok, saw=""):
    print(("PASS " if ok else "FAIL ") + label + f"   {saw}")
    if not ok:
        failed.append(label)


def near(a, b, off=1e-3):
    return all(abs(x - y) <= off for x, y in zip(a, b, strict=True))


def written():
    """What the button has written, read as the plugin reads it."""
    bpy.ops.scene.blur_cabin_lights()
    text = bpy.data.texts[f"{root.name} cabin lights"].as_string()
    return json.loads("{" + text[text.index('"cabin"'):] + "}")["cabin"]


def said():
    return [text for _icon, text, _o in editing._found["lines"]]


for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj)
bpy.ops.import_scene.blur_model(filepath=path)
root = next(o for o in bpy.data.objects if "blur_model" in o)
plain, seen = (os.path.join(folder, name) for name in ("plain.model", "with lights.model"))
exporter.export_model(bpy.context, root, path, plain)

# at the 3D cursor, and then where a user puts it
bpy.context.scene.cursor.location = (0.1, 0.3, 0.7)
bpy.context.view_layer.objects.active = root
bpy.ops.scene.blur_add_cabin_light(name="reading_Left")
light = lamps.of(root)[0]
check("it hangs at the 3D cursor and looks down", near(exporter._world(light).translation, (0.1, 0.3, 0.7)) and light[lamps.MARK] == "reading Left", tuple(exporter._world(light).translation))
now = written()["reading Left"]["cookie"]
check("the file has right, up, forward", now["from"] == [0.1, 0.7, 0.3] and near(now["towards"], [0.1, 0.7 - 1.3, 0.3]), now)
check("and the usual numbers", now["angle"] == 75 and now["reach"] == 1.3 and now["colour"] == "FFE0B2" and now["intensity"] == 1, now)
check("it says that no lamp is there", any("no lamp for reading Left" in line for line in said()), said())

light.location = (-0.2, 0.25, 0.75)
light.rotation_euler = (math.radians(30), 0, 0)
light.data.spot_size = math.radians(50)
light.data.color = (1, 0.5, 0)
light.blur_cabin_light_view.reach = 2
light.blur_cabin_light_view.intensity = 2.5
now = written()["reading Left"]["cookie"]
check("moved and turned by hand", now["from"] == [-0.2, 0.75, 0.25] and near(now["towards"], [-0.2, 0.75 - 2 * math.cos(math.radians(30)), 0.25 + 2 * math.sin(math.radians(30))]), now)
check("with other numbers", (now["angle"], now["reach"], now["colour"], now["intensity"]) == (50, 2, "FF8000", 2.5), now)
bpy.ops.scene.blur_add_cabin_light(name="Reading Left")
check("the same name selects it", len(lamps.of(root)) == 1 and bpy.context.active_object is light)

# at a lamp of the model
part = next(o for o in bpy.data.objects if o.type == "EMPTY" and o.name.lower().startswith("e_interior"))
mesh = bpy.data.meshes.new("lamp")
mesh.from_pydata([(0, 0, 0), (0.1, 0, 0), (0, 0.1, 0)], [], [(0, 1, 2)])
lamp = bpy.data.objects.new("lamp", mesh)
part.users_collection[0].objects.link(lamp)
lamp.location = (0.3, 0.1, 0.6)
bpy.context.view_layer.update()
for obj in bpy.context.selected_objects:
    obj.select_set(False)
lamp.select_set(True)
bpy.context.view_layer.objects.active = part
bpy.ops.object.blur_new_part(name="e_CabinLight_Glove_Box", take=True)
bpy.context.view_layer.objects.active = lamp
found = lamps.lamp_at(lamp)
check("a lamp of the model gives the name and the place", found is not None and found[0] == "Glove Box" and near(found[1], (0.35, 0.15, 0.6)), found)
bpy.ops.scene.blur_add_cabin_light(name="Glove Box")
now = written()
check("two lights", set(now) == {"reading Left", "Glove Box"} and near(now["Glove Box"]["cookie"]["from"], [0.35, 0.6, 0.15]), now)
check("nobody misses the lamp that is there", not any("Glove Box" in line and "no lamp" in line for line in said()), said())

# a car that stands elsewhere, turned round
before = now
root.matrix_basis = Matrix.Translation((7, -3, 0.4)) @ Matrix.Rotation(math.pi / 2, 4, "Z")
bpy.context.view_layer.update()
check("the numbers belong to the car", written() == before)
root.matrix_basis = Matrix.Identity(4)

lamps.called(root, "glovebox")[lamps.MARK] = "READING_LEFT"
try:
    result = written()
except RuntimeError as problem:
    result = str(problem)
check("two with the same name are refused", "Two lights are called" in str(result), result)
bpy.data.objects.remove(next(o for o in bpy.data.objects if o.type == "EMPTY" and "CabinLight" in o.name))
bpy.data.objects.remove(lamp)
exporter.export_model(bpy.context, root, path, seen)
check("the export doesn't mind the lights", open(plain, "rb").read() == open(seen, "rb").read())

print("FAILED:" if failed else "ALL PASSED", *failed)
sys.exit(1 if failed else 0)
