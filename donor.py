"""A car of your own built on one of the game's: its donor.

A Blur car is a file with a fixed list of parts, a body for each of them that things bump into, and a shadow. Your car takes the
file of the donor, and fills it with your meshes. So two collections are all that has to be named: the donor, an imported car,
and yours, with meshes and empties that are called like the parts of a car.

adopt() gives your collection the empty that stands for the model ("blur_model" is the donor's file, "blur_donor" tells that it
isn't the same car). It stands where the middle of the donor's wheels is in your car, so your car may stand anywhere and look
anywhere. refresh() then keeps the empties in line with what your meshes say: an empty with the name of a part is that part, the
wheels turn where the tyres are, and the bend points lie on your panels.
"""

import math
import os
import re

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from . import animation, exporter, importer, light, materials, shapes
from .blur import chunks, collision, names, parts
from .blur import model as blurmodel

AROUND = {"m_collisionmesh", "e_carcollider", "e_objectcollider"}   # the shapes around the whole car
STRUCTURE = {"e_exterior", "defaultelement"}        # what never comes off, and is solid in a few cars
CORNERS = ("frontleft", "frontright", "backleft", "backright")
# What comes off in a crash. Nearly all of these are solid in the cars of the game, so they are in a car of one's own as well, whether
# the donor has such a part or not
COMES_OFF = {"bumper", "bonnet", "boot", "door", "wing", "mirror", "licenseplate"}
ABOVE_THE_HUBS = 0.03       # metres; the body's shape begins here, the road isn't its business
LOOSE = 0.10                # metres; a mesh this far from everything that it hangs with hangs in the air
SMALLEST_GAP = 0.03         # metres; another panel has to be this near to be the better one


class DonorError(Exception):
    pass


# ---- the donor's file ------------------------------------------------------------------------------

class Donor:
    """What a car's file says about its parts. Boxes and corners are in Blender's axes, in the car."""

    def __init__(self, path):
        with open(path, "rb") as fh:
            self.data = fh.read()
        self.path, self.sd = path, importer.SceneData(self.data)
        root = chunks.parse(self.data)
        self.elements = blurmodel.read_elements(self.data, root)
        self.places = [importer.element_matrix(e) for e in self.elements]
        self.named = {e.name.lower(): n for n, e in reversed(list(enumerate(self.elements)))}
        self.known = {names.meaning(e.name): n for n, e in reversed(list(enumerate(self.elements))) if names.meaning(e.name)}
        self.boxes, self.shadows, self.drawn = {}, [], []
        for p in self.sd.parts:
            levels = [level for level in range(len(p.lods)) if len(self.sd.triangles(p, level))]
            if not levels:
                continue
            self.drawn.append((levels[0], p.key))
            layout = self.sd.layout(p)
            if parts.is_shadow(layout):
                self.shadows.append(p)
                continue
            rows = self.sd.rows(p.vb)[p.base + np.unique(self.sd.triangles(p, levels[0]))]
            points = importer.attribute(rows, layout, parts.POSITION, 0, 3)
            if points is None or not 0 <= p.element < len(self.elements):
                continue
            points = points[:, [0, 2, 1]] + np.array(self.places[p.element].translation)
            low, high = self.boxes.get(p.element, (points[0], points[0]))
            self.boxes[p.element] = np.array([np.minimum(low, points.min(0)), np.maximum(high, points.max(0))])
        self.solid = set()
        path = chunks.find_path(root, "Coll")
        if path:
            marks = {e.tag: n for n, e in enumerate(self.elements)}
            try:
                bodies = collision.read(self.data, path[-1].payload_offset, path[-1].offset + path[-1].size)
            except collision.CollisionError:
                bodies = []
            self.solid = {marks[b["handle"]] for b in bodies if b["handle"] in marks and b["handle"] not in (0, 0xFFFFFFFF)
                          and any(s["type"] == 3 for s in b.get("shapes", []))}
        self.whole = np.array([np.min([b[0] for b in self.boxes.values()], 0), np.max([b[1] for b in self.boxes.values()], 0)]) \
            if self.boxes else np.zeros((2, 3))

    def is_car(self):
        return all(f"e_wheel_{corner}" in self.named for corner in CORNERS)

    def find(self, name):
        """The number of the part with this name, or with another one that the game reads the same way."""
        number = self.named.get(name.lower())
        return self.known.get(names.meaning(name)) if number is None and names.meaning(name) else number

    def above(self, number):
        """The numbers of all that a part hangs on, the nearest first."""
        found, number = [], self.elements[number].parent
        while number >= 0 and number not in found:
            found.append(number)
            number = self.elements[number].parent
        return found

    def box_below(self, number):
        """The box around what a part and all that hangs on it draw."""
        found = [b for n, b in self.boxes.items() if n == number or number in self.above(n)]
        return np.array([np.min([b[0] for b in found], 0), np.max([b[1] for b in found], 0)]) if found else None



_read = {}      # {path: (when it was written, Donor)}


def read(path):
    path = bpy.path.abspath(path)
    try:
        when = os.path.getmtime(path)
        if path not in _read or _read[path][0] != when:
            _read.clear()
            _read[path] = when, Donor(path)
    except (OSError, blurmodel.ModelError) as e:
        raise DonorError(f"the donor's file can't be read: {e}") from e
    return _read[path][1]


# ---- the two collections ---------------------------------------------------------------------------

def root_in(coll):
    """The empty that stands for the model in a collection, or None."""
    if coll is None:
        return None
    return next((o for o in coll.all_objects if "blur_model" in o), None)


def is_donor(_self, coll):
    root = root_in(coll)
    return root is not None and "blur_donor" not in root and root.name in coll.objects


