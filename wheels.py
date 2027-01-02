"""The wheels of a car of one's own, the way Blur has them.

A wheel of Blur is in two files. The car has the tyre, the brake and the ring inside the tyre (e_AlloyRim_...). What one looks at from
the side, spokes and lip, is in a file for itself, models/vehicles/wheels/<car>.model: m_Alloy, once for all four wheels, and
e_AlloyBlur, a flat picture of a turning wheel that takes its place at speed. In that file a rim is as large as in all the others
(its radius is 0.5 or 1), looks to +X, and turns around the zero point; numbers in the data of the car say how large it is and how far
out it sits.

At speed the lip is gone with the spokes. So the ring in the car goes on to the edge of the tyre, in all cars of the game: it's the
bowl that the flat picture stands in. Where it ends sooner, one looks between the two into the open.

make() cuts the rims of the user's car there, joins the rings to the tyres, and builds that second file on the one of the donor.
"""

import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from . import animation, donor as cars, exporter, importer, light, materials
from .blur import names

CORNERS = {"frontright": 1, "backright": 1, "frontleft": -1, "backleft": -1}       # which way is outwards
SPOKES = 0.70               # nearer to the axle than this share of the radius there are only spokes and cap
RING = 0.75                 # and the ring inside the tyre is no nearer than this
DISC = 0.6                  # so far from the inner side of the spokes to the lip is the zero point of the rim file, where the disc for speed is
LEVELS = (1.0, 0.5, 0.22, 0.1)      # how much of the triangles each level of detail has
WHOLE = "blur_whole_rim"    # the mesh of a rim before it was cut
AROUND = 48                 # corners around the wheel of the piece that joins a ring to its tyre
BEHIND = 0.01               # so far behind the rim that piece stays, in shares of the radius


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


def _at_wheels(root, word):
    """{corner: the meshes that are drawn for this part of the wheel there}. word: "tyre" or "alloyrim"."""
    found = {}
    for obj in cars.drawn_meshes(root):
        part = animation.part_of(obj.parent)
        kind = names.meaning(animation.part_name(part)) if part is not None else None
        if kind is not None and kind[0] == word and kind[1] in CORNERS and len(obj.data.polygons):
            found.setdefault(kind[1], []).append(obj)
    return found


def _tyre_points(root):
    """{corner: all corners of its tyre, in the car}"""
    back, found = cars._world(root).inverted_safe(), {}
    for corner, objects in _at_wheels(root, "tyre").items():
        points = []
        for obj in objects:
            matrix = np.array(back @ cars._world(obj))
            points.append(np.array([v.co for v in obj.data.vertices]) @ matrix[:3, :3].T + matrix[:3, 3])
        found[corner] = np.concatenate(points)
    return found


def _tyres(root):
    """{corner: (its box in the car)}"""
    return {corner: (points.min(0), points.max(0)) for corner, points in _tyre_points(root).items()}


class Rim:
    """One rim, seen from its hub: how far out and how far from the axle everything is. as_it_is: what is in the car now, not the
    rim before it was cut."""

    def __init__(self, root, objects, middle, outwards, as_it_is=False):
        self.objects, self.middle, self.outwards = objects, middle, outwards
        self.back = cars._world(root).inverted_safe()
        self.meshes = [obj.data if as_it_is else obj.get(WHOLE) or obj.data for obj in objects]
        self.places = [self.seen(obj, mesh) for obj, mesh in zip(objects, self.meshes)]
        self.points = [np.stack([places[:, 0], np.hypot(places[:, 1], places[:, 2])], axis=1) for places in self.places]
        everything = np.concatenate(self.points)
        self.radius = float(everything[:, 1].max())
        inner = everything[everything[:, 1] < SPOKES * self.radius]
        self.has_spokes = len(inner) > 2 and not as_it_is
        if self.has_spokes:
            self.begin = float(np.percentile(inner[:, 0], 2))       # the inner side of the spokes
            self.rings = [self._ring(mesh, points) for mesh, points in zip(self.meshes, self.points)]
            cut = np.concatenate([points[sorted({v for face in mesh.polygons if not ring[face.index] for v in face.vertices})]
                                  for mesh, points, ring in zip(self.meshes, self.points, self.rings) if not ring.all()])
            self.radius = float(cut[:, 1].max())                    # of what goes into the rim file
            self.end = float(cut[:, 0].max())                       # the lip
            self.zero = self.begin + DISC * (self.end - self.begin)

    def from_hub(self, obj):
        """The matrix that brings a place as seen from the hub (outwards, forward, up) into the mesh of an object."""
        return (self.back @ cars._world(obj)).inverted_safe() @ Matrix.Translation([float(x) for x in self.middle]) @ Matrix.Diagonal((self.outwards, 1, 1, 1))

    def seen(self, obj, mesh):
        """The corners of a mesh as seen from the hub: (outwards, forward, up)."""
        if not len(mesh.vertices):
            return np.zeros((0, 3))
        matrix = np.array(self.back @ cars._world(obj))
        points = np.array([v.co for v in mesh.vertices]) @ matrix[:3, :3].T + matrix[:3, 3] - self.middle
        points[:, 0] *= self.outwards
        return points

    def faces(self, objects):
        """[(corners, faces)] of meshes at this wheel, as they are now and as seen from the hub."""
        found = []
        for obj in objects:
            places = self.seen(obj, obj.data)
            found.append((places, _faces(obj.data, self.from_hub(obj).inverted_safe(), places)))
        return found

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
    _take_out(copy, np.flatnonzero(gone))
    return copy


