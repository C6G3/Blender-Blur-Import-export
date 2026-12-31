"""The wheels of a car of one's own, the way Blur has them.

A wheel of Blur is in two files. The car has the tyre, the brake and the ring inside the tyre (e_AlloyRim_...). What one looks at from
the side, spokes and lip, is in a file for itself, models/vehicles/wheels/<car>.model: m_Alloy, once for all four wheels, and
e_AlloyBlur, a flat picture of a turning wheel that takes its place at speed. In that file a rim is as large as in all the others
(its radius is 0.5 or 1), looks to +X, and turns around the zero point; numbers in the data of the car say how large it is and how far
out it sits.

make() cuts the rims of the user's car there, and builds that second file on the one of the donor.
"""

import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Matrix

from . import animation, donor as cars, exporter, importer, light, materials
from .blur import names

CORNERS = {"frontright": 1, "backright": 1, "frontleft": -1, "backleft": -1}       # which way is outwards
SPOKES = 0.70               # nearer to the axle than this share of the radius there are only spokes and cap
RING = 0.75                 # and the ring inside the tyre is no nearer than this
DISC = 0.6                  # so far from the inner side of the spokes to the lip is the zero point of the rim file, where the disc for speed is
LEVELS = (1.0, 0.5, 0.22, 0.1)      # how much of the triangles each level of detail has
WHOLE = "blur_whole_rim"    # the mesh of a rim before it was cut


def _rims(root):
    """{corner: meshes} of the rims that are the user's, also those that have nothing left in the car after a first cut."""
    found = {}
    drawn = cars.drawn_meshes(root)
    emptied = [o for o in root.children_recursive if WHOLE in o and o not in drawn]
    for obj in [*drawn, *emptied]:
        part = animation.part_of(obj.parent)
        kind = names.meaning(animation.part_name(part)) if part is not None else None
        if kind is not None and kind[0] in ("alloyrim", "alloy") and kind[1] in CORNERS and "blur_parts" not in obj:
            found.setdefault(kind[1], []).append(obj)
    return found


def _tyres(root):
    """{corner: (its box in the car)}"""
    back, found = cars._world(root).inverted_safe(), {}
    for obj in cars.drawn_meshes(root):
        part = animation.part_of(obj.parent)
        kind = names.meaning(animation.part_name(part)) if part is not None else None
        if kind is not None and kind[0] == "tyre" and kind[1] in CORNERS:
            matrix = np.array(back @ cars._world(obj))
            points = np.array([v.co for v in obj.data.vertices]) @ matrix[:3, :3].T + matrix[:3, 3]
            low, high = found.get(kind[1], (np.full(3, np.inf), np.full(3, -np.inf)))
            found[kind[1]] = np.minimum(low, points.min(0)), np.maximum(high, points.max(0))
    return found


class Rim:
    """One rim, seen from its hub: how far out and how far from the axle everything is."""

    def __init__(self, root, objects, middle, outwards):
        self.objects, self.middle, self.outwards = objects, middle, outwards
        self.back = cars._world(root).inverted_safe()
        self.meshes = [obj.get(WHOLE) or obj.data for obj in objects]
        self.points = [self._seen(obj, mesh) for obj, mesh in zip(objects, self.meshes)]
        everything = np.concatenate(self.points)
        self.radius = float(everything[:, 1].max())
        inner = everything[everything[:, 1] < SPOKES * self.radius]
        self.has_spokes = len(inner) > 2
        if self.has_spokes:
            self.begin = float(np.percentile(inner[:, 0], 2))       # the inner side of the spokes
            self.rings = [self._ring(mesh, points) for mesh, points in zip(self.meshes, self.points)]
            cut = np.concatenate([points[sorted({v for face in mesh.polygons if not ring[face.index] for v in face.vertices})]
                                  for mesh, points, ring in zip(self.meshes, self.points, self.rings) if not ring.all()])
            self.radius = float(cut[:, 1].max())                    # of what goes into the rim file
            self.end = float(cut[:, 0].max())                       # the lip
            self.zero = self.begin + DISC * (self.end - self.begin)

    def _seen(self, obj, mesh):
        matrix = np.array(self.back @ cars._world(obj))
        points = np.array([v.co for v in mesh.vertices]) @ matrix[:3, :3].T + matrix[:3, 3] - self.middle
        return np.stack([points[:, 0] * self.outwards, np.hypot(points[:, 1], points[:, 2])], axis=1)

    def _ring(self, mesh, points):
        """Which faces of a mesh are the ring inside the tyre: all far out from the axle, and beginning behind the spokes. A piece
        that hangs together is the ring as a whole, if all of it is far out and some of it is behind the spokes."""
        found = np.zeros(len(mesh.polygons), bool)
        behind = self.begin - 0.02 * self.radius
        pieces = _pieces(mesh)
        whole = {}
        for piece in np.unique(pieces):
            corners = points[pieces == piece]
            whole[piece] = corners[:, 1].min() > RING * self.radius and corners[:, 0].min() < behind
        for i, face in enumerate(mesh.polygons):
            corners = points[list(face.vertices)]
            found[i] = whole[pieces[face.vertices[0]]] or (corners[:, 1].min() > RING * self.radius and corners[:, 0].min() < behind)
        return found


