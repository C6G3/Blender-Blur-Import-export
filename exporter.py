"""Writes an imported Blur model back with the edits made in Blender.

The model's own file is the starting point (its path is on the root empty,
"blur_model"): every mesh made by the importer names the part behind each of
its material slots ("blur_parts"), so the faces of a slot become that part's
new geometry. What Blender holds is what gets written: a part whose mesh was
deleted, or whose slot has no faces left, stops being drawn (the importer
records what it made, "blur_imported", so deleted is told apart from never
imported: parts that weren't imported keep their old geometry). A mesh moved
under another element's empty moves its parts to that element.

Per vertex the exporter writes position, normal, both UV sets and colour,
in the part's own vertex format. Anything else a vertex carries (damage
offsets on cars, bone slots and weights on characters) comes from the vertex
it was imported from (the "blur_vertex" attribute) while it stays in place,
else from the nearest vertex the part had before. Vertices left in place also
keep their exact normal while the mesh still has the imported (custom)
normals; after Clear Custom Split Normals, Blender's own normals are written.

Detail levels: a part's level n comes from the "LOD<n>" mesh if it was
imported, else from the next more detailed level that is there (so editing
only the LOD0 mesh draws the edit at every distance). Levels the part didn't
use stay unused. Parts that draw exactly as before keep their bytes. An added
part has a level n of its own when the "LOD<n>" mesh of that element has a slot
with the same material; without any, it is drawn in full at every distance.

Placement: meshes are measured against where the file places their element
("blur_matrix" on the element empties), so moving, turning or scaling a part
or its empty moves the part's vertices. Animated parts are taken where the file
has them: their movement is written by animation.py.

Materials: for each part, the material in its slot (most detailed level) must
use the part's own effect (another effect makes it a new part, and an effect of
the game's cars that this one lacks is added to it: parts.with_effect); its number
inputs and texture slots are written into the part's material values. Parts
that shared material values but have different materials now get their own. A texture slot can take any image the model
holds, or a new picture: a .dds is stored as it is, other pictures are
compressed to DXT1/DXT5 with mipmaps, and added to the model's texture table.

Collision: convex hulls edited, moved or deleted in Blender and moved bodies
are written into the Coll chunk ("blur_shape" on each collision object says
which shape it is); other collision edits are listed as not written. A body hangs
on its part, so what moves the part moves both.
"""

import dataclasses
import copy
import re
import struct

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, kdtree

from . import animation, importer, light, materials
from .blur import chunks, collision, dds, parts, scene, textures, tree
from .blur import model as blurmodel
from .blur import names as part_names
from .importer import model_root
from .importer import world as _world


class ExportError(Exception):
    pass


def _model_objects(root):
    """The model's objects: everything under the root empty, and objects of the model's
    collections that came from it (a mesh whose element empty was deleted stays in, and a
    part that hangs on an object of the user's own)."""
    out = list(root.children_recursive)
    seen = set(out)
    for coll in root.users_collection:
        for obj in coll.all_objects:
            if obj not in seen and obj is not root and ("blur_parts" in obj or "blur_shape" in obj
                                                        or "blur_element" in obj and model_root(obj) is None):
                out.append(obj)
                seen.add(obj)
    return [obj for obj in out if "blur_unused" not in obj]     # (another car's shapes, in a car that is built on a donor)


def _parent_element(obj, root):
    """The element of the nearest element empty above `obj`, or None (under the root itself,
    or outside the model)."""
    o = obj.parent
    while o is not None and o is not root:
        if is_part(o):
            return number_of(o)
        o = o.parent
    return None


# While a model is exported whose list of parts changes: the new number of each part, {number in the file: new one}, and
# those of the parts added in Blender, {name of the empty: number}
_numbers, _new_numbers = {}, {}


def is_part(obj):
    """Whether an object is an empty that stands for a part of the model: one of the file's, or an added one."""
    return obj.type == "EMPTY" and ("blur_element" in obj or "blur_new" in obj) and "blur_collision" not in obj


def number_of(obj):
    """The number of an object's part in the list that is being written, or -1."""
    if "blur_new" in obj:
        return _new_numbers.get(obj.name, -1)
    number = int(obj.get("blur_element", -1))
    return _numbers.get(number, number)


def _file_place(m):
    """(rotation as three rows, position) in Blur's axes of a placement in Blender, without its scale."""
    m = importer.SWAP @ m @ importer.SWAP
    location, turn, _scale = m.decompose()
    r = turn.to_matrix()
    return [[r[j][i] for j in range(3)] for i in range(3)], tuple(location)


def _changed_tree(data, root, objects, resting, notes):
    """The file with the list of parts as it is in Blender: added, renamed, hung elsewhere, with another zero point.
    Remembers their new numbers for number_of(). Returns (data, what was done)."""
    _numbers.clear()
    _new_numbers.clear()
    elements = blurmodel.read_elements(data, chunks.parse(data))
    empties = sorted((o for o in objects if is_part(o)), key=lambda o: (o.get("blur_element", 1 << 30), o.name))
    names, parents, places, added, carried = {}, {}, {}, {}, set()

    def above(obj):
        """The part that this one hangs on in Blender: its empty, or the root, or None (torn off, or on an object of the
        user's own that hangs on no part)."""
        o = obj.parent
        while o is not None and o is not root and not is_part(o):
            o = o.parent
        return None if o is root and obj.parent is not root else o

    for obj in empties:
        if "blur_new" in obj:
            name = animation.part_name(obj)
            rotation, position = _file_place(_world(root).inverted_safe() @ _world(obj, resting))
            added[obj] = tree.New(name, None, rotation, position)
            continue
        n = int(obj["blur_element"])
        if not 0 <= n < len(elements) or n in names or n in parents or n in places:
            continue
        e = elements[n]
        if str(obj.get("blur_name", e.name)) not in ("", e.name):
            names[n] = str(obj["blur_name"])
        if "blur_matrix" in obj:
            _turn, position = _file_place(_matrix(obj["blur_matrix"]))
            if max(abs(a - b) for a, b in zip(position, e.position)) > 1e-5:
                places[n] = position
                if "blur_carried" in obj:           # another car's wheel: what is solid of it stands where it turns
                    carried.add(n)
        over = above(obj)
        if "blur_parent" in obj and over is not None:
            now = over if "blur_new" in over else -1 if over is root else int(over["blur_element"])
            if now != e.parent and now != n:
                parents[n] = None if now == -1 else now
    for obj, new in added.items():
        over = above(obj)
        new.parent = added[over] if over in added else None if over in (None, root) else int(over["blur_element"])
    parents = {n: added.get(p, p) for n, p in parents.items()}
    if "blur_donor" in root:
        # lamps that this car doesn't have: a lamp without a mesh would still glow and draw its trail of light
        there = {int(o["blur_element"]) for o in empties if "blur_element" in o}
        for n, e in enumerate(elements):
            what = part_names.meaning(e.name)
            if n not in there and what is not None and what[0].endswith("light"):
                names[n] = f"unused_{n}"
    if not (names or parents or places or added):
        return data, ""
    try:
        data, numbers, made = tree.restructure(data, list(added.values()), names, parents, places, carried)
    except tree.TreeError as e:
        raise ExportError(f"the list of parts can't be changed that way: {e}") from e
    _numbers.update(numbers)
    _new_numbers.update({obj.name: made[new] for obj, new in added.items()})
    said = [(len(added), "part(s) added to the list"), (len(names), "renamed"), (len(parents), "hang elsewhere"),
            (len(places), "with another pivot")]
    return data, ", ".join(f"{n} {what}" for n, what in said if n)


def element_of(obj, root):
    """The Blur element an object belongs to: its own "blur_element", else the nearest parent
    element empty's, else 0 (DefaultElement)."""
    if obj.get("blur_element", -1) >= 0:
        return number_of(obj)
    o = obj.parent
    while o is not None and o is not root:
        if is_part(o):
            return number_of(o)
        o = o.parent
    return 0


def _matrix(values):
    m = list(values)
    return Matrix([m[i:i + 4] for i in range(0, 16, 4)])