def can_be_car(_self, coll):
    """Whether to offer a collection as the user's car: not those that an import makes below its own."""
    return not re.search(r" (Collision|Shadow|LOD\d)(\.\d+)?$", coll.name)


class BLUR_PG_car(bpy.types.PropertyGroup):
    donor: bpy.props.PointerProperty(name="Donor", type=bpy.types.Collection, poll=is_donor,
                                     description="An imported car of the game. Your car gets its file, and what it lacks")
    car: bpy.props.PointerProperty(name="My Car", type=bpy.types.Collection, poll=can_be_car,
                                   description="The collection with your meshes and empties")


def settings(context):
    return getattr(context.scene, "blur_car", None)


def chosen_root(context):
    """The model of the user's own car, when one is named in the Blur tab and is a model already."""
    chosen = settings(context)
    root = root_in(chosen.car) if chosen is not None else None
    return root if root is not None and root.name in context.scene.objects else None


# ---- reading the scene -----------------------------------------------------------------------------

_world = exporter._world


def drawn_meshes(root):
    """The meshes of the most detailed level that a model draws."""
    return [o for o in exporter._model_objects(root) if o.type == "MESH" and "blur_collision" not in o
            and not o.get("blur_shadow") and not o.get("blur_lod", 0) and len(o.data.vertices)]


class Shape:
    """The meshes of a car as they are shown, with their modifiers: corners and triangles in the car's space."""

    def __init__(self, context, root):
        self.root, self.back = root, _world(root).inverted_safe()
        self.depsgraph, self.held = context.evaluated_depsgraph_get(), {}
        self.meshes = drawn_meshes(root)
        self.below = {}
        for obj in self.meshes:
            part = animation.part_of(obj.parent)
            self.below.setdefault(part, []).append(obj)

    def of(self, obj):
        """(corners, triangles) of a mesh."""
        if obj.name not in self.held:
            ev = obj.evaluated_get(self.depsgraph)
            mesh = ev.to_mesh()
            try:
                mesh.calc_loop_triangles()
                points = np.empty(len(mesh.vertices) * 3, np.float32)
                mesh.vertices.foreach_get("co", points)
                triangles = np.empty(len(mesh.loop_triangles) * 3, np.int32)
                mesh.loop_triangles.foreach_get("vertices", triangles)
            finally:
                ev.to_mesh_clear()
            m = np.array(self.back @ _world(obj), float)
            self.held[obj.name] = points.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3], triangles.reshape(-1, 3)
        return self.held[obj.name]

    def points(self, objects):
        """The corners of the faces of these meshes."""
        found = [points[np.unique(triangles)] for points, triangles in map(self.of, objects) if len(triangles)]
        return np.concatenate(found) if found else np.zeros((0, 3))

    def tree(self, objects):
        points, triangles, at = [], [], 0
        for some, faces in map(self.of, objects):
            if len(faces):
                points.append(some)
                triangles.append(faces + at)
                at += len(some)
        return BVHTree.FromPolygons(np.concatenate(points).tolist(), np.concatenate(triangles).tolist()) if points else None


def parts_of(root):
    """{number in the file's list: the empty} of a model, and the added parts."""
    every = animation.part_objects(root)
    return ({int(o["blur_element"]): o for o in reversed(every) if "blur_element" in o}, [o for o in every if "blur_new" in o])


def _set_place(root, obj, place):
    """Puts an empty where the file is going to have it. What hangs on it stays where it is. (Its turn and size are of no matter.)"""
    obj["blur_matrix"] = [x for row in place for x in row]
    goal = _world(root) @ place
    if (goal.translation - _world(obj).translation).length > 1e-6:
        below = {child: _world(child) for child in obj.children}
        _put(obj, goal)
        for child, where in below.items():
            _put(child, where)


def _put(obj, place):
    above = _world(obj.parent) if obj.parent is not None else Matrix.Identity(4)
    obj.matrix_basis = (above @ obj.matrix_parent_inverse).inverted_safe() @ place


def _hang(obj, on):
    place = _world(obj)
    obj.parent = on
    obj.matrix_parent_inverse.identity()
    _put(obj, place)


# ---- making the user's collection a model ----------------------------------------------------------

def _from_the_donor(obj, donor):
    """Whether a mesh is one of the donor's: copied into the user's car, and not of another car."""
    keys, mine = str(obj["blur_parts"]).split(";"), {p.key: p for p in donor.sd.parts}
    ids = obj.data.attributes.get(importer.VERTEX_ID)
    if ids is None or ids.domain != "POINT" or any(key not in mine for key in keys):
        return False
    numbers = np.empty(len(obj.data.vertices), np.int32)
    ids.data.foreach_get("value", numbers)
    places = np.empty(len(numbers) * 3, np.float32)
    obj.data.vertices.foreach_get("co", places)
    places, near = places.reshape(-1, 3)[:, [0, 2, 1]], np.zeros(len(numbers), bool)
    for key in keys:
        p = mine[key]
        rows = donor.sd.rows(p.vb)[p.base:p.base + p.span]
        fits = (numbers >= 0) & (numbers < len(rows))
        points = importer.attribute(rows, donor.sd.layout(p), parts.POSITION, 0, 3)
        near[fits] |= np.abs(points[numbers[fits]] - places[fits]).max(1) < 1e-3
    return near.mean() > 0.3


