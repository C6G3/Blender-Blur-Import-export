"""Blur's animations (.cycle) on an imported model: keyframes on its parts, and back into a file.

The game's trucks, diggers and forklifts beside the tracks move by such files. Each says where parts are, seen from the part
they hang on. In Blender that is the place of the empties that stand for the parts. Whatever Blender has can move them:
keyframes, constraints, drivers, or an object of your own in between that stands where the hinge is.

Coordinates as in importer.py: (x, y, z) -> (x, z, y). Swapping two axes mirrors, so a rotation turns the other way round.
"""

import contextlib
import math
import os
import re

import bpy
from mathutils import Matrix

from .blur import cycle
from .importer import model_root

SMALLEST = 1e-5       # metres and shares: below this nothing moves
SMALLEST_TURN = 1e-4  # radians, 0.006 degrees: about as exact as a rotation is stored
AWAY = (0.001, math.radians(0.1))  # when a part counts as not in its place


class AnimationError(Exception):
    """The animation can't be read into this scene, or written."""


# ---- the parts of a model -----------------------------------------------------------------------

def part_name(obj):
    """The part's name in the game. (Blender puts a number behind a name that is there twice.)"""
    return str(obj.get("blur_name", "")) or re.sub(r"\.\d{3,}$", "", obj.name)


def part_objects(root):
    """The empties that stand for the model's parts, parents first: also those that hang on an object of your own."""
    near = set(root.children_recursive).union(*(coll.all_objects for coll in root.users_collection))
    found = [obj for obj in near if obj.type == "EMPTY" and (obj.get("blur_element", -1) >= 0 or "blur_new" in obj)
             and "blur_collision" not in obj and model_root(obj) in (root, None)]
    return sorted(found, key=lambda obj: (obj.get("blur_element", 1 << 30), obj.name))


def _parents(objects, root):
    """What each part hangs on in the game: another part, or the model itself."""
    numbered = {obj["blur_element"]: obj for obj in reversed(objects) if "blur_element" in obj}
    every = set(objects)
    out = {}
    for obj in objects:
        above = obj.parent
        while above is not None and above != root and above not in every:
            above = above.parent
        if above in every or obj.parent == root:
            out[obj] = above            # as it hangs in Blender, which is how the model is written, too
        else:                           # on an object of the user's own that hangs on no part
            out[obj] = numbered.get(obj.get("blur_parent", -1), root)
    return out


def _own_place(obj, parent):
    """Where the part is in the model's file, seen from what it hangs on, or None."""
    def placed(one):
        if "blur_model" in one:
            return Matrix.Identity(4)
        values = one.get("blur_matrix")
        return Matrix([values[i:i + 4] for i in range(0, 16, 4)]) if values is not None else None

    own, above = placed(obj), placed(parent)
    return None if own is None or above is None else above.inverted_safe() @ own


def _is_animated(block):
    """Whether keyframes or drivers change the object, or its data."""
    data = getattr(block, "animation_data", None)
    return data is not None and (data.action is not None or len(data.nla_tracks) > 0 or len(data.drivers) > 0)


def part_of(obj):
    """The part that an object of a model belongs to: the empty itself, or the one its mesh hangs on."""
    while obj is not None and "blur_model" not in obj:
        if obj.type == "EMPTY" and (obj.get("blur_element", -1) >= 0 or "blur_new" in obj) and "blur_collision" not in obj:
            return obj
        obj = obj.parent
    return None


def add_hinge(context, part):
    """An empty at the 3D cursor that the part hangs on from now on, where it is. Turning the empty turns the part around it."""
    hinge = bpy.data.objects.new(f"{part_name(part)} hinge", None)
    hinge.empty_display_type = "ARROWS"
    hinge.empty_display_size = 0.25
    hinge["blur_hinge"] = True
    for collection in part.users_collection:
        collection.objects.link(hinge)
    place = part.matrix_world.copy()
    hinge.parent = part.parent
    hinge.matrix_world = context.scene.cursor.matrix
    context.view_layer.update()
    part.parent = hinge
    part.matrix_parent_inverse = hinge.matrix_world.inverted()
    part.matrix_basis = place
    return hinge


# ---- between the two ----------------------------------------------------------------------------