def _pieces(mesh):
    """For each corner of a mesh the number of the piece that it belongs to. Corners at the same place hang together."""
    places = {}
    above = [places.setdefault(tuple(round(x, 5) for x in v.co), v.index) for v in mesh.vertices]

    def first(i):
        while above[i] != i:
            above[i] = above[above[i]]
            i = above[i]
        return i

    for face in mesh.polygons:
        one = first(face.vertices[0])
        for other in face.vertices[1:]:
            above[first(other)] = one
    return np.array([first(i) for i in range(len(above))])


def _without(mesh, gone, name):
    """A copy of a mesh without some of its faces."""
    copy = mesh.copy()
    copy.name = name
    bm = bmesh.new()
    bm.from_mesh(copy)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i in np.flatnonzero(gone)], context="FACES")
    bm.to_mesh(copy)
    bm.free()
    return copy


def _rim_model(context, path, name):
    """Imports the donor's rim file with all its levels. Returns (root, the empty m_Alloy, radius of its rims)."""
    before = set(bpy.data.objects)
    importer.import_model(context, path, all_lods=True)
    made = [o for o in bpy.data.objects if o not in before]
    root = next(o for o in made if "blur_model" in o)
    part = next((o for o in made if o.type == "EMPTY" and "blur_collision" not in o and animation.part_name(o).lower() == "m_alloy"), None)
    if part is None:
        for obj in made:
            bpy.data.objects.remove(obj)
        raise cars.DonorError(f"{os.path.basename(path)} isn't a rim file: choose the one of the donor, in models\\vehicles\\wheels")
    old = [o for o in made if o.type == "MESH" and o.parent is part and "blur_collision" not in o]
    radius = max(math.hypot(v.co.y, v.co.z) for o in old if not o.get("blur_lod") for v in o.data.vertices)
    for obj in old:
        bpy.data.objects.remove(obj)
    root.name = name
    root.users_collection[0].name = name
    return root, part, 1.0 if radius > 0.75 else 0.5