def adopt(context, coll, donor, donor_root):
    """The empty that stands for the model of the user's car, made from the donor's."""
    root = bpy.data.objects.new(coll.name, None)
    root.empty_display_type = "ARROWS"
    root["blur_donor"], root["blur_model"] = True, donor.path
    root["blur_effects"] = donor_root.get("blur_effects", "") or ";".join(parts.effects_in(donor.sd.scene))
    # everything that the donor draws is gone, unless the user has it in the car
    root["blur_imported"] = ";".join(f"{level}:{key}" for level, key in donor.drawn)
    coll.objects.link(root)
    for obj in coll.all_objects:
        if obj.type == "MESH" and "blur_parts" in obj and "blur_collision" not in obj and not _from_the_donor(obj, donor):
            for word in ("blur_parts", "blur_element", "blur_lod"):         # it comes from another model: to this one it is new
                if word in obj:
                    del obj[word]
        if "blur_collision" in obj or obj.type == "MESH" and obj.get("blur_shadow"):
            obj["blur_unused"] = True               # those of the donor's file are made to fit
    _gather(root, coll)
    return root


def _gather(root, coll):
    """Hangs on the model what lies loose in the collection. Returns the objects."""
    inside, loose = set(coll.all_objects), []
    for obj in inside:
        if obj is not root and obj.parent not in inside and "blur_model" not in obj and "blur_unused" not in obj:
            loose.append(obj)
    for obj in loose:
        _hang(obj, root)
    return loose


TIES = ("blur_element", "blur_tag", "blur_parent", "blur_matrix", "blur_carried", "blur_added", "blur_new", "blur_name")


def _own_name(obj):
    """What an empty is called in the Outliner, without the number that Blender puts behind a name that is there twice."""
    return re.sub(r"\.\d{3,}$", "", obj.name)


def _empties(root):
    return [o for o in root.children_recursive if o.type == "EMPTY" and "blur_collision" not in o and "blur_hinge" not in o]


def _name_parts(root, donor):
    """Ties every empty that is called like a part of the donor to that part; others with the name of a part become new ones.
    What an empty is called in the Outliner decides. Returns {number: empty}."""
    taken, every = {}, _empties(root)
    wanted = {obj: donor.find(_own_name(obj)) for obj in every}
    for obj in sorted(every, key=lambda o: (o.get("blur_element", -1) != wanted[o], "blur_added" in o)):
        number, name = wanted[obj], _own_name(obj)
        if number is not None and number not in taken:
            taken[number] = obj
            if obj.get("blur_element", -1) != number or obj.get("blur_tag") != f"{donor.elements[number].tag:#010x}":
                _untie(obj)
                _stamp(obj, donor, number)
        elif number is None and re.match(r"(?i)[em]_[a-z]", name):
            if "blur_new" not in obj or obj.get("blur_name") != name:
                _untie(obj)
                obj["blur_new"], obj["blur_name"] = True, name
        else:
            _untie(obj)
    return taken


def _untie(obj):
    for word in TIES:
        if word in obj:
            del obj[word]


def _stamp(obj, donor, number):
    element = donor.elements[number]
    obj["blur_element"], obj["blur_name"], obj["blur_tag"] = number, element.name, f"{element.tag:#010x}"
    obj["blur_parent"] = element.parent if element.parent >= 0 and element.parent != number else -1
    obj["blur_matrix"] = [x for row in donor.places[number] for x in row]


# ---- where things are ------------------------------------------------------------------------------

def _meshes_below(shape, part, stop=()):
    """The meshes of a part and of what hangs on it, except below the parts in `stop`."""
    found = list(shape.below.get(part, []))
    waiting = list(part.children)
    while waiting:
        obj = waiting.pop()
        if obj in stop:
            continue
        if obj in shape.below:
            found += shape.below[obj]
        waiting += obj.children
    return found


def _tyre_box(shape, taken, donor, corner):
    """(the box of a tyre in the user's car, that of the donor's), or None. Without a tyre: the rim, or all of the wheel."""
    for word in ("tyre", "alloyrim", "wheel"):
        number = donor.find(f"e_{word}_{corner}")
        if number is None or number not in taken or donor.box_below(number) is None:
            continue
        points = shape.points(_meshes_below(shape, taken[number]))
        if len(points):
            return shapes.box(points), donor.box_below(number)
    return None


def _align(shape, taken, donor):
    """Stands the model's own empty where the user's car has its wheels, and as the car looks. Nothing else moves. Returns whether
    the car has all four."""
    root, centres = shape.root, {}
    for corner in CORNERS:
        both = _tyre_box(shape, taken, donor, corner)
        if both is None:
            return False
        centres[corner] = both[0].mean(0), both[1].mean(0)
    mine, theirs = (np.array([centres[c][k] for c in CORNERS]) for k in (0, 1))
    front = _world(root).to_3x3() @ Vector(mine[:2].mean(0) - mine[2:].mean(0))
    if math.hypot(front.x, front.y) < 0.1:
        return True
    angle = math.atan2(-front.x, front.y)
    quarter = round(angle / (math.pi / 2)) * math.pi / 2
    if abs(angle - quarter) < math.radians(3):
        angle = quarter
    middle = _world(root) @ Vector(mine.mean(0))
    turn = Matrix.Rotation(angle, 4, "Z")
    goal = Matrix.Translation(middle) @ turn @ Matrix.Translation(-Vector((0, *theirs.mean(0)[1:])))
    now = _world(root)
    if (goal.translation - now.translation).length > 0.002 or max(abs(a - b) for x, y in zip(goal, now) for a, b in zip(x, y)) > 0.002:
        below = {child: _world(child) for child in root.children if "blur_chase" not in child and "blur_cabin_light" not in child}    # (they go along)
        root.matrix_parent_inverse.identity()
        _put(root, goal)
        for child, where in below.items():
            _put(child, where)
        shape.back = goal.inverted_safe()
        shape.held.clear()
    return True