def _element_space(obj, root, empties, element=None, placed=None, resting=None):
    """Matrix from the object's local space into its Blur element's space, as the file places
    that element: moving or turning an element's empty in Blender moves its part. `placed`:
    element -> the file's placement, for elements whose empty was deleted."""
    element = number_of(obj) if element is None else element
    empty = empties.get(element)
    if empty is not None and "blur_new" in empty and placed:
        ref = _world(root) @ placed[element]
    elif empty is not None and "blur_matrix" in empty:
        ref = _world(root) @ _matrix(empty["blur_matrix"])
    elif empty is None and placed and element in placed:
        ref = _world(root) @ placed[element]
    else:
        ref = _world(empty if empty is not None else root, resting)
    return ref.inverted_safe() @ _world(obj, resting)


def _nearest(points, targets):
    """For each target point, the number of the nearest of `points` (or 0 if there are none)."""
    if not len(points):
        return np.zeros(len(targets), np.int64)
    tree = kdtree.KDTree(len(points))
    for i, p in enumerate(points):
        tree.insert(p, i)
    tree.balance()
    out = np.empty(len(targets), np.int64)
    cache = {}
    for i, t in enumerate(map(tuple, targets)):
        hit = cache.get(t)
        if hit is None:
            hit = cache[t] = tree.find(t)[1]
        out[i] = hit
    return out


def _unique_rows(rows):
    """(distinct rows in first-seen order, number of each input row among them)."""
    view = np.ascontiguousarray(rows).view(np.dtype((np.void, rows.shape[1])))[:, 0]
    _, first, inverse = np.unique(view, return_index=True, return_inverse=True)
    order = np.argsort(first)
    rank = np.empty_like(order)
    rank[order] = np.arange(len(order))
    return rows[first[order]], rank[inverse.ravel()]


class _Mesh:
    """An object's evaluated mesh as numpy arrays (per triangle corner)."""

    def __init__(self, obj, depsgraph, to_element):
        ev = obj.evaluated_get(depsgraph)
        me = ev.to_mesh()
        try:
            me.calc_loop_triangles()
            nt, nl, nv = len(me.loop_triangles), len(me.loops), len(me.vertices)
            self.tri_loops = np.empty(nt * 3, np.int32)
            me.loop_triangles.foreach_get("loops", self.tri_loops)
            self.tri_loops = self.tri_loops.reshape(nt, 3)
            self.tri_mat = np.empty(nt, np.int32)
            me.loop_triangles.foreach_get("material_index", self.tri_mat)
            loop_vert = np.empty(nl, np.int32)
            me.loops.foreach_get("vertex_index", loop_vert)
            co = np.empty(nv * 3, np.float32)
            me.vertices.foreach_get("co", co)
            co = co.reshape(nv, 3)
            normals = np.empty(nl * 3, np.float32)
            me.corner_normals.foreach_get("vector", normals)
            normals = normals.reshape(nl, 3)
            m = np.array(to_element, np.float64)
            lin = m[:3, :3]
            pos = co[loop_vert] @ lin.T + m[:3, 3]
            nrm = normals @ np.linalg.inv(lin)          # (M^-1)^T applied to row vectors
            length = np.linalg.norm(nrm, axis=1, keepdims=True)
            nrm = nrm / np.where(length > 0, length, 1.0)
            self.pos = pos[:, [0, 2, 1]].astype(np.float32)        # Blender z-up -> Blur y-up
            self.nrm = nrm[:, [0, 2, 1]].astype(np.float32)
            def read_uv(layer):
                uv = np.empty(nl * 2, np.float32)
                layer.data.foreach_get("uv", uv)
                uv = uv.reshape(nl, 2)
                uv[:, 1] = 1.0 - uv[:, 1]
                return uv

            # sets 1 and 2: the first two maps that aren't a "second pair" map (by name)
            second_names = set(importer.SECOND_UV.values())
            self.uvs = [read_uv(layer) for layer in me.uv_layers if layer.name not in second_names][:2]
            self.second_uvs = {i: read_uv(me.uv_layers[name]) for i, name in importer.SECOND_UV.items()
                               if name in me.uv_layers}
            self.custom_normals = me.has_custom_normals
            self.vertex_id = None
            attr = me.attributes.get(importer.VERTEX_ID)
            if attr is not None and attr.domain == "POINT" and attr.data_type == "INT":
                ids = np.empty(nv, np.int32)
                attr.data.foreach_get("value", ids)
                self.vertex_id = ids[loop_vert]
            self.groups, self.weights = [g.name for g in obj.vertex_groups], None
            if self.groups:
                held = np.zeros((nv, len(self.groups)), np.float32)
                for vertex in me.vertices:
                    for g in vertex.groups:
                        if g.group < len(self.groups):
                            held[vertex.index, g.group] = g.weight
                self.weights = held[loop_vert]
            self.color = None
            attr = me.color_attributes.get("Color") or me.color_attributes.active_color
            self.has_light = me.color_attributes.get("Color") is not None
            if attr is not None and attr.domain in ("POINT", "CORNER"):
                c = np.empty(len(attr.data) * 4, np.float32)
                attr.data.foreach_get("color", c)
                c = c.reshape(-1, 4)
                self.color = (c[loop_vert] if attr.domain == "POINT" else c)[:, [2, 1, 0, 3]]   # B, G, R, A
        finally:
            ev.to_mesh_clear()


def _encode_where(rows, where, e, values):
    """parts.encode() on the rows picked by the boolean array `where`."""
    if where.all():
        parts.encode(rows, e, values)
    elif where.any():
        sub = rows[where]
        parts.encode(sub, e, values[where])
        rows[where] = sub
    if e.usage == parts.POSITION and e.type == parts.HALF4:
        rows[where, e.offset + 6:e.offset + 8] = 0           # w is 0 in every model


def _encode_bones(sd, part, mesh, corners, rows, els, name):
    """Writes the vertex groups of a person into the corners, where they say something else than what is there."""
    numbers, weights = parts.find(els, parts.TEXCOORD, 3), parts.find(els, parts.TEXCOORD, 4)
    if mesh.weights is None or numbers is None or weights is None or numbers.type != parts.UBYTE4 or not parts.bones(part):
        return
    want = mesh.weights[corners]
    used = [g for i, g in enumerate(mesh.groups) if want[:, i].max(initial=0) > 1e-3]
    unknown = parts.add_bones(part, [g for g in used if g not in parts.bones(part)])
    known = parts.bones(part)
    columns = np.zeros((len(rows), len(known)), np.float32)
    for i, g in enumerate(mesh.groups):
        if g in known:
            columns[:, known.index(g)] += want[:, i]
    if unknown and not columns.any():
        return
    rows_there = np.arange(len(rows))
    have = np.zeros_like(columns)
    for k in range(4):
        number = np.minimum(rows[:, numbers.offset + k], len(known) - 1)
        have[rows_there, number] += rows[:, weights.offset + k] / 255
    total = columns.sum(1, keepdims=True)
    columns = np.where(total > 1e-4, columns / np.maximum(total, 1e-4), have)      # in no group at all: as it was
    changed = np.abs(columns - have).max(1) > 1.5 / 255
    if not changed.any():
        return
    best = np.argsort(-columns, axis=1, kind="stable")[:, :4]
    if best.shape[1] < 4:
        best = np.pad(best, ((0, 0), (0, 4 - best.shape[1])))
        share = np.take_along_axis(columns, best, 1)
        share[:, columns.shape[1]:] = 0
    else:
        share = np.take_along_axis(columns, best, 1)
    whole = np.floor(share / share.sum(1, keepdims=True) * 255 + 1e-3).astype(np.int32)
    whole[:, 0] += 255 - whole.sum(1)                   # together they are always 255, the largest first
    best = np.where(whole > 0, best, 0)
    rows[changed, numbers.offset:numbers.offset + 4] = best[changed].astype(np.uint8)
    rows[changed, weights.offset:weights.offset + 4] = whole[changed].astype(np.uint8)