def _take_out(mesh, faces):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i in faces], context="FACES")
    bm.to_mesh(mesh)
    bm.free()


def _faces(mesh, to_hub, places):
    """The faces of a mesh as seen from the hub: [(number, corners, where its front looks)]. The corners go around the front the right
    way, also on a left wheel, which is seen mirrored."""
    turn, found = np.linalg.inv(np.array(to_hub)[:3, :3]).T, []
    for face in mesh.polygons:
        corners, front = list(face.vertices), turn @ np.array(face.normal)
        a, b, c = places[corners[:3]]
        if np.cross(b - a, c - a) @ front < 0:
            corners.reverse()
        found.append((face.index, corners, front / max(np.linalg.norm(front), 1e-9)))
    return found


def _looking_at_axle(places, faces):
    """Those of the faces whose front looks at the axle: the wall that the ring has inside."""
    found = []
    for face in faces:
        middle = places[face[1]].mean(0)
        if face[2][1:] @ middle[1:] < -0.3 * np.linalg.norm(middle[1:]):
            found.append(face)
    return found


def _tree(pieces):
    """(what rays can meet, [(number of the piece, number of its face)]). pieces: [(places, faces)]"""
    points, polygons, known = [], [], []
    for number, (places, faces) in enumerate(pieces):
        first = len(points)
        points.extend(map(tuple, places))
        for index, corners, _front in faces:
            polygons.append([first + v for v in corners])
            known.append((number, index))
    return (BVHTree.FromPolygons(points, polygons) if polygons else None), known


def _around():
    """Directions away from the axle, all around it. Not those of the corners: a ray that meets an edge between two faces can miss both."""
    return [Vector((0, math.cos(angle), math.sin(angle))) for angle in (np.arange(AROUND) + 0.37) * 2 * math.pi / AROUND]


def _met(tree, out, radius, from_outside=False):
    """What rays meet so far out on a wheel, in all directions from the axle: [(how far from the axle, which face) or None]. The
    rays go away from the axle, or from outside towards it."""
    found = []
    for way in _around():
        begin = way * 3 * radius if from_outside else Vector()
        place, _normal, face, _far = tree.ray_cast(begin + Vector((out, 0, 0)), -way if from_outside else way) if tree is not None else (None,) * 4
        found.append(None if place is None else (math.hypot(place.y, place.z), face))
    return found


def _sees_front(tree, begin, way):
    """Whether one sees a surface from there. The game draws fronts only: through a back one looks."""
    for _meeting in range(20):
        place, _normal, _face, _far = tree.ray_cast(begin, way)
        if place is None:
            return False
        if any(normal.dot(way) < 0 for _place, normal, _face, _far in tree.find_nearest_range(place, 2e-5)):
            return True                             # a front, perhaps with a back at the same place
        begin = place + way * 5e-5
    return False