def _place_wheels(shape, taken, donor):
    """Puts the pivots at each wheel into the middle of its tyre. Returns {number of the part: how far it is from the donor's}."""
    moved = {}
    for corner in CORNERS:
        wheel = donor.find(f"e_wheel_{corner}")
        both = _tyre_box(shape, taken, donor, corner) if wheel is not None else None
        if both is None:
            continue
        shift = Vector(both[0].mean(0) - both[1].mean(0))
        for number in range(len(donor.elements)):
            if number == wheel or wheel in donor.above(number):
                moved[number] = shift
                if number in taken and "blur_pivot" not in taken[number]:
                    _set_place(shape.root, taken[number], Matrix.Translation(shift) @ donor.places[number])
                    taken[number]["blur_carried"] = True
    return moved


def _panel_boxes(shape, taken, donor):
    """{number of a part: (its box in the donor, its box in the user's car)} of those that draw something in both."""
    found = {}
    for number, box in donor.boxes.items():
        if number in taken:
            points = shape.points(shape.below.get(taken[number], []))
            if len(points):
                found[number] = box, shapes.box(points)
    return found


def _place_bends(shape, taken, donor, whole):
    """Puts the added bend points on the user's panels, each at the same share of the panel as in the donor."""
    panels = None
    for number, obj in taken.items():
        panel = names.bends(donor.elements[number].name)
        if panel is None or "blur_added" not in obj:
            continue
        if panels is None:
            panels = _panel_boxes(shape, taken, donor)
        place = np.array(donor.places[number].translation)
        near = [both for n, both in panels.items() if (names.meaning(donor.elements[n].name) or ("",))[0] == panel[0]
                and np.linalg.norm(np.maximum(np.maximum(both[0][0] - place, place - both[0][1]), 0)) < 0.5]
        old, new = min(near, key=lambda both: np.linalg.norm(np.maximum(np.maximum(both[0][0] - place, place - both[0][1]), 0))) \
            if near else (donor.whole, whole)
        goal = shapes.moved(place, old, new)
        _set_place(shape.root, obj, Matrix.LocRotScale(Vector(goal), donor.places[number].to_quaternion(), None))


def refresh(context, root, align=False):
    """Brings the empties of a car with a donor in line with its meshes and their names. Returns (Donor, Shape, {number: empty})."""
    donor = read(root["blur_model"])
    for coll in root.users_collection:
        _gather(root, coll)
    taken = _name_parts(root, donor)
    shape = Shape(context, root)
    if align:
        _align(shape, taken, donor)
    _place_wheels(shape, taken, donor)
    for obj in parts_of(root)[1]:           # no part of any car of the game is turned: only its place counts
        place = _world(root).inverted_safe() @ _world(obj)
        straight = Matrix.Translation(place.translation)
        if max(abs(a - b) for x, y in zip(place, straight) for a, b in zip(x, y)) > 1e-5:
            below = {child: _world(child) for child in obj.children}
            _put(obj, _world(root) @ straight)
            for child, where in below.items():
                _put(child, where)
    points = shape.points(shape.meshes)
    _place_bends(shape, taken, donor, shapes.box(points) if len(points) else donor.whole)
    return donor, shape, taken


# ---- Add Missing Essential Empties -----------------------------------------------------------------

def add_missing(context, coll, donor_coll):
    """Gives the user's car the essential parts of the donor that it lacks. Returns lines that say what was done."""
    donor_root = root_in(donor_coll)
    if donor_root is None:
        raise DonorError("Choose the donor first: the collection of an imported car")
    donor, root, said = read(donor_root["blur_model"]), root_in(coll), []
    if root is donor_root:
        raise DonorError("My Car and Donor are the same collection")
    if not donor.is_car():
        raise DonorError(f"{donor_coll.name} isn't a car: it has no wheels")
    if root is None:
        root = adopt(context, coll, donor, donor_root)
    elif "blur_donor" in root and os.path.normcase(bpy.path.abspath(root["blur_model"])) != os.path.normcase(donor.path):
        raise DonorError(f"{coll.name} is built on {os.path.basename(root['blur_model'])} already: choose that one as the donor")
    own = "blur_donor" in root
    if own:
        taken = _name_parts(root, donor)
    else:                       # an imported car of its own: what it lacks is added to its list
        taken = {donor.find(animation.part_name(o)): o for o in reversed(animation.part_objects(root))
                 if donor.find(animation.part_name(o)) is not None}
    # meshes that are called like a part which has no empty: that part is wanted, too
    waiting = {}
    if own:
        for obj in drawn_meshes(root):
            number = donor.find(re.sub(r"\.\d{3,}$", "", obj.name))
            if number is not None and number not in taken and "blur_parts" not in obj:
                waiting.setdefault(number, []).append(obj)
    added = []
    for number, element in enumerate(donor.elements):
        if number in taken or not (names.is_essential(element.name) or number in waiting) or donor.find(element.name) != number:
            continue
        if not own and not element.name.lower().startswith("e_"):       # bend points and such are there or not, in its own file
            continue
        for one in [number, *donor.above(number)][::-1]:
            if one not in taken:
                taken[one] = _add(root, coll, donor, one, taken, own)
                added.append(donor.elements[one].name)
    for number, objects in waiting.items():
        for obj in objects:
            _hang(obj, taken[number])
    outside = donor.named.get("e_exterior", donor.named.get("defaultelement"))
    fresh = _new_ones(root, coll, donor) if own else []
    if own:
        # what hangs on no part: a part goes where the donor has it, a mesh onto the bodywork
        for number, obj in taken.items():
            above = donor.elements[number].parent
            if above in taken and _part_above(obj) is None and taken[above] not in obj.children_recursive:
                _hang(obj, taken[above])
        if outside in taken:
            loose = [o for o in [*drawn_meshes(root), *parts_of(root)[1]] if _part_above(o) is None and "blur_parts" not in o]
            for obj in loose:
                _hang(obj, taken[outside])
            if loose:
                said.append(f"{len(loose)} object(s) that hung on nothing are on {animation.part_name(taken[outside])}")
    bends = [name for name in added if names.bends(name)]
    others = [name for name in added if not names.bends(name)]
    said.insert(0, "Nothing essential was missing" if not added else f"{len(added)} added: " + ", ".join(others)
                + (" and " if others and bends else "") + (f"{len(bends)} bend points" if bends else ""))
    if fresh:
        said.append(f"{len(fresh)} part(s) that the donor hasn't got: {', '.join(fresh)}")
    if own:
        for mat in {m for obj in drawn_meshes(root) if "blur_parts" not in obj for m in obj.data.materials if m is not None}:
            materials.fill_shared(mat, donor.path)          # cracks and dents: the donor has them
        _donor, shape, taken = refresh(context, root, align=True)
        there = [c for c in CORNERS if _tyre_box(shape, taken, donor, c) is not None]
        if len(there) < 4:
            said.append(f"No mesh at the wheel(s) {', '.join(c for c in CORNERS if c not in there)}: hang the tyres on e_Tyre_…, "
                        "then click this again")
    return said


