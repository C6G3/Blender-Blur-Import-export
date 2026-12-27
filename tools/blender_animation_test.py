"""Animations in a background Blender: one of the game's onto a model and back, and one made here.

    blender -b --factory-startup --python tools/blender_animation_test.py -- <file.model> <file.cycle> <folder for the output>

The model has to have the parts that move in the animation.
"""

import importlib.util
import math
import os
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_addon():
    spec = importlib.util.spec_from_file_location("blur_model_tools", os.path.join(REPO, "__init__.py"),
                                                  submodule_search_locations=[REPO])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["blur_model_tools"] = mod
    spec.loader.exec_module(mod)
    mod.register()
    return mod


def content(path):
    with open(path, "rb") as fh:
        return fh.read()


def differences(cycle, before, after, last):
    """The largest difference of the two clips, (degrees, metres and shares), and the parts that only one of them moves."""
    worst = [0.0, 0.0]
    bones = {bone.name.lower(): bone for bone in after.bones}
    moving = {bone.name.lower() for bone in before.bones if bone.moves}
    for bone in before.bones:
        other = bones.get(bone.name.lower())
        for kind, keys in bone.channels.items() if other is not None else ():
            for frame in range(last + 1):
                one, two = cycle.value_at(keys, frame, kind), cycle.value_at(other.channels[kind], frame, kind)
                if kind == cycle.ROTATION:
                    worst[0] = max(worst[0], 2 * math.degrees(math.acos(min(abs(sum(a * b for a, b in zip(one, two))), 1.0))))
                else:
                    worst[1] = max(worst[1], *(abs(a - b) for a, b in zip(one, two)))
    return worst, moving ^ set(bones)