def _encode_slot(sd, part, mesh, slot, name, own=True):
    """(vertex rows, triangles) of the faces in `slot` of `mesh`, in the part's vertex format.
    `own`: the faces belong to `part` (vertices it had keep their data); else `part` is only
    the template of a new part (its vertices lend what Blender doesn't hold)."""
    sel = mesh.tri_mat == slot
    corners = mesh.tri_loops[sel].ravel()
    vb = parts.vertex_buffer(sd.scene, part.vb)
    stride = vb["stride"]
    if not len(corners):
        return np.zeros((0, stride), np.uint8), None
    els = sd.layout(part)
    old = part.vertices if part.vertices is not None else sd.rows(part.vb)[part.base:part.base + part.span]
    pos_el = parts.find(els, parts.POSITION)
    pos = mesh.pos[corners]
    if pos_el is None:
        raise ExportError(f"{name}: the part's vertices have no position")
    old_pos = parts.decode(old, pos_el, 3) if len(old) else np.zeros((0, 3), np.float32)
    # The vertex each corner was imported from, while it hasn't moved
    kept = np.zeros(len(corners), bool)
    source = np.zeros(len(corners), np.int64)
    if own and mesh.vertex_id is not None and len(old):
        vid = mesh.vertex_id[corners].astype(np.int64)
        ok = (vid >= 0) & (vid < len(old))
        source[ok] = vid[ok]
        kept = ok & (np.abs(old_pos[source] - pos).max(axis=1) < 1e-5)
    if len(old):
        moved = ~kept
        if moved.any():
            source[moved] = _nearest(old_pos, pos[moved])
        rows = old[source].copy()
    else:
        rows = np.zeros((len(corners), stride), np.uint8)
    _encode_where(rows, ~kept, pos_el, pos)                 # unmoved vertices keep their exact bytes
    e = parts.find(els, parts.NORMAL)
    if e is not None:
        # Blender has no normal for a zero-area triangle's corners: those keep the old vertex's
        t = pos.reshape(-1, 3, 3)
        area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
        flat = np.repeat(area < 1e-7, 3)
        keep = flat | (kept if mesh.custom_normals else np.zeros_like(kept))
        _encode_where(rows, ~keep if len(old) else np.ones_like(keep), e, mesh.nrm[corners])
    pairs = {i: uv[corners] for i, uv in enumerate(mesh.uvs)}
    second = dict(mesh.second_uvs)
    if not own and 0 in pairs:
        # a new part: what the mesh doesn't say would be the place on the picture of the part it is made like
        for i in (1, 3):                    # (3: where the glowing picture of an animated neon lies)
            if i not in pairs or not np.ptp(pairs[i], axis=0).any():
                pairs[i] = pairs[0]
        # the second pairs: a lamp's other pictures, where the dents and cracks of paint and glass go, a second layer
        if _part_effect(part).lower().startswith(("veh_light", "veh_paint", "veh_glass", "mesheffect", "default", "scroll")):
            for i in (0, 1):
                if i not in second or not np.ptp(second[i][corners], axis=0).any():
                    second[i] = mesh.uvs[0]
    for i, uv in pairs.items():
        e = parts.find(els, parts.TEXCOORD, i)
        if e is not None and e.type in (parts.HALF2, parts.HALF4, parts.FLOAT3, parts.FLOAT4):
            parts.encode(rows, e, uv)
    for i, uv in second.items():                    # 3rd/4th numbers ("UV On / Dents"...)
        e = parts.find(els, parts.TEXCOORD, i)
        if e is not None and e.type in (parts.HALF4, parts.FLOAT4):
            values = parts.decode(rows, e, 4)
            # only where moved: unused or odd values (NaN) keep their exact bytes
            moved = np.abs(values[:, 2:4] - uv[corners]).max(axis=1) > 1e-5
            values[:, 2:4] = uv[corners]
            _encode_where(rows, moved, e, values)
    e = parts.find(els, parts.COLOR)
    if e is not None and not own and not mesh.has_light and _part_effect(part).lower().startswith("veh_"):
        # a car's daylight: what another program keeps in its vertex colours isn't that
        parts.encode(rows, e, np.tile(np.array(light.NEUTRAL, np.float32)[[2, 1, 0, 3]], (len(rows), 1)))
    elif e is not None and mesh.color is not None:
        colour = mesh.color[corners]
        # Blender's byte colours round: within 1.5/255 of the old colour keeps the old bytes
        repainted = np.abs(colour - parts.decode(rows, e, 4)).max(axis=1) > 1.5 / 255
        _encode_where(rows, repainted, e, colour)
    _encode_bones(sd, part, mesh, corners, rows, els, name)
    if part.group:
        parts.write_tangents(rows, els, np.arange(len(rows)).reshape(-1, 3)[:, [0, 2, 1]], part.group)
    verts, numbers = _unique_rows(rows)
    if len(verts) > 0xFFFF:
        raise ExportError(f"{name}: {len(verts)} vertices in one part, at most 65535 fit — split it")
    return verts, numbers.reshape(-1, 3)[:, [0, 2, 1]]   # back to Blur's corner order (axes mirrored)




def _signature(rows, tris):
    """One level's triangles as a sorted list of their corners' bytes (each triangle rotated
    to start at its smallest corner, so the winding counts)."""
    if tris is None or not len(tris):
        return []
    out = []
    for a, b, c in np.asarray(tris).tolist():
        t = (rows[a].tobytes(), rows[b].tobytes(), rows[c].tobytes())
        out.append(min(t, t[1:] + t[:1], t[2:] + t[:2]))
    return sorted(out)


def _unchanged(sd, part, vertices, have):
    """True if the levels in Blender (`have`: level -> triangles) draw the part exactly as the
    file does. Levels that weren't imported then keep the file's own too."""
    old = sd.rows(part.vb)[part.base:part.base + part.span]
    for level, tris in have.items():
        if level < len(part.lods) and                 _signature(vertices, tris) != _signature(old, sd.triangles(part, level)):
            return False
    return True


def _imported(root, sd, objects):
    """{part key: detail levels} the importer made meshes for."""
    out = {}
    if "blur_imported" in root:
        for item in str(root["blur_imported"]).split(";"):
            if ":" in item:
                lod, key = item.split(":", 1)
                out.setdefault(key, set()).add(int(lod))
        return out
    # imported before that was recorded: what the importer makes for the levels found
    meshes = [o for o in objects if o.type == "MESH" and "blur_parts" in o]
    levels = {int(o.get("blur_lod", 0)) for o in meshes if not o.get("blur_shadow")}
    shadow_levels = {int(o.get("blur_lod", 0)) for o in meshes if o.get("blur_shadow")}
    for p in sd.parts:
        if p.vb is None:
            continue
        for lod in (shadow_levels if parts.is_shadow(sd.layout(p)) else levels):
            if lod < len(p.lods) and len(sd.triangles(p, lod)):
                out.setdefault(p.key, set()).add(lod)
    return out


# notes that only say what was done, with nothing to put right
NEWS = (": added to the model as ", ": drawn with ")
# notes that tell of something that isn't in the file as it is in Blender
LOST = ("left out", "can't be added", "nothing can be added", ", kept", "written", "keeps ", "stays where it was", "doesn't have")


def _short(effect):
    return effect.rsplit(".", 1)[0]


def _part_effect(part):
    return parts.effect(part)


def effects_of(path):
    """The effects that the parts of a .model file are drawn with."""
    with open(path, "rb") as fh:
        return parts.effects_in(importer.SceneData(fh.read()).scene)


def export_model(context, root, source, out_path):
    """Writes `source` with the edits under `root` to `out_path`; returns (summary, notes)."""
    with animation.at_beginning(context, root) as resting:
        return _export_model(context, root, source, out_path, resting)


