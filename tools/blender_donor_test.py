"""A car of one's own on a donor, in a background Blender, with the buttons of the Blur tab.

    blender -b --factory-startup --python tools/blender_donor_test.py -- <donor.model> <other car.model> <out folder>

The other car plays the user's: its meshes, stripped of all that says where they come from, hang on plain empties in a
collection of their own, somewhere else in the scene and turned round.
"""

import importlib.util
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
failed = []


def load_addon():
    spec = importlib.util.spec_from_file_location("blur_model_tools", os.path.join(REPO, "__init__.py"),
                                                  submodule_search_locations=[REPO])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["blur_model_tools"] = mod
    spec.loader.exec_module(mod)
    mod.register()
    return mod


def check(label, ok):
    print(("PASS " if ok else "FAIL ") + label)
    if not ok:
        failed.append(label)


def bring(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.blur_model(filepath=path)
    return next(o for o in bpy.data.objects if "blur_model" in o and o not in before)


def others(mod, donor_path, other_path, folder):
    """The donor's own wheels on another body, a mesh on the wrong panel, a hinge; and an imported car that gets what it lacks."""
    animation, donor, exporter = mod.animation, mod.donor, mod.exporter
    world, names, out = exporter._world, donor.names, os.path.join(folder, "wheels.model")
    bpy.data.batch_remove(list(bpy.data.objects))
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    giver = bring(donor_path)
    chosen = bpy.context.scene.blur_car
    mine = bpy.data.collections.new("Second Car")
    bpy.context.scene.collection.children.link(mine)
    chosen.donor, chosen.car = giver.users_collection[0], mine
    wheels = [o for o in giver.children_recursive if o.type == "EMPTY" and names.meaning(animation.part_name(o))
              and names.meaning(animation.part_name(o))[0] == "wheel"]
    copies = {}
    for obj in [*wheels, *(child for wheel in wheels for child in wheel.children_recursive)]:
        if obj.type == "MESH" and (obj.get("blur_shadow") or "blur_collision" in obj):
            continue
        copies[obj] = obj.copy()
        mine.objects.link(copies[obj])
    for obj, twin in copies.items():
        twin.parent = copies.get(obj.parent)
    paint = next(m for m in bpy.data.materials if mod.materials.material_effect(m).lower().startswith("veh_paint"))

    def block(name, place, size, parent=None):
        bpy.ops.mesh.primitive_cube_add(size=1, location=place)
        obj = bpy.context.active_object
        obj.name, obj.scale = name, size
        for coll in obj.users_collection:
            coll.objects.unlink(obj)
        mine.objects.link(obj)
        obj.data.materials.append(paint)
        if parent is not None:
            obj.parent = parent
        return obj

    def hang_here(name):
        obj = bpy.data.objects.new(name, None)
        mine.objects.link(obj)
        return obj

    body = block("body", (0, 0, 0.4), (1.8, 4.2, 0.6))
    bonnet, door = hang_here("e_bonnet"), hang_here("e_door_left")
    block("lid", (0, 1.6, 0.75), (1.6, 1.0, 0.05), bonnet)
    block("door", (-0.92, 0, 0.4), (0.05, 1.1, 0.6), door)
    block("handle", (-0.96, -0.3, 0.5), (0.03, 0.15, 0.03), bonnet)
    flap = hang_here("e_Extra_Flap")
    flap.parent = bonnet
    block("flap", (0, 1.6, 0.8), (0.3, 0.3, 0.03), flap)
    bpy.context.view_layer.update()
    bpy.ops.scene.blur_add_missing()
    bpy.ops.scene.blur_generate_collision()
    root = donor.root_in(mine)
    check("the car's empty stands where the donor's does", (root.matrix_basis.translation - giver.matrix_basis.translation).length < 0.01)
    lines = donor.check(bpy.context, root)
    for line in lines:
        print("   check:", line[1])
    check("a handle on the wrong panel is found, and nothing else",
          [line[2].name for line in lines if line[2]] == ["handle"] and any("It touches e_door_left" in line[1] for line in lines))
    check("the body hangs on e_exterior", animation.part_name(animation.part_of(body)).lower() in ("e_exterior", "defaultelement"))
    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    bpy.context.view_layer.objects.active = giver
    check("with the donor clicked, My Car is still meant", mod.editing.model_roots(bpy.context) == [root])
    bpy.context.view_layer.objects.active = door
    bpy.context.scene.cursor.location = (-0.9, 0.55, 0.4)
    check("a door gets its hinge", bpy.ops.object.blur_add_hinge() == {"FINISHED"} and "blur_hinge" in door.parent)
    print("EXPORT", bpy.ops.export_scene.blur_model(filepath=out, source=donor_path))
    known, result = donor.Donor(donor_path), donor.Donor(out)
    count = {}
    for car in (known, result):
        for p in car.sd.parts:
            if any(names.meaning(car.elements[n].name) == ("wheel", "frontleft") for n in [p.element, *car.above(p.element)]):
                count.setdefault(car.path, []).append((p.key, [len(car.sd.triangles(p, level)) for level in range(len(p.lods))]))
    check("the donor's wheels are kept as they are, at every distance", [c for _k, c in count[donor_path] if any(c)] == [
        c for _k, c in count[out] if any(c)] or sorted(count[donor_path]) == sorted(count[out]))
    number = result.find("e_Extra_Flap")
    check("the added part is there, on the bonnet", number is not None
          and result.elements[result.elements[number].parent].name.lower() == "e_bonnet")

    # an imported car that lacks parts
    bpy.data.batch_remove(list(bpy.data.objects))
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    giver, car = bring(donor_path), bring(other_path)
    chosen.donor, chosen.car = giver.users_collection[0], car.users_collection[0]
    known, there = donor.Donor(donor_path), donor.Donor(other_path)
    bpy.ops.scene.blur_add_missing()
    for line in mod.editing._found["lines"]:
        print("  ", line[1])
    bpy.ops.scene.blur_generate_collision()
    for line in mod.editing._found["lines"]:
        print("  ", line[1])
    out = os.path.join(folder, "completed.model")
    print("EXPORT", bpy.ops.export_scene.blur_model(filepath=out, source=other_path))
    result = donor.Donor(out)
    lacking = [e.name for e in known.elements if names.is_essential(e.name) and e.name.lower().startswith("e_")
               and result.find(e.name) is None]
    check(f"an imported car gets what it lacks {lacking}", not lacking)
    check("and is as large as before", np.abs(result.whole - there.whole).max() < 0.01)


def main():
    donor_path, other_path, folder = sys.argv[sys.argv.index("--") + 1:][:3]
    os.makedirs(folder, exist_ok=True)
    mod = load_addon()
    animation, donor, exporter = mod.animation, mod.donor, mod.exporter
    world, names = exporter._world, donor.names
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)

    # ---- the user's car ----
    other = bring(other_path)
    theirs = donor.Donor(other_path)
    drawn = donor.drawn_meshes(other)
    mine = bpy.data.collections.new("My Car")
    bpy.context.scene.collection.children.link(mine)
    stand = Matrix.Translation((7, -3, 0.36)) @ Matrix.Rotation(math.pi, 4, "Z")
    made, faces, lamps = {}, 0, []
    forgotten = {"e_mirror_left", "e_interior", "e_bumper_front", "e_licenseplate_front"}

    def empty_for(part):
        """A plain empty with the name of the part, hung like it, at the middle of nowhere."""
        if part is None:
            return None
        name = animation.part_name(part)
        if name.lower() in forgotten or names.bends(name) or name.lower().startswith(("m_", "e_carcoll", "e_objectcoll", "defaultel")):
            return empty_for(animation.part_of(part.parent)) if part.parent else None
        if part not in made:
            obj = bpy.data.objects.new(name, None)
            mine.objects.link(obj)
            made[part] = obj
            above = empty_for(animation.part_of(part.parent)) if part.parent else None
            obj.parent = above
            if above is None:
                obj.matrix_basis = Matrix.Translation((7, -3, 0.36))
        return made[part]

    for obj in drawn:
        part = animation.part_of(obj)
        name = animation.part_name(part)
        mesh = obj.data.copy()
        for word in [a.name for a in mesh.attributes if a.name == "blur_vertex"]:
            mesh.attributes.remove(mesh.attributes[word])
        copy = bpy.data.objects.new(name if name.lower() in forgotten else f"my {name}", mesh)
        mine.objects.link(copy)
        place = stand @ world(obj)
        on = empty_for(part)
        copy.parent = on
        copy.matrix_basis = (world(on).inverted() if on else Matrix.Identity(4)) @ place
        faces += sum(p.area for p in mesh.polygons)
    bpy.context.view_layer.update()
    whole = donor.shapes.box(np.concatenate([[world(o) @ v.co for v in o.data.vertices] for o in mine.objects if o.type == "MESH"]))
    old_lamps = {names.meaning(e.name) for n, e in enumerate(theirs.elements)
                 if n in theirs.boxes and names.meaning(e.name) and names.meaning(e.name)[0].endswith("light")}
    bpy.data.collections.remove(other.users_collection[0], do_unlink=True)
    for obj in list(bpy.data.objects):
        if obj.name not in mine.objects:
            bpy.data.objects.remove(obj)

    # ---- the donor and the buttons ----
    giver = bring(donor_path)
    chosen = bpy.context.scene.blur_car
    check("the donor's collection can be chosen", donor.is_donor(None, giver.users_collection[0]))
    check("the user's collection is no donor", not donor.is_donor(None, mine))
    chosen.donor, chosen.car = giver.users_collection[0], mine
    count = len(giver.children_recursive)
    print("ADD", bpy.ops.scene.blur_add_missing())
    for line in mod.editing._found["lines"]:
        print("  ", line[1])
    root = donor.root_in(mine)
    known = donor.read(donor_path)
    taken = donor.parts_of(root)[0]
    lacking = [e.name for e in known.elements if names.is_essential(e.name) and known.find(e.name) not in taken]
    check(f"every essential part has its empty {lacking}", not lacking)
    now = donor.shapes.box(np.concatenate([[world(o) @ v.co for v in o.data.vertices] for o in mine.objects if o.type == "MESH"]))
    check("nothing of the car has moved", np.abs(now - whole).max() < 1e-3)
    check("the donor is as it was", len(giver.children_recursive) == count)
    away = root.matrix_basis.translation - Vector((7, -3, 0.36))
    check(f"the car's own empty stands between its wheels, turned like the car ({away.length:.3f} m)",
          away.length < 0.4 and (root.matrix_basis.to_3x3() @ Vector((0, 1, 0)) - Vector((0, -1, 0))).length < 0.01)
    amount = len(mine.all_objects)
    bpy.ops.scene.blur_add_missing()
    check("a second click adds nothing", len(mine.all_objects) == amount)
    lines = donor.check(bpy.context, root)
    check("the check asks for the collision", any("Generate Collision" in text for _i, text, _o in lines))
    print("GENERATE", bpy.ops.scene.blur_generate_collision())
    for line in mod.editing._found["lines"]:
        print("  ", line[1])
    lines = donor.check(bpy.context, root)
    for line in lines:
        print("   check:", line[0], line[1])
    check("the check finds no problem", not any(icon == "ERROR" for icon, _t, _o in lines))
    bpy.ops.scene.blur_generate_collision()

    out = os.path.join(folder, "my_car.model")
    print("EXPORT", bpy.ops.export_scene.blur_model(filepath=out, source=donor_path))
    # ---- the file ----
    result = donor.Donor(out)
    shift = np.array(root.matrix_basis.inverted())
    box = whole @ shift[:3, :3].T + shift[:3, 3]
    box = np.sort(box, 0)
    check(f"the file draws the car where it stood ({np.abs(result.whole - box).max():.4f} m)", np.abs(result.whole - box).max() < 0.01)
    bpy.data.batch_remove(list(bpy.data.objects))
    again = bring(out)
    drawn = donor.drawn_meshes(again)
    held = sum(p.area for o in drawn for p in o.data.polygons)
    check(f"no face is lost, and none of the donor's is left ({faces:.3f} -> {held:.3f} m2)", abs(held - faces) < 1e-3 * faces)
    lamps = {names.meaning(e.name) for e in result.elements if names.meaning(e.name) and names.meaning(e.name)[0].endswith("light")}
    check(f"only the lamps that the car has are lamps {lamps - old_lamps}", lamps <= old_lamps)
    for corner in donor.CORNERS:
        wheel = result.find(f"e_wheel_{corner}")
        place, tyre = np.array(result.places[wheel].translation), result.box_below(result.find(f"e_tyre_{corner}"))
        check(f"{corner}: the wheel turns in the middle of its tyre", np.abs(place - tyre.mean(0))[1:].max() < 0.01)
    # every shape goes around what the part draws
    shape = donor.Shape(bpy.context, again)
    parts_there = donor.parts_of(again)[0]
    stop = {o for n, o in parts_there.items() if n in result.solid or (names.meaning(result.elements[n].name) or ("",))[0] == "mirror"}
    for number, hulls in sorted(donor._shapes_there(again, result).items()):
        name = result.elements[number].name
        corners = np.array([shape.back @ world(hulls[0]) @ v.co for v in hulls[0].data.vertices])
        around = donor.shapes.box(corners)
        points = shape.points(donor._meshes_below(shape, parts_there[number], stop))
        if name.lower() in donor.AROUND:
            points = shape.points(shape.meshes)
            if name.lower() == "m_collisionmesh":
                points = points[points[:, 2] > 0.03]
        if not len(points) or name.lower() in donor.STRUCTURE:
            print(f"   {name}: not measured, its shape is {np.ptp(around, axis=0).round(3)}")
            continue
        off = np.abs(around - donor.shapes.box(points)).max()
        body = hulls[0].parent
        middle = np.array((shape.back @ world(body)).translation)
        inside = ((middle > around[0] - 0.02) & (middle < around[1] + 0.02)).all()
        kind = (names.meaning(name) or ("",))[0]
        good = off < (0.08 if kind in ("wheel", "tyre") else 0.05) and (inside or name.lower() in donor.AROUND)
        if name.lower() == "e_objectcollider":
            good = off < 0.95
        check(f"{name}: {len(corners)} corners, {off * 100:.1f} cm off, its weight is inside", good)
    # the panels still have their bend points, about as near to them as in the donor
    for number, element in enumerate(result.elements):
        bend = names.bends(element.name)
        there = {n: b for n, b in result.boxes.items() if bend and names.meaning(result.elements[n].name) == bend}
        old = {n: b for n, b in known.boxes.items() if bend and names.meaning(known.elements[n].name) == bend}
        if there and old:
            def gap(car, boxes):
                place = np.array(car.places[car.named[element.name.lower()]].translation)
                return min(np.linalg.norm(np.maximum(np.maximum(b[0] - place, place - b[1]), 0)) for b in boxes.values())
            now, before = gap(result, there), gap(known, old)
            if now > before * 1.7 + 0.1:
                check(f"{element.name} lies on its panel ({now:.2f} m, in the donor {before:.2f})", False)
    others(mod, donor_path, other_path, folder)
    print("FAILED" if failed else "ALL PASSED", failed)


main()