def _is_open(wheel, edge):
    """Whether one can look past the ring into the tyre, from outside at the edge of the tyre. wheel: a tree of the two."""
    out, away = edge
    for flat in _around():
        for lean in (0.3, 0.8, 1.3):                # from nearly straight to nearly flat
            way = flat * math.sin(lean) - Vector((math.cos(lean), 0, 0))
            for share in (0.995, 0.97, 0.94):
                if not _sees_front(wheel, flat * share * away + Vector((out, 0, 0)) - way * away, way):
                    return True
    return False


def _edge(out, away):
    """Where a tyre ends on one of its sides: (how far out, how far from the axle)."""
    near = np.flatnonzero(out > 0)
    near = near[away[near] < away[near].min() * 1.03]
    corner = near[np.argmax(out[near])]
    return float(out[corner]), float(away[corner])


def _seam(tyre, ring, radius, rim=None):
    """The line along which a ring has to go on to its tyre, seen from the hub: ([(how far out, how far from the axle)] from the edge
    of the tyre inwards, (the piece of the ring and the face of it where the line arrives)). No line: there is no gap. tyre and
    ring: [(places, faces)], rim: a tree of what is in the rim file, if that is known. It hides the piece while it is there."""
    corners = np.concatenate([places for places, _faces_there in tyre])
    away = np.hypot(corners[:, 1], corners[:, 2])
    begin, inner = _edge(corners[:, 0], away), _edge(-corners[:, 0], away)
    if not _is_open(_tree(tyre + ring)[0], begin):
        return [], None
    wall, known = _tree([(places, _looking_at_axle(places, faces)) for places, faces in ring])
    step = BEHIND * radius
    end, face = (-inner[0], inner[1]), None         # a rim without a ring gets a whole one, as far as the other edge of the tyre
    for out in np.arange(begin[0] - step / 10, -inner[0], -step):
        met = _met(wall, out, radius)
        if all(met):
            away_there, number = min(met)
            end, face = (float(out), away_there), known[number]
            break
    # its corners aren't where those of the tyre are: it begins a little behind the tyre, so that no hair's breadth stays open between them
    line = [(begin[0], begin[1] / math.cos(math.pi / AROUND) * 1.001)]
    if rim is None:                                 # as far from the axle as it can be: there, each rim hides it
        return line + [(end[0] + step, line[0][1])] * (end[0] + 2 * step < begin[0]) + [end], face
    for out in np.arange(begin[0] - step, end[0] + step / 2, -step):
        far = max((hit[0] for hit in _met(rim, out, radius, from_outside=True) if hit), default=None)
        if far is not None:
            line.append((float(out), far + step))
    line.append(end)
    tight = []                                      # like a rubber band around all of these: nothing of the rim comes through it
    for place in line:
        while len(tight) > 1:
            (out_a, away_a), (out_b, away_b) = tight[-2:]
            if away_b > away_a + (place[1] - away_a) * (out_b - out_a) / ((place[0] - out_a) or -1e-9):
                break
            tight.pop()
        tight.append(place)
    return tight, face


def _join(mesh, line, from_hub, like):
    """Turns a line once around the axle and adds that surface to a mesh. It looks like the face `like` of the mesh: the same material,
    the same spot of the texture, the same light."""
    old = np.empty(len(mesh.loops) * 3, np.float32)
    mesh.corner_normals.foreach_get("vector", old)
    turn = np.array(from_hub.to_3x3().inverted_safe().transposed())
    fronts = []
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.faces.ensure_lookup_table()
    layers = bm.loops.layers
    pattern = bm.faces[like]
    lent = pattern.loops[0]
    angles = np.arange(AROUND) * 2 * math.pi / AROUND
    circles = []
    for out, away in line:
        circles.append([bm.verts.new(from_hub @ Vector((out, away * math.cos(angle), away * math.sin(angle))), lent.vert) for angle in angles])
    for number, (one, other) in enumerate(zip(circles[:-1], circles[1:])):
        along = np.array(line[number + 1]) - np.array(line[number])
        along /= np.linalg.norm(along)
        for here in range(AROUND):
            after = (here + 1) % AROUND
            corners = [(one[here], here, 0), (one[after], after, 0), (other[after], after, 1), (other[here], here, 1)]
            front = {at: turn @ np.array((-along[1], along[0] * math.cos(angles[at]), along[0] * math.sin(angles[at]))) for at in (here, after)}
            a, b, c = (np.array(corner.co) for corner, _at, _end in corners[:3])
            if np.cross(b - a, c - a) @ (front[here] + front[after]) < 0:
                corners.reverse()
            face = bm.faces.new([corner for corner, _at, _end in corners], pattern)
            face.smooth = True
            for loop, (_corner, at, end) in zip(face.loops, corners):
                for layer in (*layers.color.values(), *layers.float_color.values()):
                    loop[layer] = lent[layer]
                for layer in layers.uv.values():                # a very small piece of the texture, but not a point: that has no direction
                    loop[layer].uv = lent[layer].uv + Vector((0.002 * (at == after), 0.002 * end))
                fronts.append(front[at] / np.linalg.norm(front[at]))
    bm.to_mesh(mesh)
    bm.free()
    if mesh.has_custom_normals:
        mesh.normals_split_custom_set(np.concatenate([old.reshape(-1, 3), np.array(fronts, np.float32)]))
    mesh.update()