def _export_model(context, root, source, out_path, resting):
    with open(source, "rb") as fh:
        data = fh.read()
    objects = _model_objects(root)
    notes = []
    data, tree_summary = _changed_tree(data, root, objects, resting, notes)
    sd = importer.SceneData(data)
    by_key = {p.key: p for p in sd.parts}
    empties = {number_of(o): o for o in objects if is_part(o)}
    placed = {i: importer.element_matrix(e)
              for i, e in enumerate(blurmodel.read_elements(data, chunks.parse(data)))}
    for obj in objects:
        if obj.type == "MESH" and obj.mode == "EDIT":
            obj.update_from_editmode()          # edits still in Edit Mode
    depsgraph = context.evaluated_depsgraph_get()
    available = parts.effects_in(sd.scene)

    pieces = {}            # key -> lod -> [(rows, triangles or None)]
    slot_material = {}     # key -> (material, where, level) from the most detailed level seen
    names = {}             # key -> object name, for the report
    new_parts = {}         # (element, effect, material name) -> [template, material, where, {lod: [(rows, tris)]}]
    removed = set()        # parts drawn with another effect or on another element now (their
                           # faces become a new part), and parts deleted in Blender
    as_before = {}         # new part -> the part it was, when only its effect is another one now
    switched = {}          # key -> what a part with another effect now is made like, or None when it can't be
    present = {}           # key -> detail levels with a mesh in Blender
    lacking = []           # effects that can't be added, with nothing like them in the model
    templates = {}         # (part, effect) -> that part with that effect, see added_effect()
    there = {e.lower() for e in available}
    added = []             # effects that the model didn't have

    def drawn_at(element):
        """The parts that are drawn at an element, those that show from everywhere first."""
        def shown(p):
            bounds = p.rl["bounds_a"]["items"]
            return bounds[p.number]["box"][6:8] if p.number < len(bounds) else [0, 0]
        there = [p for p in sd.parts if p.kind == "static" and p.element == element and not parts.is_shadow(sd.layout(p))]
        return sorted(there, key=lambda p: (max(shown(p)[0], 0), -shown(p)[1], p.number))

    def template_for(mat, element, name, otherwise="it is left out", like=None):
        """The part that a new one with this material is made like; None, with a note, when there is none. `like`: the
        part whose faces it takes over."""
        effect = materials.material_effect(mat) if mat else ""
        if not effect:
            notes.append(f"{name}: no Blur material, {otherwise} (Material Properties > Blur Material)")
            return None
        found = [t for t in parts.templates(sd.scene, effect) if t.reaches(element)]
        near = next((t for t in found if t.element == element), None)
        if near is not None and like is None:
            return near
        hosts = [like] if like is not None else drawn_at(element)
        if not hosts and not found:
            hosts = [p for p in sd.parts if p.kind == "static" and p.reaches(element) and not parts.is_shadow(sd.layout(p))]
        recipe = materials.recipes().get(effect.lower())
        if recipe is not None and parts.bends(recipe):
            hosts = sorted(hosts, key=lambda p: not parts.can_bend(sd.scene, p))
        for host in hosts:
            template = added_effect(host, effect, name)
            if template is not None:
                return template
        for one in [effect] + materials.stand_ins(effect, available):
            found = [t for t in parts.templates(sd.scene, one) if t.reaches(element)]
            if found:
                if one.lower() != effect.lower():
                    notes.append(f"{name}: {_short(effect)} can't be added to this model, so it is drawn with {_short(one)}")
                return next((t for t in found if t.element == element), found[0])
        notes.append(f"{name}: {_short(effect)} can't be added to this model, so {otherwise}")
        lacking.append(effect)
        return None

    def added_effect(host, effect, name):
        """A template like `host` with an effect of the game's, which the model needn't have yet; None if that can't be."""
        recipe, own = materials.recipes().get(effect.lower()), materials.recipes().get(parts.effect(host).lower())
        if recipe is None or own is None or recipe["group"] != own["group"]:
            return None
        if parts.bends(recipe) and not parts.can_bend(sd.scene, host):
            # nothing says which way it would bend: any number would tie it to a bumper or a lid
            other = materials.without_bending(effect)
            if other is None:
                return None
            recipe = materials.recipes()[other]
        low = recipe["name"].lower()
        if (host.key, low) not in templates:
            try:
                templates[host.key, low] = parts.with_effect(sd.scene, host, recipe, materials.usual_numbers(low))
            except parts.PartsError:
                templates[host.key, low] = None
        if templates[host.key, low] is not None:
            if low != effect.lower():
                notes.append(f"{name}: drawn with {_short(recipe['name'])}, which is {_short(effect)} for a part that "
                             "doesn't bend with the bodywork in a crash")
            if low not in there and low not in added:
                added.append(low)
                notes.append(f"{_short(recipe['name'])}: added to the model as a new effect")
        return templates[host.key, low]

    def new_piece(obj, mesh, slot, element, mat, name, lod=0, template=None):
        template = template or template_for(mat, element, name)
        if template is None:
            return
        rows, tris = _encode_slot(sd, template, mesh, slot, name, own=False)
        if tris is None:
            return
        entry = new_parts.setdefault((element, materials.material_effect(mat).lower(), mat.name), [template, mat, name, {}])
        entry[3].setdefault(lod, []).append((rows, tris))

    # parts whose faces are in several objects (a piece was separated): the ones that stay where they are keep the part
    stays = set()
    for obj in objects:
        if obj.type == "MESH" and "blur_parts" in obj and int(obj.get("blur_lod", 0)) == 0 and len(obj.data.polygons):
            if _parent_element(obj, root) in (None, element_of(obj, root)):
                used = {p.material_index for p in obj.data.polygons}
                stays.update(key for slot, key in enumerate(str(obj["blur_parts"]).split(";")) if slot in used)

    for obj in objects:
        if obj.type != "MESH" or "blur_collision" in obj:
            continue
        if "blur_parts" not in obj:
            # a new object: every slot becomes a new part on the element it sits under
            element = element_of(obj, root)
            mesh = _Mesh(obj, depsgraph, _element_space(obj, root, empties, element, placed, resting))
            for slot in sorted(set(np.unique(mesh.tri_mat).tolist())):
                mat = obj.material_slots[slot].material if slot < len(obj.material_slots) else None
                new_piece(obj, mesh, slot, element, mat, f"{obj.name}, slot {slot + 1}", int(obj.get("blur_lod", 0)))
            continue
        keys = str(obj["blur_parts"]).split(";")
        lod = int(obj.get("blur_lod", 0))
        for key in keys:
            present.setdefault(key, set()).add(lod)
        element = element_of(obj, root)
        to = _parent_element(obj, root)
        if to is not None and element >= 0 and to != element and lod == 0 and not obj.get("blur_shadow"):
            # put under another element's empty: its parts move to that element
            mesh = _Mesh(obj, depsgraph, _element_space(obj, root, empties, to, placed, resting))
            going = {}
            for slot in sorted(set(np.unique(mesh.tri_mat).tolist())):
                mat = obj.material_slots[slot].material if slot < len(obj.material_slots) else None
                going[slot] = (mat, template_for(mat, to, f"{obj.name}, slot {slot + 1}", "the mesh stays where it was"))
            if all(template for _mat, template in going.values()):
                for slot, (mat, template) in going.items():
                    new_piece(obj, mesh, slot, to, mat, f"{obj.name}, slot {slot + 1}", template=template)
                removed.update(key for key in keys if key not in stays)
            continue
        mesh = _Mesh(obj, depsgraph, _element_space(obj, root, empties, None, placed, resting))
        for slot in sorted(set(np.unique(mesh.tri_mat).tolist()) - set(range(len(keys)))):
            # a slot added in Blender: a new part. A slot with the same material in the object of another
            # detail level is that level of it; without one, all levels show the most detailed
            mat = obj.material_slots[slot].material if slot < len(obj.material_slots) else None
            new_piece(obj, mesh, slot, element, mat, f"{obj.name}, slot {slot + 1}", lod)
        for slot, key in enumerate(keys):
            part = by_key.get(key)
            if part is None:
                notes.append(f"{obj.name}: slot {slot + 1} names part {key}, which the model doesn't have")
                continue
            name = f"{obj.name}, slot {slot + 1}"
            mat = obj.material_slots[slot].material if slot < len(obj.material_slots) else None
            effect = materials.material_effect(mat) if mat else ""
            if effect and effect.lower() != _part_effect(part).lower() and _part_effect(part):
                # drawn with another effect now: the faces become a new part, and the old one goes. If there can't be a
                # new one, it stays as it is
                if key not in switched:
                    switched[key] = template_for(mat, part.element, name, f"it keeps {_short(_part_effect(part))}", part)
                if switched[key] is not None:
                    if lod == 0:
                        removed.add(key)
                        new_piece(obj, mesh, slot, part.element, mat, name, template=switched[key])
                        rows, tris = _encode_slot(sd, part, mesh, slot, name)
                        if _unchanged(sd, part, rows, {0: tris}):
                            as_before[part.element, effect.lower(), mat.name] = part
                    elif (part.element, effect.lower(), mat.name) in new_parts:
                        new_piece(obj, mesh, slot, part.element, mat, name, lod, template=switched[key])
                    continue
                mat = None              # its shape can have changed all the same
            pieces.setdefault(key, {}).setdefault(lod, []).append(_encode_slot(sd, part, mesh, slot, name))
            if key not in slot_material or lod < slot_material[key][2]:
                slot_material[key] = (mat, name, lod)
            names.setdefault(key, re.sub(r"( LOD\d+)?(\.\d+)?$", "", obj.name))

    # parts the importer made a mesh for that isn't there any more: deleted in Blender
    deleted = []
    for key, levels in _imported(root, sd, objects).items():
        if key not in by_key or key in removed:
            continue
        have = present.get(key, set())
        if not have:
            removed.add(key)
            deleted.append(key)
        else:
            for lod in levels - have:
                pieces.setdefault(key, {})[lod] = []        # that level's mesh was deleted

    edits = {}
    for key, levels in pieces.items():
        if key in removed:
            continue
        part = by_key[key]
        rows, lods, have = [], [], {}
        at = 0
        for level, items in sorted(levels.items()):
            tris = []
            for r, t in items:
                if t is not None:
                    tris.append(t + at)
                rows.append(r)
                at += len(r)
            have[level] = np.concatenate(tris) if tris else None
        for level, (start, count, lo, n) in enumerate(part.lods):
            if level in have:
                lods.append(have[level])
            elif not count:
                lods.append(None)
            else:
                better = [lv for lv in have if lv < level]
                lods.append(have[max(better)] if better else have[min(have)])
        stride = parts.vertex_buffer(sd.scene, part.vb)["stride"]
        vertices = np.concatenate(rows) if rows else np.zeros((0, stride), np.uint8)
        if len(vertices) > 0xFFFF:
            raise ExportError(f"part {key}: {len(vertices)} vertices over its detail levels, at most 65535 fit")
        if not _unchanged(sd, part, vertices, have):
            edits[key] = parts.Edit(vertices, lods)   # parts drawn as before keep their bytes

    # (before the buffers are rebuilt)
    sd_far = {p.key: [sd.triangles(p, level) for level in range(len(p.lods))] for p in as_before.values()}
    model_path = root.get("blur_model", "")
    new_textures = {}
    changed_sets = _apply_materials(sd, by_key, slot_material, model_path, notes, new_textures)
    try:
        # removed parts are rebuilt empty: their vertices and indices leave the buffers (a gap
        # left behind isn't how the game's files look, and 26Viewer can't read past one)
        emptied = {}
        for key in removed:
            part = by_key[key]
            if part.vb is not None:
                stride = parts.vertex_buffer(sd.scene, part.vb)["stride"]
                emptied[key] = parts.Edit(np.zeros((0, stride), np.uint8), [None])
        parts.rebuild(sd.scene, {**edits, **emptied})
        for key in removed:
            if key not in emptied:
                parts.remove_part(by_key[key])
        # new parts last: adding one renumbers the parts drawn after it
        hosts = {id(t): by_key[key] for (key, _effect), t in templates.items() if t is not None}
        made = []
        for (element, _effect, _mat), (template, mat, where, levels) in new_parts.items():
            if 0 not in levels:
                notes.append(f"{where}: only in a farther detail level, left out")
                continue
            was = as_before.get((element, _effect, _mat))
            if was is not None and set(levels) == {0} and len(levels[0]) == 1 and template.vertices is not None:
                # nobody touched its shape: from farther away it is as light as it was
                for level in range(1, len(was.lods)):
                    tris = sd_far[was.key][level]
                    used, numbers = np.unique(tris, return_inverse=True)
                    levels[level] = [(template.vertices[used].copy(), numbers.reshape(-1, 3))] if len(tris) else []
                    if len(tris) and template.group:
                        parts.write_tangents(levels[level][0][0], sd.layout(template), levels[level][0][1], template.group)
            rows, lods, at = [], [], 0
            for level in range(max(levels) + 1):
                tris = []
                for r, t in levels.get(level, []):
                    rows.append(r)
                    tris.append(t + at)
                    at += len(r)
                lods.append(np.concatenate(tris) if tris else None)
            if template.blank is not None:          # with_effect(): it isn't in the model itself
                host = hosts[id(template)]
                current = dataclasses.replace(template, number=next(
                    p.number for p in parts.parts(sd.scene) if p.record is host.record))
            else:
                current = next(p for p in parts.parts(sd.scene) if p.record is template.record)
            record = parts.add_part(sd.scene, current, element, np.concatenate(rows), lods)
            made.append((record, mat, where))
        now = parts.parts(sd.scene)
        for record, mat, where in made:
            part = next(p for p in now if p.record is record)
            _apply_materials(sd, {part.key: part}, {part.key: (mat, where, 0)}, model_path, notes, new_textures, new=True)
        parts.fill_empty(sd.scene)      # last: the game stops at a buffer with nothing in it
        out = chunks.replace_payload(data, sd.path, scene.write(sd.scene))
        coll_payload, coll_summary = _export_collision(data, root, objects, depsgraph, notes, resting)
        if coll_payload is not None:
            out = chunks.replace_payload(out, chunks.find_path(chunks.parse(out), "Coll"), coll_payload)
        # the boxes around the parts that draw or hold something else now
        touched = {by_key[key].element for key in {*edits, *removed}} | {element for element, _e, _m in new_parts}
        if coll_payload is not None:
            touched |= _changed_bodies(data, coll_payload)
        if "blur_donor" in root:
            out = tree.fit_boxes(out, anew=True)
        elif touched:
            out = tree.fit_boxes(out, sorted(touched))
    except (parts.PartsError, scene.SceneError, collision.CollisionError, tree.TreeError) as e:
        raise ExportError(str(e)) from e
    with open(out_path, "wb") as fh:
        fh.write(out)
    if "blur_donor" in root:            # what the donor drew is gone, of course
        deleted = []
        removed &= set(present)
    changed = sorted({names.get(k, k) for k in edits})
    shown = ", ".join(changed[:6]) + ("…" if len(changed) > 6 else "")
    gone = sorted({_deleted_name(by_key[k], root) for k in deleted})
    summary = (f"geometry of {len(edits)} part(s) changed" + (f" ({shown})" if changed else "")
               + (f"; {len(deleted)} part(s) removed ({', '.join(gone[:6])}{'…' if len(gone) > 6 else ''})"
                  if deleted else "")
               + (f"; {len(made)} new part(s)" if made else "")
               + (f"; {len(removed) - len(deleted)} part(s) moved to another effect or element"
                  if len(removed) > len(deleted) else "")
               + f"; {changed_sets} material(s) changed; {len(new_textures)} new texture(s)"
               + (f"; collision: {coll_summary}" if coll_summary else "")
               + (f"; {tree_summary}" if tree_summary else ""))
    if lacking:
        notes.append(f"The effects that this model has: {', '.join(_short(e) for e in available)}")
    return summary, notes