def is_part_name(name):
    """Whether this is what a part of a car is called: by the game, or by the plugin BlurAddOns."""
    return names.meaning(name) is not None or names.numbered_lamp(name) is not None or \
        re.match(r"(?i)e_", name) is not None and names.for_plugin(name) is not None


def _new_ones(root, coll, donor):
    """Makes an empty for each mesh that is called like a part which the donor hasn't got, where the mesh hangs. (_name_parts() then
    makes it a part.) Returns their names."""
    made = {}
    for obj in drawn_meshes(root):
        name = _own_name(obj)
        if "blur_parts" in obj or not is_part_name(name) or donor.find(name) is not None:
            continue
        key = names.meaning(name) or name.lower()
        if key not in made:
            there = next((o for o in _empties(root) if (names.meaning(_own_name(o)) or _own_name(o).lower()) == key), None)
            if there is None:
                there = bpy.data.objects.new(name, None)
                there.empty_display_type, there.empty_display_size = "PLAIN_AXES", 0.1
                there["blur_new"], there["blur_name"] = True, name
                coll.objects.link(there)
                there.parent = _part_above(obj) or root
                _put(there, _world(root))
                made[key] = there, name
            else:
                made[key] = there, None
        if _part_above(obj) is not made[key][0]:
            _hang(obj, made[key][0])
    return [name for _empty, name in made.values() if name]


def _part_above(obj):
    return animation.part_of(obj.parent) if obj.parent is not None else None


def _add(root, coll, donor, number, taken, own):
    element = donor.elements[number]
    obj = bpy.data.objects.new(element.name, None)
    obj.empty_display_type, obj.empty_display_size = "PLAIN_AXES", 0.1
    coll.objects.link(obj)
    obj.parent = taken.get(element.parent, root)
    if own:
        _stamp(obj, donor, number)
        obj["blur_added"] = True
    else:
        obj["blur_new"], obj["blur_name"] = True, element.name
    _put(obj, _world(root) @ donor.places[number])
    return obj


# ---- Generate Collision ----------------------------------------------------------------------------