def make(context, coll, path):
    """Returns (lines that say what was done, the numbers for the data of the car)."""
    root = cars.root_in(coll)
    if root is None:
        raise cars.DonorError("Click Add Missing Essential Empties first")
    cars.refresh(context, root, align=True)
    rims, tyres = _rims(root), _tyres(root)
    if len(tyres) < 4:
        raise cars.DonorError("There isn't a tyre at each wheel: hang them on e_Tyre_FrontLeft and so on")
    if len(rims) < 4:
        raise cars.DonorError("Hang a rim on each of e_AlloyRim_FrontLeft, _FrontRight, _BackLeft and _BackRight first")
    seen = {}
    for corner, outwards in CORNERS.items():
        low, high = tyres[corner]
        seen[corner] = Rim(root, rims[corner], (low + high) / 2, outwards)
        if not seen[corner].has_spokes:
            raise cars.DonorError(f"The rim at {corner} has no spokes: it needs the whole rim, as one sees it on the car")

    # the second file, from the front right rim: that one looks to +X already
    name = f"{coll.name} Rims"
    for old in [o for o in bpy.data.objects if o.get("blur_rims_of") == root.name]:
        for obj in [*old.children_recursive, old]:
            bpy.data.objects.remove(obj)
    for old in [c for c in bpy.data.collections if c.name == name or c.name.startswith(name + " ")]:
        if not old.all_objects:
            bpy.data.collections.remove(old)
    rim_root, part, size = _rim_model(context, path, name)
    rim_root["blur_rims_of"] = root.name
    one = seen["frontright"]
    pieces = []
    to_file = Matrix.Scale(size / one.radius, 4) @ Matrix.Translation((-one.zero, 0, 0)) @ Matrix.Translation([-x for x in one.middle])
    for obj, whole, ring in zip(one.objects, one.meshes, one.rings):
        if ring.all():
            continue
        mesh = _without(whole, ring, "m_Alloy")
        mesh.transform(to_file @ one.back @ cars._world(obj))
        pieces.append(mesh)
    faces = 0
    place = rim_root.users_collection[0]
    for number, mesh in enumerate(pieces):
        first = None
        for level, share in enumerate(LEVELS):
            obj = bpy.data.objects.new(f"m_Alloy LOD{level}" if level else "m_Alloy mesh", mesh if level == 0 else first.data)
            (place if level == 0 else next((c for c in place.children if c.name.endswith(f"LOD{level}")), place)).objects.link(obj)
            obj.parent = part
            obj["blur_lod"] = level
            if level == 0:
                first = obj
                faces += len(mesh.polygons)
                context.view_layer.update()
                light.bake([obj], [obj], lambda o: o.matrix_world)
            else:
                thin = obj.modifiers.new("Thinner", "DECIMATE")
                thin.ratio = share
                scene_home = context.scene.collection
                scene_home.objects.link(obj)            # a hidden collection isn't worked out
                context.view_layer.update()
                made = bpy.data.meshes.new_from_object(obj.evaluated_get(context.evaluated_depsgraph_get()))
                scene_home.objects.unlink(obj)
                obj.modifiers.clear()
                obj.data = made

    # it is much larger than the rims of the car: it stands beside the car, where it hides nothing
    car = np.array([cars._world(o) @ v.co for o in cars.drawn_meshes(root) for v in o.data.vertices])
    rim_root.matrix_world = Matrix.Translation((car[:, 0].max() + 2 * size, car[:, 1].mean(), car[:, 2].min() + size)) @ rim_root.matrix_world

    # the car keeps the ring
    cut = 0
    for rim in seen.values():
        for obj, whole, ring in zip(rim.objects, rim.meshes, rim.rings):
            obj[WHOLE] = whole
            obj.data = _without(whole, ~ring, whole.name + " ring")
            cut += int(ring.sum())
    context.view_layer.update()
    numbers = _numbers(root, tyres, seen, size)
    said = [f"{name}: {faces} triangles and {len(LEVELS) - 1} levels of detail. The rings inside the tyres stay in the car"]
    if not cut:
        said.append("These rims have no ring inside the tyre: at speed one looks through them")
    return said, numbers, rim_root


def _hubs(root):
    """{corner: where the wheel turns, in the car}. (The tyre needn't be in the middle of that: many cars have it further in.)"""
    back, found = cars._world(root).inverted_safe(), {}
    for part in animation.part_objects(root):
        kind = names.meaning(animation.part_name(part))
        if kind is not None and kind[0] == "wheel" and kind[1] in CORNERS:
            found[kind[1]] = np.array((back @ cars._world(part)).translation)
    return found


def _numbers(root, tyres, seen, size):
    """What the data of the car has to say about these wheels: [(table, field, value)]. The game puts a hub at half the track and
    half the wheelbase, and the rim so far out from there."""
    middle = _hubs(root)
    found = []
    base = (middle["frontleft"][1] + middle["frontright"][1] - middle["backleft"][1] - middle["backright"][1]) / 2
    found.append(("handling", "wheelBase", base))
    for word, end in (("Front", "front"), ("Rear", "back")):
        found.append(("handling", f"trackWidth{word}", middle[end + "right"][0] - middle[end + "left"][0]))
    for word, end in (("frontTyres", "front"), ("rearTyres", "back")):
        low, high = tyres[end + "right"]
        found.append(("handling", f"{word}: radius", (high[2] - low[2]) / 2))
    for word, end in (("Front", "front"), ("Rear", "back")):
        found.append(("car", f"wheelScale{word}", seen[end + "right"].radius / size))
    lip = seen["frontright"].end - seen["frontright"].zero            # one rim is on all wheels: their lips are where they were
    for word, end in (("Front", "front"), ("Rear", "back")):
        rim = seen[end + "right"]
        out = rim.middle[0] + rim.end - lip * rim.radius / seen["frontright"].radius
        found.append(("car", f"wheelDepth{word}", out - middle[end + "right"][0]))
    return [(table, field, round(float(value), 4)) for table, field, value in found]


def uncut(root):
    """The rims whose spokes are still in the car, so that the game shows two rims in one wheel."""
    found = []
    tyres = _tyres(root)
    for corner, objects in _rims(root).items():
        if corner in tyres and not any(WHOLE in o for o in objects):
            low, high = tyres[corner]
            if Rim(root, objects, (low + high) / 2, CORNERS[corner]).has_spokes:
                found += objects
    return found