def _deleted_name(part, root):
    """A readable name for a deleted part: its element's empty, if that's still there."""
    for o in root.children_recursive:
        if is_part(o) and number_of(o) == part.element:
            return o.name
    return part.key


# ---- collision ------------------------------------------------------------------------------------

def _close(a, b, tol=1e-5):
    a = [v for row in a for v in row]
    b = [v for row in b for v in row]
    return len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def _hull(points):
    """(vertices, triangles) of the convex hull of `points` (Blur axes), triangles facing out."""
    bm = bmesh.new()
    try:
        for p in points:
            bm.verts.new(p)
        res = bmesh.ops.convex_hull(bm, input=bm.verts[:], use_existing_faces=False)
        drop = [v for v in res["geom_interior"] + res["geom_unused"] if isinstance(v, bmesh.types.BMVert)]
        if drop:
            bmesh.ops.delete(bm, geom=list(dict.fromkeys(drop)), context="VERTS")
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bm.verts.index_update()
        verts = [tuple(v.co) for v in bm.verts]
        tris = [[v.index for v in f.verts] for f in bm.faces]
    finally:
        bm.free()
    if len(verts) < 4 or not tris:
        return None, None
    v = np.array(verts)
    centre = v.mean(axis=0)
    out = []
    for a, b, c in tris:
        n = np.cross(v[b] - v[a], v[c] - v[a])
        out.append((a, b, c) if np.dot(n, (v[a] + v[b] + v[c]) / 3 - centre) >= 0 else (a, c, b))
    return verts, out