def generate(context, coll, donor_coll=None):
    """Closed shapes for every part that is solid in the donor or comes off, and those around the whole car; and the outline that
    throws the shadow. Returns lines that say what was done."""
    root = root_in(coll)
    donor_root = root_in(donor_coll) or root
    if root is None:
        raise DonorError("Click Add Missing Essential Empties first")
    donor = read(donor_root["blur_model"])
    if not donor.is_car():
        raise DonorError(f"{donor_root.name} isn't a car: it has no wheels")
    own = "blur_donor" in root
    if own:
        file, shape, taken = refresh(context, root)
        _bring_shapes(context, root, coll, file)
        moved = _place_wheels(shape, taken, file)
    else:
        file, moved = read(root["blur_model"]), {}
        _bring_shapes(context, root, coll, file)
        shape, taken = Shape(context, root), parts_of(root)[0]
    everything = shape.points(shape.meshes)
    if not len(everything):
        raise DonorError(f"{coll.name} has no meshes")
    whole = shapes.box(everything)
    empties = [*taken.values(), *parts_of(root)[1]]
    solid_names = {donor.elements[n].name.lower() for n in donor.solid} | {file.elements[n].name.lower() for n in file.solid}
    meanings = {names.meaning(name) for name in solid_names} - {None}

    def is_solid(obj):
        name = animation.part_name(obj).lower()
        kind = names.meaning(name)
        return name in solid_names or kind in meanings or "blur_new" in obj and kind is not None and kind[0] in COMES_OFF and kind[1] != "centre"

    # what has a shape of its own doesn't count to the part it hangs on, and a mirror never does: it breaks off
    stop = {o for o in empties if is_solid(o) or (names.meaning(animation.part_name(o)) or ("",))[0] == "mirror"}
    bodies, off, count, lacking = _shapes_there(root, file), [], 0, []

    def goal(number, part, stock):
        """(corners, triangles, how far off) for a part, or None when the car doesn't have it."""
        name = animation.part_name(part).lower() if part is not None else file.elements[number].name.lower()
        if name == "m_collisionmesh":
            above = everything[everything[:, 2] > ABOVE_THE_HUBS]
            return shapes.fitted(above if len(above) > 3 else everything, 60, True)
        if name == "e_carcollider":
            return shapes.fitted(everything, 60, True)
        if name == "e_objectcollider":
            return *(shapes.stretched(stock, file.whole, whole) if stock is not None else shapes.fitted(everything, 24, True)[:2]), 0.0
        if name.endswith("_hull") and file.elements[number].parent in taken:     # a plate's shape is a part of its own in some cars
            part = taken[file.elements[number].parent]
        mine = _meshes_below(shape, part, stop - {part}) if part is not None else []
        points = shape.points(mine)
        if len(points) < 4:
            return None
        old = file.box_below(number) if stock is not None and (names.meaning(name) or ("",))[0] in ("wheel", "tyre") else None
        if old is not None and np.abs(shapes.box(stock) - old).max() < 0.05:        # round as the donor's
            return *shapes.stretched(stock, old, shapes.box(points)), 0.0
        return shapes.fitted(points)

    for number, found in bodies.items():
        part = taken.get(number)
        body = found[0].parent
        if part is not None and body.parent != part:
            _hang(body, part)
        if number in moved:                 # the body of a wheel goes along with it
            place = Matrix.Translation(moved[number]) @ exporter._matrix(body.get("blur_stock", body["blur_matrix"]))
            body["blur_stock"] = body.get("blur_stock", body["blur_matrix"])
            body["blur_matrix"] = [x for row in place for x in row]
        _put(body, _world(root) @ exporter._matrix(body["blur_matrix"]))
        stock = _stock(found[0], file)
        name = file.elements[number].name
        if name.lower() in STRUCTURE:           # often several: they keep their places in the car
            for one in found:
                _reshape(root, one, *shapes.stretched(_stock(one, file), file.whole, whole))
            count += len(found)
            continue
        try:
            made = goal(number, part, stock)
        except ValueError:
            made = None
        if made is None:
            made = *shapes.tucked_away(stock, whole), 0.0
            lacking.append(name)
        else:
            count += 1
            off.append((made[2], name))
        _reshape(root, found[0], *made[:2])
        if name.lower() not in AROUND and number not in moved:       # (the weight of the car itself stays)
            found[0]["blur_fitted"] = True
        for more in found[1:]:
            bpy.data.objects.remove(more)
    # parts that the file hasn't got, or has nothing solid for
    home = next((found[0].users_collection[0] for found in bodies.values()), coll)
    for part in empties:
        name = animation.part_name(part)
        if not is_solid(part) or part.get("blur_element", -1) in bodies or name.lower() in AROUND | STRUCTURE \
                or (names.meaning(name) or ("",))[0] in ("wheel", "tyre"):
            continue
        for old in [o for o in part.children if o.get("blur_fitted")]:
            bpy.data.objects.remove(old)
        try:
            made = goal(-1, part, None)
        except ValueError:
            made = None
        if made is not None:
            _new_hull(root, part, home, *made[:2])
            count += 1
            off.append((made[2], name))
    shadows = _shadows(root, coll, file, everything, own, context)
    worst = max(off, default=(0.0, ""))
    said = [f"{count} collision shapes" + (" and the shadow" if shadows else "") + f" made. Largest distance to the car: {worst[0] * 100:.1f} cm"
            + (f" ({worst[1]})" if worst[1] else "")]
    if lacking:
        said.append(f"Not in your car, so not solid: {', '.join(lacking)}")
    root["blur_generated"] = _state(shape)
    return said


def bake_light(context, coll, chosen):
    """Works out the daylight for the user's meshes: for all of them, or only for the `chosen` ones. What was copied from the donor
    keeps the light that it has. Returns lines that say what was done."""
    root = root_in(coll)
    if root is None:
        raise DonorError("Click Add Missing Essential Empties first")
    every = drawn_meshes(root)
    picked = [o for o in every if o in chosen]
    mine = picked or [o for o in every if "blur_parts" not in o]
    if not mine:
        raise DonorError("These meshes are the game's own, and have light. To bake one of them again, select it")
    back = _world(root).inverted_safe()
    places = light.bake(mine, every, lambda obj: back @ _world(obj))
    context.view_layer.update()
    if not picked:
        root["blur_light"] = _state(Shape(context, root))
    return [f"Daylight baked for {len(mine)} mesh(es)" + (" of the selection" if picked else "") + f", at {places:,} places"]


def _state(shape):
    """A few numbers that change when the car's meshes do."""
    points = shape.points(shape.meshes)
    return [len(points), *(round(float(x), 3) for x in points.mean(0)), *(round(float(x), 3) for x in shapes.box(points).ravel())]


def _bring_shapes(context, root, coll, file):
    """Makes the shapes of the model's file that aren't in the scene: the first time all of them, later those that the user has
    deleted. Each body hangs on its part."""
    there = {}
    for obj in sorted((o for o in exporter._model_objects(root) if "blur_shape" in o), key=lambda o: coll in o.users_collection[:]):
        if there.setdefault(str(obj["blur_shape"]), obj) is not obj:
            bpy.data.objects.remove(obj)            # it came along with a wheel of the donor: the car has its own
    if file.solid and file.solid <= set(_shapes_there(root, file)):
        return
    made, _notes = importer.import_collision(file.data, file.elements, root.name, coll, root, parts_of(root)[0])
    if made is None:
        raise DonorError(f"{os.path.basename(file.path)} has no collision shapes")
    home = next((c for obj in there.values() for c in obj.users_collection if c != coll), None)
    for body in [o for o in made.objects if "." not in str(o["blur_shape"])]:
        new = [body, *body.children]
        old = [obj for number, obj in there.items() if number.split(".")[0] == str(body["blur_shape"])]
        keeps = any(obj.type == "MESH" and len(obj.data.vertices) for obj in old)
        for obj in new if keeps else old:
            for child in obj.children:
                if "blur_shape" not in child:       # a shape of the user's own
                    _hang(child, body)
            bpy.data.objects.remove(obj)
        if not keeps and home is not None:
            for obj in new:
                home.objects.link(obj)
    if home is not None:
        bpy.data.collections.remove(made)
    else:
        importer._exclude(context, made)


