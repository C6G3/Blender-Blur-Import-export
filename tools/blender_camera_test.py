"""The camera behind the car: where it stands, its numbers, and what becomes of it when a user moves it.

    blender -b --factory-startup --python tools/blender_camera_test.py -- <car.model> <out folder>
"""

import importlib.util
import math
import os
import sys

import bpy
from mathutils import Euler, Matrix, Vector

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("blur_model_tools", os.path.join(REPO, "__init__.py"), submodule_search_locations=[REPO])
addon = importlib.util.module_from_spec(spec)
sys.modules["blur_model_tools"] = addon
spec.loader.exec_module(addon)
addon.register()
from blur_model_tools import camera, donor, editing, exporter  # noqa: E402

path, folder = sys.argv[sys.argv.index("--") + 1:]
os.makedirs(folder, exist_ok=True)
failed = []


def check(label, ok, saw=""):
    print(("PASS " if ok else "FAIL ") + label + f"   {saw}")
    if not ok:
        failed.append(label)


def near(a, b, off=1e-4):
    return all(abs(x - y) <= off for x, y in zip(a, b, strict=True))


def said():
    return [text for _icon, text, _o in editing._found["lines"]]


for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj)
bpy.ops.import_scene.blur_model(filepath=path)
root = next(o for o in bpy.data.objects if "blur_model" in o)
plain, seen = (os.path.join(folder, name) for name in ("plain.model", "with camera.model"))
exporter.export_model(bpy.context, root, path, plain)

# where the game has it in most of its cars
check("without a camera there are no numbers", bpy.ops.scene.blur_camera_numbers.poll() and camera.of(root) is None)
bpy.ops.scene.blur_add_chase_camera()
there = camera.of(root)
check("it stands 4.65 m behind and 1.4 m up", near(there.matrix_basis.translation, (0, -4.65, 1.4)), tuple(there.matrix_basis.translation))
way = there.matrix_basis.to_3x3() @ Vector((0, 0, -1))
check("it looks ahead, 8 degrees down", near(way, (0, math.cos(math.radians(8)), -math.sin(math.radians(8)))), tuple(way))
check("65 degrees from bottom to top", near([camera.numbers(there)["fov"]], [65], 1e-3), camera.numbers(there)["fov"])
check("it is the camera of the scene", bpy.context.scene.camera is there)
bpy.ops.scene.blur_add_chase_camera()
check("a second click makes no second one", len([o for o in bpy.data.objects if o.type == "CAMERA"]) == 1)
bpy.ops.scene.blur_camera_numbers()
text = bpy.data.texts[f"{root.name} camera"].as_string()
check("the numbers are as in the file", "    Distance = 4.65\n    Height = 1.4\n    Fov = 65\n    Tilt = -8\n" in text, said())

# moved by hand
there.location = (0.4, -6.25, 2.1)
there.rotation_euler = Euler((math.radians(78), math.radians(3), math.radians(10)))
bpy.ops.scene.blur_camera_numbers()
text = bpy.data.texts[f"{root.name} camera"].as_string()
check("the new place is in the numbers", "    Distance = 6.25\n    Height = 2.1\n" in text, said()[-1])
check("it tells that the game has it in the middle and straight", any("0.40 m beside" in line for line in said()) and any("turned to the side" in line for line in said()), said()[:2])
check("and puts it there", near(there.matrix_basis.translation, (0, -6.25, 2.1)) and abs((there.matrix_basis.to_3x3() @ Vector((0, 0, -1))).x) < 1e-5)

# written in the sidebar
there.blur_chase_view.distance = 5
there.blur_chase_view.tilt = -12.5
there.blur_chase_view.fov = 75
check("a number that is written moves it", near(there.matrix_basis.translation, (0, -5, 2.1)) and near([there.blur_chase_view.tilt, there.blur_chase_view.fov], [-12.5, 75], 1e-3))
there.data.sensor_fit = "AUTO"
there.data.lens = 24
wide = camera.numbers(there)["fov"]
render = bpy.context.scene.render
expected = math.degrees(2 * math.atan(36 / 24 / 2 * render.resolution_y / render.resolution_x))
check("the focal length counts, too", abs(wide - expected) < 0.01, (round(wide, 3), round(expected, 3)))

# a car that stands elsewhere, turned round
root.matrix_basis = Matrix.Translation((7, -3, 0.4)) @ Matrix.Rotation(math.pi / 2, 4, "Z")
bpy.context.view_layer.update()
camera.put(there, **camera.USUAL)
place = exporter._world(there).translation
check("in a turned car it is behind it", near(place, (7 + 4.65, -3, 1.8), 1e-3), tuple(round(x, 3) for x in place))
check("and its numbers are the same", near(camera.numbers(there).values(), camera.USUAL.values(), 1e-3), camera.numbers(there))
root.matrix_basis = Matrix.Identity(4)

# in front of the car
there.location = (0, 2, 1)
try:
    result = bpy.ops.scene.blur_camera_numbers()
except RuntimeError as problem:
    result = str(problem)
check("a camera in front of the car is refused", "in front of the center" in str(result), result)

exporter.export_model(bpy.context, root, path, seen)
check("the export doesn't mind it", open(plain, "rb").read() == open(seen, "rb").read())
bpy.data.objects.remove(there)
check("when it is deleted, a new one can be added", camera.of(root) is None and bpy.ops.scene.blur_add_chase_camera() == {"FINISHED"} and camera.of(root) is not None)

print("FAILED:" if failed else "ALL PASSED", *failed)
sys.exit(1 if failed else 0)