def _to_blender(kind, value):
    if kind == cycle.ROTATION:
        x, y, z, w = value
        return (w, -x, -z, -y)
    return (value[0], value[2], value[1])


def _to_game(kind, value):
    if kind == cycle.ROTATION:
        w, x, y, z = value
        return (-x, -z, -y, w)
    return (value[0], value[2], value[1])


def _apart(kind, a, b):
    """How far two values of the game are from each other: metres, shares or radians."""
    if kind == cycle.ROTATION:
        return 2 * math.asin(min(min(math.dist(a, b), math.dist(a, [-x for x in b])) / 2, 1.0))
    return max(abs(x - y) for x, y in zip(a, b))


def _parts_of(matrix):
    location, rotation, scale = matrix.decompose()
    return {cycle.ROTATION: _to_game(cycle.ROTATION, rotation), cycle.POSITION: _to_game(cycle.POSITION, location),
            cycle.SCALE: _to_game(cycle.SCALE, scale)}


# ---- import -------------------------------------------------------------------------------------

PATHS = {cycle.ROTATION: "rotation_quaternion", cycle.POSITION: "location", cycle.SCALE: "scale"}


def _curves(bag, kind, keys, start):
    """The keyframes of one kind of movement, with straight lines in between, as the game goes from key to key."""
    values = [_to_blender(kind, value) for _, value in keys]
    if kind == cycle.ROTATION:  # both signs are the same rotation: take the one that is nearer to the one before
        for i in range(1, len(values)):
            if sum(a * b for a, b in zip(values[i - 1], values[i])) < 0:
                values[i] = tuple(-x for x in values[i])
    linear = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value
    for axis in range(len(values[0])):
        curve = bag.fcurves.new(PATHS[kind], index=axis)
        curve.keyframe_points.add(len(keys))
        curve.keyframe_points.foreach_set("co", [x for (frame, _), value in zip(keys, values) for x in (start + frame, value[axis])])
        curve.keyframe_points.foreach_set("interpolation", [linear] * len(keys))
        curve.update()


def import_cycle(context, root, path, start=1, set_scene=True):
    """Puts the animation onto the model's parts, in place of an imported one that is there. Returns (names of the parts that
    move, names in the file that the model doesn't have)."""
    with open(path, "rb") as fh:
        clip = cycle.read(fh.read())
    objects = part_objects(root)
    parents = _parents(objects, root)
    named = {part_name(obj).lower(): obj for obj in reversed(objects)}
    wanted, missing = [], []
    for bone in clip.bones:
        obj = named.get(bone.name.lower())
        if obj is None:
            if bone.moves:
                missing.append(bone.name)
            continue
        place = _own_place(obj, parents[obj])
        rest = _parts_of(place) if place is not None else {}
        channels = {kind: keys for kind, keys in bone.channels.items()
                    if len(keys) > 1 or kind not in rest or _apart(kind, keys[0][1], rest[kind]) > 1e-3}
        if channels:
            wanted.append((obj, channels))
    if not wanted:
        raise AnimationError("none of the parts that move in this file is in the model" if missing else "nothing moves in this file")

    for obj in objects:
        data = obj.animation_data
        if data is not None and data.action is not None and "blur_cycle" in data.action:
            data.action = None
            place = _own_place(obj, parents[obj])
            if place is not None and obj.parent == parents[obj]:
                obj.matrix_basis = obj.matrix_parent_inverse.inverted_safe() @ place

    action = bpy.data.actions.new(os.path.splitext(os.path.basename(path))[0])
    action["blur_cycle"] = path
    action.use_fake_user = True  # it stays in the .blend, also when another one is put onto the parts
    strip = action.layers.new("Layer").strips.new(type="KEYFRAME")
    for obj, channels in wanted:
        slot = action.slots.new(id_type="OBJECT", name=obj.name)
        bag = strip.channelbag(slot, ensure=True)
        data = obj.animation_data or obj.animation_data_create()
        data.action = action
        data.action_slot = slot
        obj.rotation_mode = "QUATERNION"
        for kind, keys in sorted(channels.items()):
            _curves(bag, kind, keys, start)
    scene = context.scene
    if set_scene:
        scene.render.fps = max(round(clip.rate), 1)
        scene.render.fps_base = scene.render.fps / clip.rate
        scene.frame_start, scene.frame_end = start, start + clip.last
    scene.frame_set(start)
    return [part_name(obj) for obj, _ in wanted], missing