def _shapes_there(root, file):
    """{number of a part: the hulls of its body} of the shapes that the model came with."""
    marks = {f"{e.tag:#010x}": n for n, e in enumerate(file.elements)}
    found = {}
    for obj in exporter._model_objects(root):
        if obj.get("blur_collision") == "hull" and "blur_shape" in obj and obj.parent is not None and "blur_unused" not in obj:
            number = marks.get(str(obj.parent.get("blur_handle", "")))
            if number is not None:
                found.setdefault(number, []).append(obj)
    for hulls in found.values():
        hulls.sort(key=lambda o: [int(x) for x in str(o["blur_shape"]).split(".")])
    return found


def _stock(obj, file):
    """The corners that a hull has in the file, in the car."""
    path = chunks.find_path(chunks.parse(file.data), "Coll")[-1]
    if not hasattr(file, "bodies"):
        file.bodies = collision.read(file.data, path.payload_offset, path.offset + path.size)
    body, child = (int(x) for x in str(obj["blur_shape"]).split("."))
    body = file.bodies[body]
    one = body["shapes"][child]
    place = importer._placement(body["rotation"], [a + b for a, b in zip(body["position"], body["centre"])]) \
        @ importer._placement(one["rotation"], one["position"])
    m = np.array(place, float)
    return np.array(one["vertices"], float)[:, [0, 2, 1]] @ m[:3, :3].T + m[:3, 3]


def _reshape(root, obj, corners, triangles):
    """Gives a hull these corners (in the car's space), and puts it back where the file has it in its body."""
    obj.matrix_parent_inverse.identity()
    obj.matrix_basis = exporter._matrix(obj["blur_matrix"])
    back = np.array(_world(obj).inverted_safe() @ _world(root), float)
    old, mesh = obj.data, bpy.data.meshes.new(obj.data.name)
    mesh.from_pydata((corners @ back[:3, :3].T + back[:3, 3]).tolist(), [], triangles.tolist())
    for material in old.materials:
        mesh.materials.append(material)
    obj.data = mesh
    if not old.users:
        bpy.data.meshes.remove(old)


def _new_hull(root, part, home, corners, triangles):
    name = f"COL {animation.part_name(part)} hull"
    back = np.array(_world(part).inverted_safe() @ _world(root), float)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata((corners @ back[:3, :3].T + back[:3, 3]).tolist(), [], triangles.tolist())
    mesh.materials.append(importer._surface_material("Default"))
    obj = bpy.data.objects.new(name, mesh)
    obj["blur_collision"], obj["blur_fitted"] = "hull", True
    obj.show_wire = True
    home.objects.link(obj)
    obj.parent = part


def _shadows(root, coll, file, everything, own, context):
    """Makes the shapes that throw the shadow fit. Returns how many there are."""
    there = {str(o["blur_parts"]): o for o in exporter._model_objects(root) if o.get("blur_shadow") and "blur_parts" in o
             and "blur_unused" not in o and not o.get("blur_lod", 0)}
    if own:
        for p in file.shadows:
            if p.key in there:
                continue
            element = file.elements[p.element]
            mesh, keys = importer.build_mesh(file.sd, f"{element.name} shadow", [(p, 0)], {})
            if mesh is None:
                continue
            obj = bpy.data.objects.new(f"{element.name} shadow", mesh)
            obj["blur_lod"], obj["blur_shadow"], obj["blur_element"], obj["blur_parts"] = 0, True, p.element, ";".join(keys)
            obj.display_type = "WIRE"
            holder = next((c for c in coll.children if c.name == f"{coll.name} Shadow"), None)
            if holder is None:
                holder = bpy.data.collections.new(f"{coll.name} Shadow")
                coll.children.link(holder)
                importer._exclude(context, holder)
            holder.objects.link(obj)
            obj.parent = parts_of(root)[0].get(p.element, root)
            there[p.key] = obj
    corners, triangles = shapes.outline(everything)
    for obj in there.values():
        back = np.array(_world(obj).inverted_safe() @ _world(root), float)
        old, mesh = obj.data, bpy.data.meshes.new(obj.data.name)
        mesh.from_pydata((corners @ back[:3, :3].T + back[:3, 3]).tolist(), [], triangles.tolist())
        for material in old.materials:
            mesh.materials.append(material)
        obj.data = mesh
        if not old.users:
            bpy.data.meshes.remove(old)
    return len(there)


# ---- the check -------------------------------------------------------------------------------------

