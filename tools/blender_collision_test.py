"""Generate Collision, and what becomes of its shapes when a user deletes, moves or copies them.

    blender -b --factory-startup --python tools/blender_collision_test.py -- <donor.model> <out folder>
"""

import importlib.util
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("blur_model_tools", os.path.join(REPO, "__init__.py"), submodule_search_locations=[REPO])
addon = importlib.util.module_from_spec(spec)
sys.modules["blur_model_tools"] = addon
spec.loader.exec_module(addon)
addon.register()
from blur_model_tools import animation, donor, editing, exporter, importer, materials  # noqa: E402
from blur_model_tools.blur import chunks, collision, model as blurmodel  # noqa: E402

donor_path, folder = sys.argv[sys.argv.index("--") + 1:]
os.makedirs(folder, exist_ok=True)
failed = []
world = exporter._world


def check(label, ok, saw=""):
    print(("PASS " if ok else "FAIL ") + label + f"   {saw}")
    if not ok:
        failed.append(label)


def clear():
    bpy.data.batch_remove(list(bpy.data.objects))
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)


def bring(path, **more):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.blur_model(filepath=path, **more)
    return next(o for o in bpy.data.objects if "blur_model" in o and o not in before)


def box(name, middle, size, mat, coll):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
    obj = bpy.context.object
    for vertex in obj.data.vertices:
        vertex.co = [m + v * s for m, v, s in zip(middle, vertex.co, size)]
    obj.name = obj.data.name = name
    obj.data.materials.append(mat)
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    coll.objects.link(obj)
    return obj


def shapes_of(root):
    return [o for o in exporter._model_objects(root) if "blur_shape" in o]


def tree(root):
    """{number of a shape: (its name, what it hangs on, where its corners are)}"""
    back, found = world(root).inverted(), {}
    for obj in shapes_of(root):
        corners = [tuple(round(x, 4) for x in back @ world(obj) @ v.co) for v in obj.data.vertices] if obj.type == "MESH" else []
        found[str(obj["blur_shape"])] = (animation.part_name(obj), animation.part_name(obj.parent), sorted(corners))
    return found


def hangs_right(root, file):
    """What doesn't hang where it belongs: a hull on its body, a body on the part with the same mark."""
    marks = {f"{e.tag:#010x}": n for n, e in enumerate(file.elements)}
    parts, wrong = donor.parts_of(root)[0], []
    for obj in shapes_of(root):
        if obj.type == "EMPTY":
            right = parts.get(marks.get(obj["blur_handle"]), root)
            wrong += [obj.name] if obj.parent != right else []
        else:
            wrong += [obj.name] if obj.parent is None or str(obj.parent.get("blur_shape")) != str(obj["blur_shape"]).split(".")[0] else []
    return wrong


def delete(coll):
    """What Delete Hierarchy does in the Outliner."""
    bpy.data.batch_remove(list(coll.all_objects))
    bpy.data.collections.remove(coll)


def generate():
    result = bpy.ops.scene.blur_generate_collision()
    return result, [text for _icon, text, _o in editing._found["lines"]]


def holder_of(mine):
    return [c for c in mine.children if "Collision" in c.name]


def bodies_in(path):
    """{name of a part: its body in the file}"""
    with open(path, "rb") as fh:
        data = fh.read()
    at = chunks.find_path(chunks.parse(data), "Coll")[-1]
    marks = {e.tag: e for e in blurmodel.read_elements(data, chunks.parse(data))}
    return {marks[b["handle"]].name.lower(): (b, marks[b["handle"]])
            for b in collision.read(data, at.payload_offset, at.offset + at.size) if b["handle"] in marks}


def corners_in(body):
    """The corners of a body's hulls in the model, in the game's axes."""
    points = [np.array(s["vertices"]) @ np.reshape(s["rotation"], (3, 3)) + s["position"] for s in body["shapes"] if s["type"] == 3]
    return np.concatenate(points) @ np.reshape(body["rotation"], (3, 3)) + body["position"] + body["centre"] if points else np.zeros((0, 3))


def export(root, name):
    out = os.path.join(folder, name)
    summary, notes = exporter.export_model(bpy.context, root, bpy.path.abspath(root["blur_model"]), out)
    return bodies_in(out), summary, notes