def main():
    model, clip_path, folder = sys.argv[sys.argv.index("--") + 1:]
    os.makedirs(folder, exist_ok=True)
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    addon = load_addon()
    animation, cycle = addon.animation, addon.cycle
    scene = bpy.context.scene
    assert not bpy.ops.import_anim.blur_cycle.poll(), "there is no model yet"

    bpy.ops.import_scene.blur_model(filepath=model)
    root = next(obj for obj in scene.objects if "blur_model" in obj)
    parts = {animation.part_name(obj): obj for obj in animation.part_objects(root)}
    print(f"{os.path.basename(model)}: {len(parts)} parts")

    # An animation that is there: onto the model, and back into a file.
    clip = cycle.read(content(clip_path))
    assert bpy.ops.import_anim.blur_cycle(filepath=clip_path) == {"FINISHED"}
    assert (scene.frame_start, scene.frame_end) == (1, 1 + clip.last)
    assert abs(scene.render.fps / scene.render.fps_base - clip.rate) < 1e-3
    out = os.path.join(folder, "again.cycle")
    assert bpy.ops.export_anim.blur_cycle(filepath=out) == {"FINISHED"}
    again = cycle.read(content(out))
    assert again.last == clip.last and abs(again.rate - clip.rate) < 1e-3
    (degrees, metres), others = differences(cycle, clip, again, clip.last)
    print(f"{os.path.basename(clip_path)}: {len(again.bones)} parts move, {clip.last + 1} frames; "
          f"differences {degrees:.4f} degrees, {metres:.6f} m; in one file only: {sorted(others)}")
    assert degrees < 0.02 and metres < 2e-5

    # The model itself stays as it is while the animation is on it, whatever frame is shown.
    scene.frame_set(1 + clip.last // 2)
    out = os.path.join(folder, "model.model")
    assert bpy.ops.export_scene.blur_model(filepath=out) == {"FINISHED"}
    assert content(out) == content(model), "the animation has got into the model"
    assert scene.frame_current == 1 + clip.last // 2
    print("the model is byte for byte the same with the animation on it")

    # One made here: a part turns around a hinge at the 3D cursor that isn't its own zero point.
    for obj in parts.values():
        obj.animation_data_clear()
    shown = [(name, obj) for name, obj in parts.items() if any(child.type == "MESH" for child in obj.children)]
    name, part = max(shown, key=lambda one: one[1].parent != root)  # one that hangs on another part, if there is such a one
    scene.frame_set(1)
    for obj in parts.values():  # back to where the file has them
        obj.matrix_basis = animation._own_place(obj, animation._parents(list(parts.values()), root)[obj])
    bpy.context.view_layer.update()
    place = part.matrix_world.copy()
    scene.cursor.location = place.translation + Vector((0.3, -0.2, 0.1))
    bpy.context.view_layer.objects.active = next(child for child in part.children if child.type == "MESH")
    assert bpy.ops.object.blur_add_hinge() == {"FINISHED"}
    bpy.context.view_layer.update()
    hinge = bpy.context.view_layer.objects.active
    assert part.parent == hinge and (hinge.matrix_world.translation - scene.cursor.location).length < 1e-6
    assert all(abs(a - b) < 1e-6 for one, two in zip(part.matrix_world, place) for a, b in zip(one, two)), "the hinge has moved the part"
    scene.render.fps, scene.render.fps_base = 30, 1.0
    scene.frame_start, scene.frame_end = 10, 55
    hinge.keyframe_insert("rotation_euler", frame=10)
    hinge.rotation_euler = (0, 0, math.radians(70))
    hinge.keyframe_insert("rotation_euler", frame=55)
    scene.frame_set(40)
    out = os.path.join(folder, "made here.cycle")
    assert bpy.ops.export_anim.blur_cycle(filepath=out) == {"FINISHED"}
    made = cycle.read(content(out))
    assert [bone.name for bone in made.bones] == [name] and made.last == 45 and made.rate == 30

    # Its last frame, put together from the file: a point of the part has to be where Blender shows it.
    scene.frame_set(55)
    parent = animation._parents(list(parts.values()), root)[part]
    channels = made.bones[0].channels
    x, y, z, w = cycle.value_at(channels[cycle.ROTATION], 45, cycle.ROTATION)
    px, py, pz = cycle.value_at(channels[cycle.POSITION], 45, cycle.POSITION)
    in_file = Matrix.LocRotScale(Vector((px, pz, py)), Quaternion((w, -x, -z, -y)), None)
    point = Vector((0.4, 0.5, 0.6))
    apart = (parent.matrix_world @ in_file @ point - part.matrix_world @ point).length
    turned = math.degrees(place.to_quaternion().rotation_difference(part.matrix_world.to_quaternion()).angle)
    print(f"{name} turned by {turned:.2f} degrees around a hinge of its own: {apart:.6f} m between the file and Blender")
    assert abs(turned - 70) < 0.01 and apart < 1e-4

    out = os.path.join(folder, "model with hinge.model")
    assert bpy.ops.export_scene.blur_model(filepath=out) == {"FINISHED"}
    assert content(out) == content(model), "the hinge has got into the model"
    print("the model is byte for byte the same with a hinge of its own")

    # The same with a hinge that has nothing to do with the model.
    scene.frame_set(10)
    here = hinge.matrix_world.copy()
    hinge.parent = None
    hinge.matrix_world = here
    out = os.path.join(folder, "from outside.cycle")
    assert bpy.ops.export_anim.blur_cycle(filepath=out) == {"FINISHED"}
    (degrees, metres), others = differences(cycle, made, cycle.read(content(out)), 45)
    print(f"with a hinge outside of the model: differences {degrees:.4f} degrees, {metres:.6f} m")
    assert degrees < 0.02 and metres < 1e-4 and not others
    out = os.path.join(folder, "model from outside.model")
    assert bpy.ops.export_scene.blur_model(filepath=out) == {"FINISHED"}
    assert content(out) == content(model), "the hinge has got into the model"

    # Nothing moves: that is said, and no file is made.
    hinge.animation_data_clear()
    out = os.path.join(folder, "nothing.cycle")
    try:
        bpy.ops.export_anim.blur_cycle(filepath=out)
        raise SystemExit("an animation without a movement was written")
    except RuntimeError as e:
        assert "no part of the model moves" in str(e), e
    assert not os.path.exists(out)
    print("OK")


try:
    main()
except BaseException:
    import traceback
    traceback.print_exc()
    sys.stdout.flush()
    os._exit(1)