def check(context, root):
    """[(icon, text, object)]: what is wrong with a car that is built on another one, and what hangs in the air."""
    found = []
    if "blur_donor" in root:
        try:
            donor, shape, taken = refresh(context, root)
        except DonorError as e:
            return [("ERROR", str(e), None)]
        found += _about_wheels(shape, taken, donor)
        lacking = [donor.elements[n].name for n in sorted(donor.solid - set(_shapes_there(root, donor)))]
        if not str(root.get("blur_shapes", "")):
            found.append(("ERROR", "The car still bumps into things with the donor's shape: click Generate Collision", None))
        elif lacking:
            found.append(("ERROR", f"{len(lacking)} collision shape(s) were deleted ({', '.join(lacking[:3])}{'…' if len(lacking) > 3 else ''}), so "
                          "things go through the car there: click Generate Collision to make them again", None))
        elif "blur_generated" in root and list(root["blur_generated"]) != _state(shape):
            found.append(("INFO", "The car has changed since its collision was made: click Generate Collision again", None))
        dark = [o.name for o in shape.meshes if "blur_parts" not in o and light.lacks_light(o)]
        if dark:
            found.append(("ERROR", f"No daylight in {len(dark)} mesh(es) ({', '.join(dark[:3])}{'…' if len(dark) > 3 else ''}), so the car looks flat "
                          "in the game: click Bake Light", None))
        elif "blur_light" in root and list(root["blur_light"]) != _state(shape):
            found.append(("INFO", "The car has changed since its light was baked: click Bake Light again", None))
        for obj in shape.meshes:
            name = _own_name(obj)
            if "blur_parts" not in obj and is_part_name(name) and not any(
                    animation.part_name(o).lower() == name.lower() or names.meaning(name) and names.meaning(animation.part_name(o)) == names.meaning(name)
                    for o in animation.part_objects(root)):
                found.append(("ERROR", f"{obj.name} is called like a part, but isn't one yet: click Add Missing Essential Empties", obj))
        for number, obj in taken.items():
            above, now = donor.elements[number].parent, _part_above(obj)
            if above in taken and now is not None and now is not taken[above] and names.meaning(donor.elements[number].name):
                found.append(("INFO", f"{animation.part_name(obj)} hangs on {animation.part_name(now)}, in the donor on "
                              f"{donor.elements[above].name}", obj))
        for obj in _empties(root):
            number = donor.find(_own_name(obj))
            if number in taken and taken[number] is not obj:
                found.append(("ERROR", f"{obj.name} and {taken[number].name} are the same part: only the second one counts", obj))
        for obj in shape.below.get(None, []):
            found.append(("INFO", f"{obj.name} hangs on no part of the car", obj))
    else:
        shape = Shape(context, root)
        if not any(names.meaning(animation.part_name(o)) == ("wheel", "frontleft") for o in animation.part_objects(root)):
            return found
    return found + _in_the_air(shape)


def _about_wheels(shape, taken, donor):
    boxes = {c: _tyre_box(shape, taken, donor, c) for c in CORNERS}
    lacking = [c for c in CORNERS if boxes[c] is None]
    if lacking:
        return [("ERROR", f"There is no mesh at the wheel(s) {', '.join(lacking)}: hang the tyres on e_Tyre_…, then click "
                 "Add Missing Essential Empties", None)]
    middle = {c: boxes[c][0].mean(0) for c in CORNERS}
    theirs = {c: boxes[c][1].mean(0) for c in CORNERS}
    long, usual = (abs(m["frontleft"][1] - m["backleft"][1]) for m in (middle, theirs))
    found = []
    if not 0.6 < long / max(usual, 1e-3) < 1.6:
        apart = f"The wheels are {long:.2f} m apart from front to back, those of the donor {usual:.2f} m"
        if not 0.2 < long / max(usual, 1e-3) < 5:
            return [("ERROR", apart + ": is the car in metres?", None)]
        found.append(("INFO", apart + ". If that is right, the data of the car needs these positions, too", None))
    if middle["frontleft"][0] > middle["frontright"][0]:
        return [("ERROR", "The left wheels are on the right: change their names, or mirror the car", None)]
    high = np.mean([middle[c][2] - theirs[c][2] for c in CORNERS])
    along = np.mean([middle[c][1] - theirs[c][1] for c in CORNERS])
    if abs(high) > 0.02 or abs(along) > 0.1 or middle["frontleft"][1] < middle["backleft"][1]:
        return [("ERROR", "The car has moved away from its own empty: click Add Missing Essential Empties", None)]
    return found


BODYWORK = {"bonnet", "boot", "door", "wing", "bumper", "mirror"}


def _in_the_air(shape):
    """Meshes that are far from everything they hang with, and near to another panel."""
    found, trees = [], {}
    kinds = {part: (names.meaning(animation.part_name(part)) or ("",))[0] for part in shape.below if part is not None}

    def distance(objects, points):
        key = tuple(o.name for o in objects)
        if key not in trees:
            trees[key] = shape.tree(objects)
        tree = trees[key]
        if tree is None:
            return math.inf
        return min(tree.find_nearest(Vector(p))[3] for p in points)

    for part, meshes in shape.below.items():
        if part is None or names.meaning(animation.part_name(part)) == ("mirror", "centre") or kinds[part] in ("wheel", "tyre", "alloyrim", "alloy", "alloyblur", "brakedisc", "brakecaliper"):
            continue
        above = _part_above(part)
        if kinds[part] not in BODYWORK and (above is None or kinds.get(above, (names.meaning(
                animation.part_name(above)) or ("",))[0]) not in BODYWORK):
            continue
        for obj in meshes:
            points = shape.points([obj])
            if not len(points):
                continue
            points = points[:: max(len(points) // 150, 1)]
            near = [o for o in meshes if o is not obj] + (shape.below.get(above, []) if kinds.get(above) in BODYWORK else [])
            if not near:
                continue
            gap = distance(near, points)
            if gap < LOOSE:
                continue
            others = [(distance(some, points), other) for other, some in shape.below.items()
                      if other is not None and other not in (part, above) and kinds[other] in BODYWORK]
            best = min(others, key=lambda pair: pair[0], default=(math.inf, None))
            text = f"{obj.name} hangs in the air: {gap * 100:.0f} cm from everything on {animation.part_name(part)}"
            if best[0] < SMALLEST_GAP:
                text += f". It touches {animation.part_name(best[1])}"
            elif len(near) < 2:         # of two that are apart, the other one can be the wrong one
                continue
            found.append(("INFO", text, obj))
    return found