# ---- a car of one's own ----------------------------------------------------------------------------

clear()
giver = bring(donor_path)
mine = bpy.data.collections.new("My Kart")
bpy.context.scene.collection.children.link(mine)
paint = bpy.data.materials.new("paint")
materials.setup_material(paint, "veh_Default_a_b_c_f_h.fx")
box("body", (0, 0, 0.1), (1.6, 3.6, 0.5), paint, mine)
box("e_bumper_front", (0, 1.9, 0), (1.5, 0.2, 0.3), paint, mine)
box("e_bumper_back", (0, -1.9, 0), (1.5, 0.2, 0.3), paint, mine)
for word, x, y in (("FrontLeft", -0.75, 1.2), ("FrontRight", 0.75, 1.2), ("BackLeft", -0.75, -1.2), ("BackRight", 0.75, -1.2)):
    box("e_Tyre_" + word, (x, y, 0), (0.2, 0.6, 0.6), paint, mine)
chosen = bpy.context.scene.blur_car
chosen.donor, chosen.car = giver.users_collection[0], mine
bpy.ops.scene.blur_add_missing()
root, file = donor.root_in(mine), donor.read(donor_path)

_result, said = generate()
first = tree(root)
print("  ", said)
check("every hull hangs on its body, and every body on its part", not hangs_right(root, file), hangs_right(root, file))
check("there is nothing without corners", all(len(o.data.vertices) for o in shapes_of(root) if o.type == "MESH"))
check("the bumper has its body", any(above.lower() == "e_bumper_front" for _name, above, _c in first.values()))

# the whole collection is deleted
delete(holder_of(mine)[0])
lines = [text for icon, text, _o in donor.check(bpy.context, root) if icon == "ERROR"]
check("the check says that the shapes are gone", any("were deleted" in text and "Generate Collision" in text for text in lines), lines)
_result, again = generate()
check("the button makes them again", again == said and "0 collision" not in again[0], again[0])
check("the same shapes, on the same parts", tree(root) == first)
check("in one collection of that name, hidden", [c.name for c in holder_of(mine)] == ["My Kart Collision"]
      and next(c for c in bpy.context.view_layer.layer_collection.children["My Kart"].children if "Collision" in c.name).exclude)
check("and the check is content", not any("deleted" in text for _i, text, _o in donor.check(bpy.context, root)))

# only the collection: its objects come into the car's own
holder = holder_of(mine)[0]
for obj in list(holder.objects):
    mine.objects.link(obj)
bpy.data.collections.remove(holder)
count = len(shapes_of(root))
generate()
check("without their collection they are used as they are", len(shapes_of(root)) == count and tree(root) == first)

# some of them, and a body
clear_of = {o for o in shapes_of(root) if "e_bumper_front" in o.name and o.type == "MESH"} | \
           {o for o in shapes_of(root) if "e_bumper_back" in o.name}
bpy.data.batch_remove(list(clear_of))
generate()
check("single ones come back, too", tree(root) == first and not hangs_right(root, file), sorted(set(first) ^ set(tree(root))))
check("every shape is there once", len(shapes_of(root)) == count)

# a shape of the user's own stays, and comes into the file
bumper = next(o for o in mine.all_objects if o.type == "EMPTY" and animation.part_name(o).lower() == "e_bumper_front" and "blur_collision" not in o)
bpy.context.view_layer.objects.active = bumper
for obj in bpy.context.selected_objects:
    obj.select_set(False)
bpy.ops.object.blur_add_collision(kind="box")
own = bpy.context.view_layer.objects.active
own.parent = next(o for o in shapes_of(root) if o.type == "EMPTY" and "e_bumper_front" in o.name)
place = world(own).copy()
bpy.data.batch_remove([o for o in shapes_of(root) if "e_bumper_front" in o.name and o.type == "MESH"])
generate()
check("a shape of one's own stays, where it was", own.name in bpy.data.objects and own.parent is not None
      and (world(own).translation - place.translation).length < 1e-4)
there, summary, notes = export(root, "own.model")
kinds = sorted(collision.TYPE_NAMES[s["type"]] for s in there["e_bumper_front"][0]["shapes"] if not importer._is_empty(s))
check("the file has both", kinds == ["box", "hull"], (kinds, [n for n in notes if "ollision" in n]))
bpy.data.objects.remove(own)