def _measured(obj, depsgraph, kind, to_body):
    """What a collision object says in Blur's words: (size, rotation[9], position, vertices, triangles, its surface as
    triangles in the body's space). `to_body`: from the object's space to that of the body it is in."""
    ev = obj.evaluated_get(depsgraph)
    me = ev.to_mesh()
    try:
        points = [v.co.copy() for v in me.vertices]
        me.calc_loop_triangles()
        faces = [tuple(t.vertices) for t in me.loop_triangles]
    finally:
        ev.to_mesh_clear()
    if len(points) < 4:
        raise ExportError("it has fewer than 4 corners")
    location, turn, scale = to_body.decompose()
    if kind == "hull":
        # the numbers of a hull are in the body's space straight away
        verts, tris = _hull([(p.x, p.z, p.y) for p in (to_body @ q for q in points)])
        if verts is None:
            raise ExportError("it is flat")
        return None, [1, 0, 0, 0, 1, 0, 0, 0, 1], [0, 0, 0], verts, tris, np.array(verts)[np.array(tris)]
    low = [min(p[k] for p in points) for k in range(3)]
    high = [max(p[k] for p in points) for k in range(3)]
    span = [(high[k] - low[k]) * abs(scale[k]) for k in range(3)]
    if min(span) < 1e-5:
        raise ExportError("it is flat")
    if kind == "box":
        size = (span[0] / 2, span[2] / 2, span[1] / 2)
    else:
        radius = max(span[0], span[1], span[2] if kind == "sphere" else 0) / 2
        height = {"sphere": 0.0, "capsule": max(span[2] - 2 * radius, 1e-4)}.get(kind, span[2])
        size = (height, radius)
    middle = to_body @ Vector([(low[k] + high[k]) / 2 for k in range(3)])
    m = importer.SWAP @ (Matrix.Translation(middle) @ turn.to_matrix().to_4x4()) @ importer.SWAP
    rotation = [m[i][j] for j in range(3) for i in range(3)]
    corners = np.array([(p.x, p.z, p.y) for p in (to_body @ q for q in points)])
    faces = np.array(faces)[:, [0, 2, 1]]
    return size, rotation, [m[k][3] for k in range(3)], None, None, corners[faces]


def _export_collision(data, root, objects, depsgraph, notes, resting):
    """(the Coll chunk's new payload or None, summary) for the collision edits in Blender: shapes edited, moved, deleted or
    added, bodies moved. `resting`: see _world()."""
    path = chunks.find_path(chunks.parse(data), "Coll")
    if not path:
        return None, ""
    in_blender = [o for o in objects if "blur_collision" in o]
    if "blur_shapes" not in root:
        if in_blender:
            notes.append("collision: this model was imported before collision export existed, so collision "
                         "edits aren't written; import it again to edit its collision")
        return None, ""
    c = path[-1]
    start, end = c.payload_offset, c.offset + c.size
    stream = collision.read(data, start, end)
    elements = blurmodel.read_elements(data, chunks.parse(data))
    tags = {e.tag for e in elements}
    version = struct.unpack_from("<I", data, start + 4)[0]
    car = any(e.lower().startswith("veh_") for e in str(root.get("blur_effects", "")).split(";"))
    shapes = {}
    for i, o in enumerate(stream):
        shapes[str(i)] = (o, None)
        for j, child in enumerate(o.get("shapes", [])):
            shapes[f"{i}.{j}"] = (child, o)
    present = {str(o["blur_shape"]): o for o in in_blender if "blur_shape" in o}
    changes, edited, moved, gone, fitted = [], 0, 0, {}, []
    # of bodies that change, by id(): their object, their centre of mass from now on, where their space is then, and what a
    # turn of the body does to the shapes in it
    holder = {id(o): present.get(str(i)) for i, o in enumerate(stream)}
    centres, spaces, turned = {}, {}, {}

    def put(at, fmt, *values):
        changes.append((at, at + struct.calcsize(fmt), struct.pack(fmt, *values)))

    def in_model(obj):
        return _world(root).inverted_safe() @ _world(obj, resting)

    def centre_of(body):
        return centres.get(id(body), np.array(body["centre"]))

    def space_of(body):
        """Where the space of a body is in the model: it begins at its centre of mass."""
        return spaces.get(id(body)) or importer._placement(body["rotation"], np.array(body["position"]) + body["centre"])

    def place_of(obj, body, orig):
        """Where a shape is in the space of its body, or a body in the model. What hangs on nothing any more stays."""
        own = obj.matrix_parent_inverse @ obj.matrix_basis
        if body is None:
            return orig if obj.parent is None else own if obj.parent == root else in_model(obj)
        if obj.parent is None or obj.parent == holder[id(body)]:
            return turned[id(body)] @ own if id(body) in turned else own
        return space_of(body).inverted_safe() @ in_model(obj)

    for sid in str(root["blur_shapes"]).split(";"):
        if sid not in shapes:
            continue
        shape, body = shapes[sid]
        obj = present.get(sid)
        kind = collision.TYPE_NAMES.get(shape["type"], str(shape["type"]))
        if obj is None:
            if body is not None and body["type"] == 7 and (version >= 7 or len(body["shapes"]) > 1):
                gone.setdefault(id(body), [body, []])[1].append(shape)
            elif kind != "body":            # (of a body that isn't there any more its shapes say what becomes of it)
                notes.append(f"collision object {sid} ({kind}): deleting a whole collision object "
                             "isn't supported (delete the shapes inside it), kept")
            continue
        orig = _matrix(obj["blur_matrix"]) if "blur_matrix" in obj else obj.matrix_parent_inverse @ obj.matrix_basis
        local = place_of(obj, body, orig)
        if obj.get("blur_copy"):
            if not _close(local, orig):
                notes.append(f"{obj.name}: a placed copy of a shared collision shape, edits not written")
        elif shape["type"] == 3 and obj.type == "MESH":
            ev = obj.evaluated_get(depsgraph)
            me = ev.to_mesh()
            try:
                to_shape = orig.inverted_safe() @ local
                pts = [tuple(to_shape @ v.co) for v in me.vertices]
            finally:
                ev.to_mesh_clear()
            pts = [(x, z, y) for x, y, z in pts]                   # Blender z-up -> Blur y-up
            if _close(pts, shape["vertices"]):
                continue
            verts, tris = _hull(pts)
            if verts is None:
                notes.append(f"{obj.name}: a convex hull needs at least 4 points that aren't flat, kept")
                continue
            if obj.get("blur_fitted") and body is not None:
                # another part altogether, which can come off: it has to turn about its own middle
                middle, turning = collision.weight(np.array(verts)[np.array(tris)])
                verts, rows = [tuple(np.array(v) - middle) for v in verts], np.reshape(shape["rotation"], (3, 3))
                fitted.append((shape, body, middle @ rows + shape["position"], rows.T @ turning @ rows))
            changes.append((shape["_hull"], shape["_hull_end"], collision.hull_bytes(verts, tris)))
            put(shape["_at"] + collision.AT_MARGIN, "<2f", *collision.margins("hull", None, verts))
            edited += 1
        elif kind in ("box", "sphere", "capsule", "cylinder", "cone") and obj.type == "MESH" and version >= 7:
            same = _shape_points(shape)
            if _close(local, orig) and same is not None and _close([tuple(v.co) for v in obj.data.vertices], same, 1e-4) \
                    and not obj.modifiers:
                continue
            try:
                size, rotation, position, _v, _t, _s = _measured(obj, depsgraph, kind, local)
            except ExportError as e:
                notes.append(f"{obj.name}: {e}, kept as it was")
                continue
            fields = collision.shape_fields(kind, size)
            at = shape["_place"] - (4 if body is not None else 0) - len(fields)
            changes.append((at, at + len(fields), fields))
            put(shape["_at"] + collision.AT_MARGIN, "<2f", *collision.margins(kind, size))
            if body is not None:
                put(shape["_place"], "<12f", *rotation, *position)
            else:
                put(shape["_place"], "<12f", *[position[k] - shape["centre"][k] for k in range(3)], *rotation)
            edited += 1
        elif body is None and not _close(local, orig, 1e-5 + 1e-6 * max(map(abs, orig.translation))):
            # a top-level object moved: its placement (its space starts at position + centre)
            m = importer.SWAP @ local @ importer.SWAP
            loc, rot, scale = m.decompose()
            if kind == "body" and shape["handle"] in tags:
                # the body of a part stands where the part does, in every model. So its middle goes there, and its shapes turn
                centres[id(shape)] = np.array(loc) - shape["position"]
                spaces[id(shape)] = importer._placement(shape["rotation"], loc)
                turned[id(shape)] = spaces[id(shape)].inverted_safe() @ local
                moved += 1
                continue
            if any(abs(x - 1.0) > 1e-4 for x in scale):
                notes.append(f"{obj.name}: collision objects can't be scaled, only the move and turn are written")
            r = rot.to_matrix()
            rotation = [r[i][j] for j in range(3) for i in range(3)]   # rotation[3j + i] = m[i][j]
            position = [loc[k] - shape["centre"][k] for k in range(3)]
            put(shape["_place"], "<12f", *position, *rotation)
            moved += 1
        elif obj.type == "MESH":
            if not _close(local, orig) or len(obj.data.vertices) != len(_shape_points(shape) or []):
                notes.append(f"{obj.name}: editing {kind} collision shapes isn't supported yet, kept")
        elif body is not None and not _close(local, orig):
            notes.append(f"{obj.name}: moving {kind} collision shapes isn't supported yet, kept")

    for shape, body, middle, turning in fitted:
        centres[id(body)] = centre_of(body) + middle @ np.reshape(body["rotation"], (3, 3))
        put(body["_end"] - 36, "<9f", *np.ravel(turning))
        put(shape["_place"] + 36, "<3f", 0, 0, 0)
        for other in body["shapes"]:
            if other is not shape and other not in gone.get(id(body), (None, []))[1]:
                put(other["_place"] + 36, "<3f", *(np.array(other["position"]) - middle))

    # shapes added in Blender: each goes into the body of the part that it hangs under
    news = {}
    for obj in in_blender:
        if "blur_shape" in obj or obj.type != "MESH" or obj["blur_collision"] not in collision.KINDS:
            continue
        above = obj.parent
        while above is not None and not (above.get("blur_collision") == "body" and "blur_shape" in above or is_part(above)):
            above = above.parent
        body = None
        if above is not None and is_part(above):
            tag = elements[number_of(above)].tag if 0 <= number_of(above) < len(elements) else None
            body = next((b for b in stream if b["handle"] == tag and b["type"] == 7), None)
        elif above is not None:
            body = shapes.get(str(above["blur_shape"]), (None, None))[0]
        if body is None or version < 7:
            notes.append(f"{obj.name}: a collision shape has to hang under the body of a part "
                         "(Add Collision Shape puts it there), left out" if version >= 7 else
                         f"{obj.name}: the collision data of this model is of an old kind, nothing can be added to it")
            continue
        try:
            kind = obj["blur_collision"]
            to_body = space_of(body).inverted_safe() @ in_model(obj)
            for _shape, other, middle, _turning in fitted:
                if other is body:
                    to_body = Matrix.Translation((-middle[0], -middle[2], -middle[1])) @ to_body
            made = _measured(obj, depsgraph, kind, to_body)
        except ExportError as e:
            notes.append(f"{obj.name}: {e}, left out")
            continue
        surface = next((m.get("blur_surface") for m in obj.data.materials if m is not None and m.get("blur_surface")), "")
        news.setdefault(id(body), [body, []])[1].append(
            (kind, made, collision.SURFACES.index(surface) if surface in collision.SURFACES else 0))

    added = removed = 0
    handles = [s["handle"] for o in stream for s in o.get("shapes", []) if s["handle"] >> 28 == 0xE]
    handle = max(handles, default=collision.FIRST_HANDLE - 1)
    for body in {i: b for i, (b, _x) in {**gone, **news}.items()}.values():
        lost = gone.get(id(body), (None, []))[1]
        more = news.get(id(body), (None, []))[1]
        left = [s for s in body["shapes"] if s not in lost]
        solid = [s for s in left if s["type"] != 0 or s.get("vertices")]
        for shape in lost:
            changes.append((shape["_at"], shape["_end"], b""))
        removed += len(lost)
        first = body["_count"] + (8 if version >= 6 else 4)
        put(body["_count"], "<I", max(len(left) + len(more), 1))
        if version < 7:
            continue
        if not left and not more:
            changes.append((first, first, collision.EMPTY_SHAPE))
        if not more:
            if not solid:
                put(body["_at"] + collision.AT_FLAGS, "<I", 0)
                put(body["_count"] + 4, "<I", 0xFFFFFFFF)
            elif lost:
                put(body["_count"] + 4, "<I", solid[-1]["handle"])
            continue
        flags = collision.SOLID_CAR if car else collision.SOLID
        sizes = [collision.volume(kind, made[0], made[3], made[4]) for kind, made, _s in more]
        middle = np.zeros(3)
        if not solid:
            # nothing was solid of it: its weight goes into the middle of what is new
            middle, turning = collision.weight(np.concatenate([made[5] for _k, made, _s in more]))
            centres[id(body)] = centre_of(body) + middle @ np.reshape(body["rotation"], (3, 3))
            put(body["_end"] - 36, "<9f", *np.ravel(turning))
            for s in left:
                put(s["_place"] + 36, "<3f", *(np.array(s["position"]) - middle))
            total = sum(sizes)
        else:
            total = sum(sizes) + sum(_volume_of(s) for s in solid)
            for s in solid:
                for at in (s["_at"] + collision.AT_SHARE, s["_place"] - 4):
                    put(at, "<f", _volume_of(s) / total)
        block = b""
        for (kind, (size, rotation, position, verts, tris, _s), surface), one in zip(more, sizes):
            handle += 1
            if verts is not None:
                verts = [tuple(np.array(v) - middle) for v in verts]
            else:
                position = np.array(position) - middle
            block += collision.shape_in_body(kind, size, handle, surface, flags, one / total, rotation, position, verts, tris)
            added += 1
        changes.append((first, first, block))
        put(body["_at"] + collision.AT_FLAGS, "<I", body["flags"] or flags)
        put(body["_count"] + 4, "<I", handle)
    for body in stream:
        if id(body) in centres:
            put(body["_at"] + collision.AT_CENTRE, "<3f", *centres[id(body)])
    if not changes:
        return None, ""
    bits = [f"{edited} shape(s) changed" if edited else "", f"{moved} object(s) moved" if moved else "",
            f"{removed} shape(s) removed" if removed else "", f"{added} shape(s) added" if added else ""]
    return collision.write(data, start, end, changes), ", ".join(b for b in bits if b)