def _keep_ring(rim, tyre):
    """Cuts one rim of the car: the ring stays, joined to the tyre (its meshes). Returns (faces that stayed, whether it had to be joined)."""
    file_part = []
    for obj, whole, ring, places in zip(rim.objects, rim.meshes, rim.rings, rim.places):
        obj[WHOLE] = whole
        obj.data = _without(whole, ~ring, whole.name + " ring")
        file_part.append((places, [face for face in _faces(whole, rim.from_hub(obj).inverted_safe(), places) if not ring[face[0]]]))
    line, where = _seam(rim.faces(tyre), rim.faces(rim.objects), rim.radius, _tree(file_part)[0])
    count = sum(int(ring.sum()) for ring in rim.rings)
    if not line:
        return count, False
    if where is not None:
        number, like = where
        _join(rim.objects[number].data, line, rim.from_hub(rim.objects[number]), like)
        return count, True
    # no ring that could lend its looks: the piece gets those of the rim, where that is furthest from the axle
    _far, number, like = max((float(np.hypot(places[corners, 1], places[corners, 2]).min()), number, index)
                             for number, (places, faces) in enumerate(file_part) for index, corners, _front in faces)
    obj, whole = rim.objects[number], rim.meshes[number]
    gone = np.ones(len(whole.polygons), bool)
    gone[like] = False
    gone[rim.rings[number]] = False
    obj.data = _without(whole, gone, whole.name + " ring")
    like = int((~gone[:like]).sum())
    _join(obj.data, line, rim.from_hub(obj), like)
    _take_out(obj.data, [like])
    return count, True


def close(root):
    """Joins the rings of a car whose wheels are divided already to their tyres. Returns lines that say what was done."""
    tyres, boxes, joined = _at_wheels(root, "tyre"), _tyres(root), 0
    rings = {corner: objects for corner, objects in _at_wheels(root, "alloyrim").items() if corner in tyres}
    if not rings:
        raise cars.DonorError("There is no tyre with a ring in it: this needs parts such as e_Tyre_FrontLeft and e_AlloyRim_FrontLeft")
    for corner, objects in rings.items():
        rim = Rim(root, objects, sum(boxes[corner]) / 2, CORNERS[corner], as_it_is=True)
        line, where = _seam(rim.faces(tyres[corner]), rim.faces(objects), rim.radius)
        if line:
            number, like = where or (0, 0)
            if objects[number].data.users > 1:
                objects[number].data = objects[number].data.copy()
            _join(objects[number].data, line, rim.from_hub(objects[number]), like)
            joined += 1
    if not joined:
        return ["There is no gap: the rings go to the edge of their tyres already"]
    return [f"{joined} of {len(rings)} rings go on to the edge of their tyres now"]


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
    meshes = _at_wheels(root, "tyre")
    kept = [_keep_ring(rim, meshes[corner]) for corner, rim in seen.items()]
    context.view_layer.update()
    numbers = _numbers(root, tyres, seen, size)
    said = [f"{name}: {faces} triangles and {len(LEVELS) - 1} levels of detail. The rings inside the tyres stay in the car"]
    if not any(faces_of_ring for faces_of_ring, _joined in kept):
        said.append("These rims had no ring inside the tyre: each wheel has one now, or one would look through it at speed")
    elif any(joined for _faces, joined in kept):
        said.append("The rings go on to the edge of the tyres now, or one would look between the two at speed")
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