# wheels of the donor are brought along together with their shapes
donor_layer = bpy.context.view_layer.layer_collection.children[giver.users_collection[0].name]
next(c for c in donor_layer.children if "Collision" in c.name).exclude = False
wheel = next(o for o in giver.children_recursive if o.type == "EMPTY" and animation.part_name(o).lower() == "e_wheel_frontleft")
mine_wheel = next(o for o in mine.all_objects if o.type == "EMPTY" and animation.part_name(o).lower() == "e_wheel_frontleft" and "blur_collision" not in o)
twins = {}
for obj in [o for o in wheel.children if "blur_collision" in o]:
    for one in [obj, *obj.children]:
        twins[one] = one.copy()
        mine.objects.link(twins[one])
for one, twin in twins.items():
    twin.parent = twins.get(one.parent, mine_wheel)
generate()
check("a second body for a wheel doesn't stay", len(shapes_of(root)) == count and tree(root) == first, (len(shapes_of(root)), count))

# what the file says: nothing has moved, and a part that is moved takes its shape along
still, summary, _n = export(root, "still.model")
check("every body stands where its part does", all(np.allclose(b["position"], e.position, atol=1e-4) for b, e in still.values()))
check("no body counts as moved", "object(s) moved" not in summary, summary)
bumper.location.x += 0.25
bpy.context.view_layer.update()
moved, summary, _n = export(root, "moved.model")
before, after = corners_in(still["e_bumper_front"][0]), corners_in(moved["e_bumper_front"][0])
check("a part that is moved takes its shape along", np.abs(after.mean(0) - before.mean(0) - (0.25, 0, 0)).max() < 1e-3, (after.mean(0) - before.mean(0)).round(3))
check("its body still belongs where the part is", np.allclose(moved["e_bumper_front"][0]["position"], moved["e_bumper_front"][1].position, atol=1e-4))
bumper.location.x -= 0.25
bumper.matrix_basis = bumper.matrix_basis @ Matrix.Rotation(math.radians(90), 4, "Z")
bpy.context.view_layer.update()
turned, summary, _n = export(root, "turned.model")
after = corners_in(turned["e_bumper_front"][0])
check("and turns it", np.abs(np.ptp(after, axis=0) - np.ptp(before, axis=0)[[2, 1, 0]]).max() < 2e-3, (np.ptp(before, axis=0).round(3), np.ptp(after, axis=0).round(3)))
bumper.matrix_basis = bumper.matrix_basis @ Matrix.Rotation(math.radians(-90), 4, "Z")

# a scene of version 0.4: all bodies hang on the model itself, with empty ones among them
bodies = [o for o in shapes_of(root) if o.type == "EMPTY"]
for body in bodies:
    donor._hang(body, root)
generate()
check("the bodies of an older scene get their parts", tree(root) == first and not hangs_right(root, file))

# ---- a car of the game -----------------------------------------------------------------------------

for brought in (True, False):
    clear()
    car = bring(donor_path, collisions=brought)
    chosen.donor, chosen.car = None, car.users_collection[0]
    file = donor.read(donor_path)
    title = "an imported car" if brought else "one without its collision"
    if brought:
        check(f"{title}: bodies hang on their parts", not hangs_right(car, file), hangs_right(car, file))
        plain = os.path.join(folder, "plain.model")
        exporter.export_model(bpy.context, car, donor_path, plain)
        check("and comes out as it was", open(plain, "rb").read() == open(donor_path, "rb").read())
        delete(holder_of(car.users_collection[0])[0])
    result, said = generate()
    check(f"{title}: gets new shapes", result == {"FINISHED"} and "0 collision" not in said[0] and len(donor._shapes_there(car, file)) == len(file.solid), said[:1])
    after, _s, _n = export(car, "imported.model")
    lacking = [e.name for n, e in enumerate(file.elements) if n in file.solid and not len(corners_in(after[e.name.lower()][0]))]
    check("and its file has them all", not lacking, lacking)

print("FAILED:" if failed else "ALL PASSED", *failed)
sys.exit(1 if failed else 0)