def _changed_bodies(data, payload):
    """The numbers of the parts whose bodies differ between the file and a new Coll payload."""
    c = chunks.find_path(chunks.parse(data), "Coll")[-1]
    marked = {e.tag: n for n, e in enumerate(blurmodel.read_elements(data, chunks.parse(data)))}
    old = collision.read(data, c.payload_offset, c.offset + c.size)
    new = collision.read(payload, 0, len(payload))
    return {marked[b["handle"]] for a, b in zip(old, new) if b["handle"] in marked
            and data[a["_at"]:a["_end"]] != payload[b["_at"]:b["_end"]]}


def _shape_points(shape):
    """The corners that the importer made for a shape of the file."""
    mesh = importer._shape_mesh(shape, "blur compare")
    if mesh is None:
        return None
    points = [tuple(v.co) for v in mesh.vertices]
    bpy.data.meshes.remove(mesh)
    return points


def _volume_of(shape):
    kind = collision.TYPE_NAMES[shape["type"]]
    if kind not in collision.KINDS:
        return 0.0
    size = shape.get("half") or (shape.get("height", 0.0), shape.get("radius", 0.0))
    return collision.volume(kind, size, shape.get("vertices"), shape.get("triangles"))


# ---- materials -------------------------------------------------------------------------------------

_INT = {0: "<b", 1: "<B", 2: "<h", 3: "<H", 4: "<i", 5: "<I"}


def _values_table(rl):
    return rl["values"] if "values" in rl else rl["materials"]["values"]


def _texture_entry(source):
    """"k:3" / "p:5:0" -> the render list texture table's (package, index) pair."""
    bits = source.split(":")
    if bits[0] == "k":
        return [0xFFFFFFFF, int(bits[1])]
    return [int(bits[1]), int(bits[2])]


