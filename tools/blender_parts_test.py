"""New parts, names, pivots, collision and the check in a background Blender, with the buttons of the Blur tab.

    blender -b --factory-startup --python tools/blender_parts_test.py -- <car.model> <out folder>
"""

import importlib.util
import os
import sys
import types

import bpy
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
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    bpy.ops.import_scene.blur_model(filepath=path)
    return next(o for o in bpy.data.objects if "blur_model" in o)


def click(*objects):
    for obj in list(bpy.context.selected_objects):
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[-1]


def main():
    path, folder = sys.argv[sys.argv.index("--") + 1:][:2]
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, "parts.model")
    mod = load_addon()
    animation, exporter = mod.animation, mod.exporter
    chunks, blurmodel, collision = exporter.chunks, exporter.blurmodel, exporter.collision
    world = exporter._world

    def part(name):
        return next(o for o in bpy.data.objects if exporter.is_part(o) and animation.part_name(o).lower() == name)

    def meshes(root):
        return [o for o in bpy.data.objects if o.type == "MESH" and "blur_parts" in o and not o.get("blur_shadow")]

    def faces(root):
        return round(sum(p.area for o in meshes(root) for p in o.data.polygons), 2)     # m2; a few have no size at all

    def corners(objects):
        """The box around these objects in the model."""
        points = [world(o) @ v.co for o in objects for v in o.data.vertices]
        return [f(p[k] for p in points) for f in (min, max) for k in range(3)]

    def near(a, b, tolerance=3e-3):
        return len(a) == len(b) and all(abs(x - y) < tolerance for x, y in zip(a, b))

    root = bring(path)
    before, whole = faces(root), corners(meshes(root))
    with open(path, "rb") as fh:
        data = fh.read()
    count = len(blurmodel.read_elements(data, chunks.parse(data)))

    # 1. a piece of the bonnet becomes a part of its own, with its pivot at the cursor
    bonnet = next(o for o in meshes(root) if o.name.lower().startswith("e_bonnet"))
    bpy.context.view_layer.objects.active = bonnet
    click(bonnet)
    share = len(bonnet.data.polygons) // 3
    bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)
    for kind in (bonnet.data.vertices, bonnet.data.edges):
        for one in kind:
            one.select = False
    for i, poly in enumerate(bonnet.data.polygons):
        poly.select = i < share
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.separate(type="SELECTED")
    bpy.ops.object.mode_set(mode="OBJECT")
    piece = next(o for o in bpy.context.selected_objects if o is not bonnet)
    pieces, rest = len(piece.data.polygons), len(bonnet.data.polygons)
    bpy.context.scene.cursor.location = (0.3, -1.2, 0.8)
    click(piece, part("e_bonnet"))
    print("NEW", bpy.ops.object.blur_new_part(name="e_Extra_Flap"))
    # 2. another name, and another pivot for a door
    click(part("e_boot") if any(animation.part_name(o).lower() == "e_boot" for o in animation.part_objects(root)) else part("e_interior"))
    renamed = animation.part_name(bpy.context.active_object)
    bpy.ops.object.blur_rename_part(name="e_My_Lid")
    door = part("e_door_left")
    click(door)
    door_box = corners([o for o in door.children_recursive if o in meshes(root)])
    bpy.context.scene.cursor.location = world(door).translation + Vector((0.1, 0.2, 0.05))
    pivot = bpy.context.scene.cursor.location.copy()
    bpy.ops.object.blur_set_pivot(to="CURSOR")
    check("setting a pivot moves nothing in Blender", near(corners([o for o in door.children_recursive if o in meshes(root)]), door_box, 1e-4))
    # 3. the flap gets a solid shape of each kind
    flap = part("e_extra_flap")
    kinds = ("hull", "box", "sphere", "cylinder", "capsule", "cone")
    for kind in kinds:
        click(flap)
        bpy.ops.object.blur_add_collision(kind=kind, surface="Metal")
    boxed = next(o for o in bpy.data.objects if o.get("blur_collision") == "box" and "blur_shape" not in o)
    boxed.scale = (2, 1, 1)
    wide = max((boxed.scale.x * v.co.x for v in boxed.data.vertices))
    # 4. what the check says, and the panels
    click(flap)
    print("CHECK", bpy.ops.scene.blur_check_model())
    lines = mod.editing._found["lines"]
    for line in lines:
        print("  ", line[:2])
    check("the check finds no problem", not any(icon == "ERROR" for icon, _t, _o in lines))

    class Layout:
        def __getattr__(self, name):
            return lambda *args, **more: Layout()
    for panel in (mod.editing.BLUR_PT_model, mod.editing.BLUR_PT_check, mod.editing.BLUR_PT_part):
        region = types.SimpleNamespace(width=300)
        context = types.SimpleNamespace(active_object=flap, selected_objects=[flap], scene=bpy.context.scene, region=region)
        if not hasattr(panel, "poll") or panel.poll(context):
            panel.draw(types.SimpleNamespace(layout=Layout()), context)

    print("EXPORT", bpy.ops.export_scene.blur_model(filepath=out, source=path))
    root = bring(out)
    with open(out, "rb") as fh:
        data = fh.read()
    elements = blurmodel.read_elements(data, chunks.parse(data))
    names = [e.name.lower() for e in elements]
    check(f"one part more ({count} -> {len(elements)})", len(elements) == count + 1 and "e_extra_flap" in names)
    check(f"{renamed} has its new name", "e_my_lid" in names and renamed.lower() not in names)
    check(f"no face is lost ({before} -> {faces(root)} m2)", abs(before - faces(root)) < 0.03)
    check("everything is where it was", near(corners(meshes(root)), whole))
    flap = part("e_extra_flap")
    held = sum(len(o.data.polygons) for o in flap.children if o in meshes(root))
    left = sum(len(o.data.polygons) for o in part("e_bonnet").children if o in meshes(root))
    check(f"the piece is in the new part ({held} faces), the rest in the bonnet ({left})",
          (held, left) == (pieces, rest) and min(held, left) > 0)
    hull = next(o for o in bpy.data.objects if o.get("blur_collision") == "hull" and "e_extra_flap" in o.name.lower())
    around, inside = corners([hull]), corners([o for o in flap.children if o in meshes(root)])
    check("its hull is around it (simplified: to 1.5 cm)", near(around, inside, 0.015))
    check("the new part hangs on the bonnet, with its pivot at the cursor", flap.parent is part("e_bonnet")
          and near(world(flap).translation, (0.3, -1.2, 0.8)))
    door = part("e_door_left")
    check("the door has its new pivot", near(world(door).translation, pivot))
    check("the door is where it was", near(corners([o for o in door.children_recursive if o in meshes(root)]), door_box))
    coll = chunks.find_path(chunks.parse(data), "Coll")[-1]
    body = next(b for b in collision.read(data, coll.payload_offset, coll.offset + coll.size)
                if b["handle"] == elements[names.index("e_extra_flap")].tag)
    have = [collision.TYPE_NAMES[s["type"]] for s in body["shapes"]]
    check(f"its body has the shapes ({have})", sorted(have) == sorted(kinds + ("mesh",)))
    box = next(s for s in body["shapes"] if s["type"] == 2)
    check(f"the box is as wide as in Blender ({box['half'][0]:.3f}, {wide:.3f})", abs(box["half"][0] - wide) < 1e-3)
    check("a surface is kept", {s["material"] for s in body["shapes"] if s["type"]} == {collision.SURFACES.index("Metal")})

    # 5. shapes of the file: a box scaled, all of a body deleted; the part put under another one
    shape = next(o for o in bpy.data.objects if o.get("blur_collision") == "box" and "blur_shape" in o)
    shape.scale = (1, 1, 3)
    solid = [o for o in bpy.data.objects if o.get("blur_collision") in kinds and o.parent is not None and o is not shape
             and o.parent.get("blur_collision") == "body" and o.parent is not shape.parent]
    victim = solid[0].parent
    tag = int(victim["blur_handle"], 16)
    for obj in list(victim.children):
        bpy.data.objects.remove(obj)
    mod.editing._hang(part("e_extra_flap"), part("e_door_left"))
    again = os.path.join(folder, "parts2.model")
    print("EXPORT", bpy.ops.export_scene.blur_model(filepath=again, source=out))
    with open(again, "rb") as fh:
        data = fh.read()
    coll = chunks.find_path(chunks.parse(data), "Coll")[-1]
    bodies = {b["handle"]: b for b in collision.read(data, coll.payload_offset, coll.offset + coll.size)}
    tall = next(s for s in bodies[body["handle"]]["shapes"] if s["type"] == 2)["half"]
    check(f"a box of the file, three times as tall ({box['half'][1]:.3f} -> {tall[1]:.3f})", abs(tall[1] - 3 * box["half"][1]) < 1e-3)
    check("a body that lost everything is empty", [s["type"] for s in bodies[tag]["shapes"]] == [0] and bodies[tag]["flags"] == 0)
    root = bring(again)
    check("the part hangs elsewhere now", part("e_extra_flap").parent is part("e_door_left"))
    check("everything is still where it was", near(corners(meshes(root)), whole))
    print("FAILED:", ", ".join(failed) or "none")


main()