# ---- export -------------------------------------------------------------------------------------

def frame_range(scene):
    """The frames that are played: the preview range when it is on."""
    if scene.use_preview_range:
        return scene.frame_preview_start, scene.frame_preview_end
    return scene.frame_start, scene.frame_end


def clip_name(root):
    """What to call the file: like the animation in Blender, if there is only one, else like the model."""
    actions = {obj.animation_data.action for obj in part_objects(root) if _is_animated(obj)} - {None}
    return actions.pop().name if len(actions) == 1 else root.name


@contextlib.contextmanager
def at_beginning(context, root):
    """For the export of the model itself. Inside, an animated model stands at the first frame. Gives its animated parts, and for
    each what it hangs on and where the file has it, seen from there: how they move belongs into the animation, not into the model."""
    objects, resting = part_objects(root), {}
    for obj, parent in _parents(objects, root).items():
        one, animated = obj, False
        while one is not None and one != parent and one != root:
            animated = animated or _is_animated(one)
            one = one.parent
        place = _own_place(obj, parent) if animated else None
        if place is not None:
            resting[obj] = (parent, place)
    everything = {root, *root.children_recursive}
    blocks = everything | {obj.data for obj in everything} | {getattr(obj.data, "shape_keys", None) for obj in everything}
    if not resting and not any(_is_animated(block) for block in blocks):
        yield resting
        return
    scene = context.scene
    frame, share = scene.frame_current, scene.frame_subframe
    scene.frame_set(frame_range(scene)[0])
    try:
        yield resting
    finally:
        scene.frame_set(frame, subframe=share)


def export_cycle(context, root, path, start, end):
    """Writes what the model's parts do from one frame to another. Returns (names of the parts that move, notes)."""
    if end <= start:
        raise AnimationError("the last frame has to come after the first one")
    scene, objects = context.scene, part_objects(root)
    parents = _parents(objects, root)
    tracks = {obj: {kind: [] for kind in PATHS} for obj in objects}
    frame, share, farthest = scene.frame_current, scene.frame_subframe, 1.0
    try:
        for number in range(start, end + 1):
            scene.frame_set(number)
            graph = context.evaluated_depsgraph_get()
            worlds = {obj: obj.evaluated_get(graph).matrix_world.copy() for obj in (root, *objects)}
            for obj in objects:
                farthest = max(farthest, *map(abs, worlds[obj].translation))
                for kind, value in _parts_of(worlds[parents[obj]].inverted_safe() @ worlds[obj]).items():
                    values = tracks[obj][kind]
                    if kind == cycle.ROTATION and values and sum(a * b for a, b in zip(values[-1], value)) < 0:
                        value = tuple(-x for x in value)
                    values.append(value)
    finally:
        scene.frame_set(frame, subframe=share)

    clip, away = cycle.Cycle(scene.render.fps / scene.render.fps_base, end - start), []
    smallest = {cycle.ROTATION: SMALLEST_TURN, cycle.POSITION: max(SMALLEST, 1e-6 * farthest), cycle.SCALE: SMALLEST}
    for obj in objects:
        bone = cycle.Bone(part_name(obj))
        for kind, values in tracks[obj].items():
            moves = any(_apart(kind, values[0], value) > smallest[kind] for value in values)
            bone.channels[kind] = list(enumerate(values)) if moves else [(0, values[0])]
        if not bone.moves:
            continue
        clip.bones.append(bone)
        place = _own_place(obj, parents[obj])
        if place is not None:
            rest = _parts_of(place)
            if any(_apart(kind, values[0], rest[kind]) > AWAY[kind == cycle.ROTATION] for kind, values in tracks[obj].items()):
                away.append(bone.name)
    if not clip.bones:
        raise AnimationError(f"no part of the model moves between frame {start} and frame {end}. Keyframes belong on the empties that are "
                             "called like the parts (e_door_left), not on the meshes under them")
    with open(path, "wb") as fh:
        fh.write(cycle.write(clip))
    notes = []
    if away:
        notes.append(f"The animation should begin with every part where the model has it. At frame {start} these are somewhere else: {', '.join(away)}")
    return [bone.name for bone in clip.bones], notes