def _picture(img):
    """(format, width, height, mips, pixels) to store for an image: a .dds with mipmaps as it
    is; any other picture (and a .dds without mipmaps: the game's textures always have them,
    without them a texture shimmers at a distance) compressed to DXT1 (DXT5 if it has
    transparency) with a full mip chain."""
    raw = None
    if img.packed_file is not None:
        raw = bytes(img.packed_file.data)
    elif img.filepath:
        try:
            with open(bpy.path.abspath(img.filepath), "rb") as fh:
                raw = fh.read()
        except OSError:
            raw = None
    if raw and raw[:4] == b"DDS ":
        got = dds.read(raw)
        if got is not None and (got[3] > 1 or max(got[1], got[2]) <= 4):
            return got
    w, h = img.size
    if not w or not h:
        raise ExportError(f"image {img.name} has no pixels (is its file missing?)")
    pw, ph = 1 << (w - 1).bit_length(), 1 << (h - 1).bit_length()
    src = img
    if (pw, ph) != (w, h):              # Blur's textures are powers of two
        src = img.copy()
        src.scale(pw, ph)
    px = np.empty(pw * ph * 4, np.float32)
    src.pixels.foreach_get(px)
    if src is not img:
        bpy.data.images.remove(src)
    rgba = np.clip(np.rint(px.reshape(ph, pw, 4)[::-1] * 255), 0, 255).astype(np.uint8)   # top row first
    code, mips, data = textures.compress(rgba, bool((rgba[..., 3] < 250).any()))
    return code, pw, ph, mips, data


def _apply_materials(sd, by_key, slot_material, model_path, notes, new_textures, new=False):
    """Writes the Blender materials' numbers and textures into the parts' material values
    (`new_textures`: image name -> keyed texture number, shared between calls). `new`: the parts
    were made like others, whose pictures they mustn't keep, and can have an effect that stands in
    for the material's. Returns the number of value sets changed."""
    written = {}           # (render list, value set) -> material name
    changed = 0
    # parts sharing one value set: the material most of them have keeps it, the others get a copy
    users = {}
    for key, (mat, _where, _lod) in slot_material.items():
        part = by_key[key]
        if mat is not None:
            users.setdefault((id(part.rl), part.values), []).append(mat.name)
    owner = {k: max(names, key=names.count) for k, names in users.items()}
    order = sorted(slot_material.items(),
                   key=lambda kv: (kv[1][0] is None or owner.get((id(by_key[kv[0]].rl), by_key[kv[0]].values))
                                   != kv[1][0].name, kv[0]))
    for key, (mat, where, _lod) in order:
        part = by_key[key]
        if mat is None:
            continue
        table = _values_table(part.rl)
        if part.values >= len(table["sets"]):
            continue
        vs = table["sets"][part.values]
        mt = part.rl["materials"]["types"][vs["type"]]
        if not mt["effect"]:
            continue                       # shadow hulls and other unnamed entries
        effect = materials.material_effect(mat)
        node = materials.group_node(mat)
        if not effect or node is None:
            notes.append(f"{where}: {mat.name} isn't a Blur material, the part keeps its own")
            continue
        if effect.lower() != mt["effect"].lower() and not new:
            notes.append(f"{where}: {mat.name} uses {effect} but the part is drawn with {mt['effect']}; "
                         "changing a part's effect isn't supported yet, it keeps its own")
            continue
        slot_id = (id(part.rl), part.values)
        if slot_id in written:
            if written[slot_id] == mat.name:
                continue
            # shared with a part that has another material now: this part gets its own values
            vs = copy.deepcopy(vs)
            table["sets"].append(vs)
            table["total"] += mt["size"]
            part.record["streams"][0]["buffer"]["a"] = len(table["sets"]) - 1
            slot_id = (id(part.rl), part.values)
        written[slot_id] = mat.name
        if not mt["size"]:
            continue
        values, i, dirty = list(vs["values"]), 0, False
        for el in mt["elements"]:
            sockets = materials.number_sockets(el["name"], el["count"])
            for c in range(el["count"]):
                old = value = values[i]
                if el["type"] == 6 and sockets[c] in node.inputs:
                    value = struct.pack("<f", float(node.inputs[sockets[c]].default_value))
                    if struct.unpack("<f", value)[0] == struct.unpack("<f", old)[0]:
                        value = old
                elif el["type"] in _INT and sockets[c] in node.inputs:
                    try:
                        value = struct.pack(_INT[el["type"]], int(node.inputs[sockets[c]].default_value))
                    except struct.error:
                        notes.append(f"{where}: {sockets[c]} is out of range, kept")
                elif el["type"] == 7 and c == 0:
                    value = _texture_value(sd, part, mat, el["name"], old, model_path, new_textures, where, notes, new)
                if value != old:
                    values[i] = value
                    dirty = True
                i += 1
        if dirty:
            vs["values"] = values
            changed += 1
    return changed


# what the game itself puts where a new part has no picture ("DefaultColour" in its files)
_PLAIN = {"grey": (204, 204, 204, 255), "white": (255, 255, 255, 255), "black": (0, 0, 0, 255), "nrm": (128, 128, 255, 255),
          "still": (128, 128, 128, 255)}
_EMPTY = {"g_talbedo": "grey", "g_meshtexture": "grey", "g_tcolour": "grey", "g_ttexture": "grey", "g_sofftexture": "grey",
          "g_tnormal": "nrm", "g_bumptexture": "nrm", "g_tblendnormal": "nrm", "g_denttexture": "nrm",
          "g_scratchtexture": "white", "g_tlightmap": "white", "g_tmaterial": "black", "g_tneon": "black",
          "g_2l_ttexture": "black", "g_tuvdistorttexture": "still", "g_2l_tuvdistorttexture": "still"}


def _plain_picture(sd, colour, new_textures):
    """The number of a picture of one colour, for a slot of a new part that has none."""
    name = f"plain_{colour}"
    if name not in new_textures:
        there = next((t for t in textures.stored(sd.scene) if t.name == name and t.source.startswith("k:")), None)
        if there is not None:
            new_textures[name] = int(there.source[2:])
        else:
            rgba = np.full((8, 8, 4), _PLAIN[colour], np.uint8)
            code, mips, pixels = textures.compress(rgba, False)
            new_textures[name] = textures.add_keyed(sd.scene, name, code, 8, 8, mips, pixels, colour in ("grey", "white"))
    return new_textures[name]


def _texture_value(sd, part, mat, input_name, old, model_path, new_textures, where, notes, new=False):
    """The TEXTURE_INDEX bytes for the image in one of a material's texture slots."""
    def image_in(slot):
        tex = mat.node_tree.nodes.get(slot)
        return tex.image if tex is not None and tex.type == "TEX_IMAGE" else None

    img, plain = image_in(input_name), None
    has_dents = input_name in parts.DENTS and old != bytes(4)       # those of the car's other parts
    if img is None and new and not has_dents:
        slots = materials.texture_inputs(materials.material_effect(mat))
        if input_name in materials.LIKE_THE_COLOUR:
            img = next((image_in(n) for n in slots if materials.texture_role(n) == "color" and image_in(n) is not None), None)
        if img is None:
            plain = _EMPTY.get(input_name.lower(), "grey")
            if plain == "grey" and input_name not in slots:
                plain = "white"         # its effect stands in for one that has only a colour
            elif plain == "grey" or materials.texture_role(input_name) == "normal":
                notes.append(f"{where}: {mat.name} has no picture in {input_name}, so it is "
                             + ("flat there" if plain == "nrm" else "plain grey"))
    if img is None and plain is None:
        return old
    items = part.rl["textures"]["items"]
    current = struct.unpack("<I", old)[0]
    if plain is not None:
        entry = [0xFFFFFFFF, _plain_picture(sd, plain, new_textures)]
    elif img.get("blur_source") and img.get("blur_model_path", model_path) == model_path:
        entry = _texture_entry(str(img["blur_source"]))
    else:
        if img.name not in new_textures:
            colour = materials.texture_role(input_name) in ("color", "emission")
            code, w, h, mips, pixels = _picture(img)
            if code not in dds.FORMATS:
                raise ExportError(f"{where}: {img.name} is in a format Blur can't use")
            new_textures[img.name] = textures.add_keyed(sd.scene, img.name, code, w, h, mips, pixels, colour)
            notes.append(f"{img.name}: added to the model as {dds.name(code)}, {w}x{h}, {mips} mip levels")
        entry = [0xFFFFFFFF, new_textures[img.name]]
    if current < len(items) and list(items[current]) == entry:
        return old
    for i, e in enumerate(items):
        if list(e) == entry:
            return struct.pack("<I", i)
    items.append(entry)
    return struct.pack("<I", len(items) - 1)
