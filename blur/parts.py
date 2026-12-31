"""The drawable parts of a model's scene, and rebuilding its buffers with new geometry.

Works on the dict that blur.scene.read() returns. A *part* is one geometry record
of a render list (RenderListNode_Common "static" or "geometry"): one material
on one element, with a draw range per level of detail. Checked over every
model in the game:

    record w      [material, ?, primitive, index buffer slot, element | flags << 16]
                  material = number in the scene's effect list; primitive = how
                  the indices are drawn: 0 triangle list, 1 triangle strip,
                  2 points (Blur.exe FUN_006e5310 turns it into the Direct3D
                  type); the slot is a position in the render list's `ib` list
                  -> (package, buffer)
    streams       one per pass: w [vertex buffer slot, ?, byte offset, ?] and a
                  MaterialIndex (value set, process type). Pass 0's slot is a
                  position in the render list's `vb` list -> (package, buffer);
                  its byte offset / stride is the part's first vertex ("base")
    ranges        per level of detail: start, count (in the index buffer; a
                  strip, triangles joined by repeated indices, or a list), min
                  index and vertex count (exactly the indices used, counted
                  from the base). Unused levels: count 0, min 0x7FFFFFFF, 0
    bounds_a[i]   the box around static part i's vertices (+ draw distances)

Index buffers are always 16-bit. Vertex elements (type, 0, usage, usage index):
type 6 float3, 7 float4, 8 half2, 9 half4, 10 four bytes, 11 four bytes
mapped to -1..1 (normals) or 0..1 (colour, usage 9). Usage: 0 position,
3 normal, 5 texture coordinates (index 0/1 UV sets; 2/3 damage offsets on
cars, or bone slots/weights on characters), 9 colour (stored B, G, R, A).
"""

from dataclasses import dataclass, field, replace

import numpy as np

NULL = 0xFFFFFFFF
LIST, STRIP, POINTS = 0, 1, 2   # geometry record w[2]
EMPTY_MIN = 0x7FFFFFFF
SMALLEST = 3                    # what fill_empty() puts into a buffer: one triangle's worth
INDEX_SIZE = {0: 2, 1: 4}       # bytes per index, by an index buffer's format

FLOAT3, FLOAT4, HALF2, HALF4, UBYTE4, UBYTE4N = 6, 7, 8, 9, 10, 11
TYPE_SIZE = {FLOAT3: 12, FLOAT4: 16, HALF2: 4, HALF4: 8, UBYTE4: 4, UBYTE4N: 4}
POSITION, NORMAL, TEXCOORD, COLOR = 0, 3, 5, 9
COLORS = (9, 10)             # usage 10 (Direct3D's COLOR) appears in older files


class PartsError(Exception):
    pass


@dataclass
class Element:
    usage: int
    index: int
    type: int
    offset: int


@dataclass
class Part:
    key: str                 # "<render list>.<list>.<number>", stable for a given file
    rl: dict                 # the render list body
    kind: str                # "static" or "geometry"
    number: int              # position in that list
    record: dict             # the geometry record
    package: int             # package holding the render list (-1: the scene object)
    material: int
    element: int             # its row in MdlDat's element table (low 16 bits of w[4], from `first` on)
    flags: int               # high bits of w[4]
    ib: tuple                # (package, index buffer)
    vb: tuple                # (package, vertex buffer), or None (no vertex buffer)
    base: int                # first vertex in the vertex buffer
    lods: list = field(default_factory=list)   # [start, count, min, vertex count] per level
    primitive: int = STRIP   # how its indices are drawn (record w[2])
    first: int = 0           # the first element of the group its render list draws
    others: int = 0x10000    # how many elements that group has
    blank: dict = None       # with_effect(): the material values that a part made like this one starts with
    vertices: object = None  # with_effect(): the rows of the part it is like, in this one's vertex format
    bucket: int = None       # with_effect(): where a part made like this one is drawn
    group: str = ""          # with_effect(): what its effect is for ("car", "mesh"...)

    def reaches(self, element):
        """Whether a part of its render list can belong to this element: they have to be in one group."""
        return self.first <= element < self.first + self.others

    @property
    def values(self):
        """The part's material value set (pass 0)."""
        return self.record["streams"][0]["buffer"]["a"]

    @property
    def span(self):
        """Vertices used from `base` on."""
        return max((m + n for s, c, m, n in self.lods if c), default=0)


# ---- finding things ------------------------------------------------------------------------------

def render_lists(scene):
    """[(package, render list body)] in file order (the scene object's first)."""
    out = []
    for o in (scene["scene"].get("objects") or {}).get("items", []):
        if o and o.get("class", "").endswith("RenderListNode_Common"):
            out.append((-1, o["body"]))
    for pi, p in enumerate(scene["packages"]):
        for o in p["levels"][0]["objects"]["items"]:
            if o and o.get("class", "").endswith("RenderListNode_Common"):
                out.append((pi, o["body"]))
    return out


def _ref(lst, slot):
    items = lst["items"]
    if slot >= len(items) or items[slot][0] == NULL:
        return None
    return tuple(items[slot])


def vertex_buffer(scene, ref):
    return scene["packages"][ref[0]]["levels"][0]["vb"]["items"][ref[1]]


def index_buffer(scene, ref):
    return scene["packages"][ref[0]]["levels"][0]["ib"]["items"][ref[1]]


def _group(scene, rl):
    """(first element, how many) of the group a render list draws: the list hangs on the node of its group, "Model1".
    The groups are in another chunk of the file (model.read_groups), whoever reads both puts them into scene["groups"]."""
    groups = scene.get("groups")
    package, item = rl["cull"]["node"]["parent"]
    if groups and package < len(scene["packages"]):
        objects = scene["packages"][package]["levels"][0]["objects"]["items"]
        name = objects[item]["body"]["node"]["name"] if item < len(objects) and objects[item] else ""
        number = int(name[5:]) if name.startswith("Model") and name[5:].isdigit() else 0
        if number < len(groups):
            return groups[number]
    return 0, 0x10000


def parts(scene):
    out = []
    for r, (pi, rl) in enumerate(render_lists(scene)):
        first, others = _group(scene, rl)
        for kind in ("static", "geometry"):
            for i, g in enumerate(rl.get(kind, {}).get("items", [])):
                w, st = g["w"], g["streams"][0]["w"]
                ib = _ref(rl["ib"], w[3])
                vb = _ref(rl["vb"], st[0])
                if ib is None:
                    continue
                stride = vertex_buffer(scene, vb)["stride"] if vb else 0
                out.append(Part(f"{r}.{kind}.{i}", rl, kind, i, g, pi, w[0], first + (w[4] & 0xFFFF), w[4] >> 16,
                                ib, vb, st[2] // stride if stride else 0,
                                [list(x["r"]) for x in g["ranges"]], w[2], first, others))
    return out


def layout(vb):
    """The vertex elements of a vertex buffer record."""
    return [Element(e["w"][2], e["w"][3], e["w"][0], off) for e, off in zip(vb["elements"], vb["offsets"])]


def find(elements, usage, index=0):
    usages = COLORS if usage in COLORS else (usage,)
    return next((e for e in elements if e.usage in usages and e.index == index), None)


def is_shadow(elements):
    """Shadow hulls (veh_Shadow.fx) have positions only."""
    return [e.usage for e in elements] == [POSITION]


# ---- vertices ------------------------------------------------------------------------------------

def rows(vb):
    """The vertex buffer as an (n, stride) uint8 array."""
    return np.frombuffer(vb["blob"]["data"], np.uint8).reshape(vb["count"], vb["stride"])


def decode(raw, e, components=None):
    """Element `e` of every row of `raw` as floats (n, components)."""
    n = len(raw)
    if e.type in (FLOAT3, FLOAT4, HALF2, HALF4):
        dt, k = {FLOAT3: (np.float32, 3), FLOAT4: (np.float32, 4), HALF2: (np.float16, 2),
                 HALF4: (np.float16, 4)}[e.type]
        size = np.dtype(dt).itemsize * k
        v = raw[:, e.offset:e.offset + size].copy().view(dt).reshape(n, k).astype(np.float32)
    else:
        b = raw[:, e.offset:e.offset + 4].astype(np.float32)
        if e.type == UBYTE4N:
            v = b / 255.0 if e.usage in COLORS else b / 127.5 - 1.0
        else:
            v = b
    v = np.nan_to_num(v, nan=0.0, posinf=0.0, neginf=0.0)
    return v if components is None else v[:, :components]


def encode(raw, e, values):
    """Writes float values (n, k) into element `e` of every row of `raw` (in place); components
    beyond k keep what `raw` holds."""
    values = np.asarray(values, np.float32)
    n, k = values.shape
    if e.type in (FLOAT3, FLOAT4, HALF2, HALF4):
        dt, total = {FLOAT3: (np.float32, 3), FLOAT4: (np.float32, 4), HALF2: (np.float16, 2),
                     HALF4: (np.float16, 4)}[e.type]
        size = np.dtype(dt).itemsize
        cur = raw[:, e.offset:e.offset + size * total].copy().view(dt).reshape(n, total)
        cur[:, :min(k, total)] = values[:, :total].astype(dt)
        raw[:, e.offset:e.offset + size * total] = cur.view(np.uint8).reshape(n, size * total)
    elif e.type in (UBYTE4, UBYTE4N):
        if e.type == UBYTE4N:
            b = values * 255.0 if e.usage in COLORS else (values + 1.0) * 127.5
        else:
            b = values
        raw[:, e.offset:e.offset + min(k, 4)] = np.clip(np.rint(b[:, :4]), 0, 255).astype(np.uint8)
    else:
        raise PartsError(f"vertex element type {e.type} can't be written")


# ---- triangle strips and lists -------------------------------------------------------------------

def triangles(indices, primitive):
    """Triangles (a, b, c) drawn by `indices` as the geometry record's primitive says: a strip
    (most parts) or a plain list (about 2,700 parts, e.g. the Viper's reversing lights). It
    can't be told from the indices: short strips look like lists. Points draw none."""
    if primitive == STRIP:
        return strip_triangles(indices)
    if primitive != LIST:
        return np.zeros((0, 3), np.int64)
    s = np.asarray(indices, np.int64)
    tri = s[:len(s) // 3 * 3].reshape(-1, 3)
    keep = (tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 0] != tri[:, 2])
    return tri[keep]


def make_indices(triangles, primitive):
    """Indices drawing `triangles` the way a part of this primitive is drawn."""
    if primitive == LIST:
        return np.asarray(triangles, np.int64).reshape(-1).tolist()
    return make_strip(triangles)


def strip_triangles(indices):
    """Triangles (a, b, c) of a triangle strip; degenerate ones (the joins) dropped."""
    s = np.asarray(indices, np.int64)
    if len(s) < 3:
        return np.zeros((0, 3), np.int64)
    a, b, c = s[:-2], s[1:-1], s[2:]
    odd = (np.arange(len(a)) % 2).astype(bool)
    tri = np.stack([a, np.where(odd, c, b), np.where(odd, b, c)], axis=1)
    keep = (a != b) & (b != c) & (a != c)
    return tri[keep]


def make_strip(triangles):
    """A triangle strip drawing `triangles` (front faces as given): consecutive triangles that
    share an edge continue the strip, others are joined with repeated indices."""
    out = []
    for a, b, c in np.asarray(triangles, np.int64).tolist():
        if out:
            u, v = out[-2], out[-1]
            even = (len(out) - 2) % 2 == 0     # orientation of the next triangle
            want = (u, v) if even else (v, u)  # (first, second) of the next triangle, as wound
            for x, y, z in ((a, b, c), (b, c, a), (c, a, b)):
                if (x, y) == want:
                    out.append(z)
                    break
            else:
                out += [v, a]            # repeat the last index and the next first one
                if len(out) % 2:         # the next triangle must start at an even place
                    out.append(a)
                out += [a, b, c]
            continue
        out += [a, b, c]
    return out


# ---- rebuilding ----------------------------------------------------------------------------------

@dataclass
class Edit:
    """New geometry for a part: vertex rows in its vertex buffer's layout, and per level of
    detail the triangles (vertex numbers within `vertices`), or None to leave a level unused.
    Levels past the end of `lods` repeat the last one given."""
    vertices: np.ndarray     # (n, stride) uint8
    lods: list


def _grow(box, lo, hi):
    box[0:3] = [min(a, float(b)) for a, b in zip(box[0:3], lo)]
    box[3:6] = [max(a, float(b)) for a, b in zip(box[3:6], hi)]


def rebuild(scene, edits):
    """Rewrites the vertex and index buffers holding the parts in `edits` ({key: Edit}),
    their draw ranges and bounds. Other parts keep their geometry (moved, unchanged)."""
    all_parts = parts(scene)
    by_key = {p.key: p for p in all_parts}
    for key in edits:
        if key not in by_key:
            raise PartsError(f"no part {key}")
        if by_key[key].vb is None:
            raise PartsError(f"part {key} has no vertex buffer")
    touched_vb = {by_key[k].vb for k in edits}
    touched_ib = {by_key[k].ib for k in edits}

    # vertices: each edited part gets its own block; untouched blocks are copied once
    new_base = {}
    for ref in touched_vb:
        vb = vertex_buffer(scene, ref)
        old = rows(vb)
        users = sorted((p for p in all_parts if p.vb == ref), key=lambda p: (p.base, p.key))
        chunks, at, copied = [], 0, {}
        for p in users:
            if p.key in edits:
                v = np.asarray(edits[p.key].vertices, np.uint8)
                if v.ndim != 2 or v.shape[1] != vb["stride"]:
                    raise PartsError(f"part {p.key}: vertices must be rows of {vb['stride']} bytes")
                if len(v) > 0xFFFF:
                    raise PartsError(f"part {p.key}: {len(v)} vertices, at most 65535 fit")
                chunks.append(v)
                new_base[p.key] = at
                at += len(v)
                continue
            span = (p.base, p.span)
            if span not in copied:
                copied[span] = at
                chunks.append(old[p.base:p.base + p.span])
                at += p.span
            new_base[p.key] = copied[span]
        data = np.concatenate(chunks) if chunks else np.zeros((0, vb["stride"]), np.uint8)
        vb["count"] = len(data)
        vb["blob"]["data"] = data.tobytes()
        for p in users:
            p.record["streams"][0]["w"][2] = new_base[p.key] * vb["stride"]
            p.base = new_base[p.key]

    # indices: every part on a touched index buffer, in their old order
    for ref in touched_ib:
        ib = index_buffer(scene, ref)
        old = np.frombuffer(ib["blob"]["data"], np.uint16)
        users = sorted((p for p in all_parts if p.ib == ref),
                       key=lambda p: (min((s for s, c, m, n in p.lods if c), default=1 << 40), p.key))
        out, at = [], 0
        for p in users:
            ranges = []
            if p.key in edits:
                lods = edits[p.key].lods
                for level in range(len(p.lods)):
                    tris = lods[min(level, len(lods) - 1)] if lods else None
                    if tris is None or len(tris) == 0:
                        ranges.append([at, 0, EMPTY_MIN, 0])
                        continue
                    tris = np.asarray(tris, np.int64)
                    strip = make_indices(tris, p.primitive)   # keeps the record's primitive right
                    lo, hi = int(tris.min()), int(tris.max())
                    out.append(np.asarray(strip, np.uint16))
                    ranges.append([at, len(strip), lo, hi - lo + 1])
                    at += len(strip)
            else:
                for s, c, m, n in p.lods:
                    if not c:
                        ranges.append([at, 0, m, n])
                        continue
                    out.append(old[s:s + c])
                    ranges.append([at, c, m, n])
                    at += c
            p.lods = ranges
            for r, rec in zip(ranges, p.record["ranges"]):
                rec["r"] = list(r)
        data = np.concatenate(out) if out else np.zeros(0, np.uint16)
        ib["count"] = len(data)
        ib["blob"]["data"] = data.astype(np.uint16).tobytes()

    # bounds: the edited parts' boxes; their render lists and parent nodes grow to fit
    for key, edit in edits.items():
        p = by_key[key]
        el = find(layout(vertex_buffer(scene, p.vb)), POSITION)
        if el is None or p.kind != "static" or not len(edit.vertices):
            continue
        pos = decode(np.asarray(edit.vertices, np.uint8), el, 3)
        lo, hi = pos.min(0), pos.max(0)
        bounds = p.rl["bounds_a"]["items"]
        if p.number < len(bounds):
            bounds[p.number]["box"][0:6] = [float(x) for x in lo] + [float(x) for x in hi]
        _grow(p.rl["cull"]["bounds"]["box"], lo, hi)
        parent = p.rl["cull"]["node"]["parent"]
        if p.package >= 0 and parent[0] != NULL:
            objs = scene["packages"][p.package]["levels"][0]["objects"]["items"]
            if parent[1] < len(objs) and objs[parent[1]] and objs[parent[1]].get("class", "").endswith("CullNode"):
                _grow(objs[parent[1]]["body"]["bounds"]["box"], lo, hi)
        if p.kind == "static":
            show_everywhere(p.rl, p.number)       # a moved part may now be seen from anywhere


# ---- render list bookkeeping ----------------------------------------------------------------------
#
# Checked over every model:
#   six        5-6 buckets (count, first) over the static parts, consecutive, adding up to all
#              of them: the draw order (opaque first; transparent parts in bucket 3)
#   bounds_a   one per static part (its vertex box, then its draw distances)
#   lod_a      cars (record version 1): a = 512 view directions, u16[512] -> row, b = bytes per
#              row (one bit per static part, lowest bit first), the rows: which parts can be seen
#              from each direction. Props (version 0): not used (a and b hold leftover memory).
#   static w[1]   the scene's vertex declaration for the part's vertex buffer
#   static "indices" (MaterialIndex: row, list): the row of extra list (list - 1), an "Element"
#              entry whose Index value is the part's element

BIG = 8.507059173023462e+37


def _bucket(rl, number):
    for k, item in enumerate(rl["six"]["items"]):
        count, first = item["w"][0], item["w"][1]
        if first <= number < first + count:
            return k
    return 0


def _visibility(rl):
    """(rows (n, bytes) uint8 array, lod list) of a car render list, or (None, None)."""
    lod = rl.get("lod_a")
    if not lod or not lod.get("_v") or not lod.get("u16", {}).get("items"):
        return None, None
    b = lod["b"]
    data = lod["bytes"]["data"]
    if not b or len(data) % b:
        return None, None
    return np.frombuffer(data, np.uint8).reshape(-1, b).copy(), lod


def show_everywhere(rl, number):
    """Marks static part `number` visible from every view direction."""
    rows, lod = _visibility(rl)
    if rows is None:
        return
    rows[:, number // 8] |= np.uint8(1 << (number % 8))
    lod["bytes"]["data"] = rows.tobytes()


def _insert_visibility(rl, number, total):
    """A new static part at `number` (of `total` after the insert): its bit set everywhere."""
    rows, lod = _visibility(rl)
    if rows is None:
        return
    bits = np.unpackbits(rows, axis=1, bitorder="little")[:, :total - 1]
    bits = np.insert(bits, number, 1, axis=1)
    b = (total + 7) // 8
    packed = np.packbits(bits, axis=1, bitorder="little")
    if packed.shape[1] < b:
        packed = np.pad(packed, ((0, 0), (0, b - packed.shape[1])))
    lod["b"] = b
    lod["bytes"]["data"] = packed[:, :b].tobytes()


def _extra_lists(rl):
    extra = rl.get("extra")
    return extra["items"] if isinstance(extra, dict) else (extra or [])


def _element_row(rl, record, element):
    """The (row, list) of the "Element" entry naming `element`, added if missing."""
    list_no = record["indices"]["b"]
    lists = _extra_lists(rl)
    if not 0 < list_no <= len(lists):
        raise PartsError("the render list has no element table")
    table = lists[list_no - 1]
    entry = next((i for i, t in enumerate(table["types"]) if t["effect"] == "Element"), None)
    if entry is None:
        raise PartsError("the render list has no Element entry")
    sets = table["values"]["sets"]
    for i, st in enumerate(sets):
        if st["type"] == entry and st["values"] and isinstance(st["values"][0], bytes) \
                and int.from_bytes(st["values"][0], "little") == element:
            return i, list_no
    sets.append({"type": entry, "values": [element.to_bytes(4, "little")]})
    table["values"]["total"] += table["types"][entry]["size"]
    return len(sets) - 1, list_no


def _values_table(rl):
    return rl["values"] if "values" in rl else rl["materials"]["values"]


def effect(part):
    """The effect that a part is drawn with, "" when it has none."""
    table = _values_table(part.rl)
    if part.blank is None and part.values >= len(table["sets"]):
        return ""
    values = part.blank if part.blank is not None else table["sets"][part.values]
    return part.rl["materials"]["types"][values["type"]]["effect"]


NOT_AT_ALL = (0x7F, 0x7F, 0x7F, 0)      # how far a corner gives way in a crash
VALUE_SIZE = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 4, 8: 4, 9: 4, 10: 4}
DENTS = ("g_DentTexture", "g_ScratchTexture")       # every part of a car has the same ones there
LIGHTING = "g_LocalSpaceSHNode"                     # the light around a car: only the game can fill it in


def packed(inputs):
    """(size, offsets) of the values of a pass: one behind the other (so it is in all of the game's 8,020 passes)."""
    at, offsets = 0, []
    for _name, kind, count in inputs:
        offsets.append(at)
        at += VALUE_SIZE[kind] * count
    return at, offsets


def _with_layout(raw, old, new, stride):
    """Vertex rows in another format: what both have is taken over, and what is new does nothing."""
    out = np.zeros((len(raw), stride), np.uint8)
    for e in new:
        there = find(old, e.usage, e.index)
        size = TYPE_SIZE[e.type]
        if there is not None and there.type == e.type:
            out[:, e.offset:e.offset + size] = raw[:, there.offset:there.offset + size]
        elif there is not None and there.type in (FLOAT3, FLOAT4, HALF2, HALF4) and e.type in (FLOAT3, FLOAT4, HALF2, HALF4):
            encode(out, e, decode(raw, there))
        elif e.usage == TEXCOORD and e.type in (HALF2, HALF4) and find(old, TEXCOORD) is not None:
            encode(out, e, decode(raw, find(old, TEXCOORD), 2))         # bumps and such lie where the picture lies
        elif e.usage == TEXCOORD and e.index == 2 and e.type == UBYTE4N:
            out[:, e.offset:e.offset + 4] = NOT_AT_ALL
        elif e.usage == TEXCOORD and e.index == 3 and e.type == UBYTE4N:
            normal = find(old, NORMAL)
            if normal is not None and normal.type == UBYTE4N:
                out[:, e.offset:e.offset + 4] = raw[:, normal.offset:normal.offset + 4]
        elif e.usage in COLORS:
            # cars: daylight as at a spot in the open; everything else: white
            out[:, e.offset:e.offset + 4] = (106, 127, 127, 127) if any(x.type == HALF4 and x.usage == POSITION for x in new) else 255
    return out


def write_tangents(raw, elements, triangles, group):
    """Fills in which way a picture lies on the surface, for effects with bumps. Props have it in texture coordinates 1,
    refracting effects in 2 and 3. As the game's own files have it: the direction of u, and that of v, turned around; the
    fourth byte of the first form is 255 where the picture isn't mirrored."""
    slots = [find(elements, TEXCOORD, i) for i in (1, 2, 3)]
    if group != "mesh" or not any(e is not None and e.type == UBYTE4N for e in slots) or not len(triangles):
        return
    pos, uv = decode(raw, find(elements, POSITION), 3).astype(float), decode(raw, find(elements, TEXCOORD), 2).astype(float)
    normal = decode(raw, find(elements, NORMAL), 3)
    tris = np.asarray(triangles, np.int64)
    p, t = pos[tris], uv[tris]
    e1, e2, d1, d2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    area = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    area = np.where(np.abs(area) < 1e-12, 1e-12, area)[:, None]
    along = []
    for v in ((e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / area, (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) / area):
        v = v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
        total = np.zeros((len(raw), 3))
        for corner in range(3):
            np.add.at(total, tris[:, corner], v)
        along.append(total / np.maximum(np.linalg.norm(total, axis=1, keepdims=True), 1e-9))
    straight = (np.cross(normal, along[0]) * along[1]).sum(1) >= 0
    for e, v in zip(slots, (along[0], along[0], along[1])):
        if e is not None and e.type == UBYTE4N:
            encode(raw, e, -v)
            raw[:, e.offset + 3] = np.where(straight, 255, 0) if e.index == 1 else 0


def _versions(item):
    """The version numbers of a record, for one more of its kind."""
    return {k: v for k, v in item.items() if k.startswith("_")}


def bends(recipe):
    """Whether an effect moves the part along with the car's bend points in a crash."""
    return recipe["group"] == "car" and any(usage == TEXCOORD and index == 4 for _s, _o, _t, _m, usage, index in recipe["decl"])


def can_bend(scene, part):
    return part.vb is not None and find(layout(vertex_buffer(scene, part.vb)), TEXCOORD, 4) is not None


def with_effect(scene, host, recipe, numbers=None):
    """A template for add_part() that is like the part `host`, but drawn with an effect that the model may lack: `recipe`
    is one of presets/recipes.json (tools/scan_recipes.py), of the group that the host's own effect belongs to. What the
    model needs for that effect is added to it: its name, its inputs, a vertex declaration and a vertex buffer.
    `numbers`: {input: values} to start with. The textures are the caller's business; until then they are number 0, only
    dents and scratches are those of the model's other parts, if they have any."""
    import copy
    rl = host.rl
    if host.kind != "static" or host.vb is None:
        raise PartsError("only a part of its own can get another effect")
    types, table = rl["materials"]["types"], _values_table(rl)
    host_main = table["sets"][host.values]

    def kinds_of(one):
        """(input, its number in the list of values) of a value set."""
        at = 0
        for el in types[one["type"]]["elements"]:
            yield el, at
            at += el["count"]

    # one stream per kind: 0 the vertices, 3 the tangents (none is stored), 1 the car's lighting or a person's bones.
    # The host's, or as another part has it
    streams = [next((st for rec in [host.record] + rl["static"]["items"] for st in rec["streams"] if st["w"][1] == kind), None)
               for kind in recipe["kinds"]]
    host_sets = [table["sets"][st["buffer"]["a"]] if st is not None else None for st in streams]

    def read_by_game(name, own=False):
        """What an input that the game fills in reads: as on the host, or (not `own`) on any part."""
        for one in [host_main] + [s for s in host_sets if s] + ([] if own else table["sets"]):
            for el, at in kinds_of(one):
                if el["name"] == name and el["type"] == 9 and one["values"]:
                    return el["count"], copy.deepcopy(one["values"][at:at + el["count"]])
        if name == LIGHTING and _extra_lists(rl):
            lists = _extra_lists(rl)
            for k, one in enumerate(lists[0]["values"]["sets"]):
                names = [x["name"] for x in lists[0]["types"][one["type"]]["elements"]]
                if names == ["VehicleSHNode"]:
                    return 1, [{"_v": 0, "a": k, "b": 1}]
        return None

    def dents(name):
        family = recipe["name"].lower().split("_")[:2]
        found = None
        for one in table["sets"]:
            for el, at in kinds_of(one):
                if el["name"] == name and el["type"] == 7 and one["values"]:
                    if types[one["type"]]["effect"].lower().split("_")[:2] == family:
                        return one["values"][at]
                    found = found or one["values"][at]
        return found

    # which form of each pass. A car's lighting pass has two: the one that reads only what this car has, the host's first.
    # A number that the game would change by itself stands still where the host has nothing that changes it
    forms, animated = [], recipe["group"] != "car"
    for choices, had in zip(recipe["passes"], host_sets):
        have = {el["name"]: el["type"] for el in types[had["type"]]["elements"]} if had else {}
        fits = [f for f in choices if all(t != 9 or read_by_game(n, animated) is not None for n, t, _c in f["inputs"])]
        if fits:
            form = max(fits, key=lambda f: sum(have.get(n) == t for n, t, _c in f["inputs"]))
        else:
            form = choices[0]
        inputs = []
        for name, t, count in form["inputs"]:
            found = read_by_game(name, animated) if t == 9 else None
            if t == 9 and found is None:
                if name in (LIGHTING, "g_mPalette"):
                    raise PartsError("the model lacks what the effect reads: " + ("its bones" if name == "g_mPalette" else "its light"))
                t, count = 6, 4
            inputs.append([name, t, found[0] if found else count])
        forms.append((form["named"], form["b"], inputs))

    # from here on the model changes
    effects = scene["scene"]["effects"]["items"]
    low = recipe["name"].lower()
    number = next((i for i, e in enumerate(effects) if e["name"].lower() == low), None)
    if number is None:
        number = len(effects)
        effects.append({**_versions(effects[0]), "name": recipe["name"]})

    def type_of(named, b, inputs):
        name = effects[number]["name"] if named else ""
        for i, t in enumerate(types):
            # (some cars list an effect twice, in small and in capital letters)
            if t["effect"].lower() == name.lower() and (not named or t["list"] == number) and [
                    [e["name"], e["type"], e["count"]] for e in t["elements"]] == inputs:
                return i
        size, offsets = packed(inputs)
        types.append({**_versions(types[0]), "effect": name,
                      "elements": [{"_v": 0, "name": n, "type": t, "count": c} for n, t, c in inputs],
                      "size": size, "align": 4 if inputs else 1, "offsets": offsets, "list": number if named else NULL, "b": b})
        return len(types) - 1

    record = copy.deepcopy(host.record)
    record["streams"] = []
    blank = None
    for i, ((named, b, inputs), st) in enumerate(zip(forms, streams)):
        if st is None:
            # no buffer: every stream but the first is like that in all of the game's models
            nothing = next((k for k, ref in enumerate(rl["vb"]["items"]) if ref[0] == NULL), None)
            if nothing is None:
                nothing = len(rl["vb"]["items"])
                rl["vb"]["items"].append([NULL, NULL])
            st = {**_versions(host.record["streams"][0]), "w": [nothing, recipe["kinds"][i], 0, 0], "buffer": {"_v": 0, "a": 0, "b": 0}}
        st = copy.deepcopy(st)
        record["streams"].append(st)
        kind, values = type_of(named, b, inputs), []
        for name, t, count in inputs:
            if t == 9:
                values += read_by_game(name, animated)[1]
            elif t == 7:
                values.append((dents(name) if name in DENTS else None) or bytes(4))
            elif t == 6 and i == 0:
                given = list((numbers or {}).get(name, ()))[:count]
                values += [np.float32(x).tobytes() for x in given + [0.0] * (count - len(given))]
            else:
                values += [bytes(VALUE_SIZE[t])] * count
        made = {"type": kind, "values": values}
        if i == 0:
            blank = made
            continue
        same = next((k for k, one in enumerate(table["sets"]) if one["type"] == kind and one["values"] == values), None)
        if same is None:
            same = len(table["sets"])
            table["sets"].append(made)
            table["total"] += types[kind]["size"]
        st["buffer"]["a"] = same

    # the vertex declaration, and a vertex buffer of that format
    decls = scene["scene"]["decls"]["items"]
    keys = ("stream", "offset", "type", "method", "usage", "index")
    decl = next((i for i, d in enumerate(decls) if [[e[k] for k in keys] for e in d["items"]] == recipe["decl"]), None)
    if decl is None:
        decl = len(decls)
        decls.append({**_versions(decls[0]), "items": [{**_versions(decls[0]["items"][0]), **dict(zip(keys, e))}
                                                       for e in recipe["decl"]]})
    wanted = [([t, method, usage, index], offset) for stream, offset, t, method, usage, index in recipe["decl"] if stream == 0]
    slot = None
    for i in range(len(rl["vb"]["items"])):
        ref = _ref(rl["vb"], i)
        if ref is not None:
            vb = vertex_buffer(scene, ref)
            if [(e["w"], o) for e, o in zip(vb["elements"], vb["offsets"])] == wanted:
                slot = i
                break
    old = vertex_buffer(scene, host.vb)
    if slot is None:
        buffers = scene["packages"][host.vb[0]]["levels"][0]["vb"]["items"]
        last_type, last_offset = wanted[-1][0][0], wanted[-1][1]
        buffers.append({**_versions(old), "tag": old["tag"], "stride": last_offset + TYPE_SIZE[last_type],
                        "elements": [{**_versions(old["elements"][0]), "w": w} for w, _o in wanted],
                        "offsets": [o for _w, o in wanted], "count": 0, "blob": {**old["blob"], "data": b""}})
        slot = len(rl["vb"]["items"])
        rl["vb"]["items"].append([host.vb[0], len(buffers) - 1])
    vb_ref = tuple(rl["vb"]["items"][slot])
    vb = vertex_buffer(scene, vb_ref)
    # solid, cut out or see-through: as the host is, where the game has this effect that way, else the usual one
    looks = [(states[:3] + [bytes.fromhex(states[3])] + states[4:], bucket) for states, bucket in recipe["looks"]]
    states, bucket = next((x for x in looks if x == (host.record["states"], _bucket(rl, host.number))), looks[0])
    record["w"][0], record["w"][1] = number, decl
    record["states"] = list(states)
    record["streams"][0]["w"][0] = slot
    raw = rows(old)[host.base:host.base + host.span]
    return replace(host, record=record, material=number, vb=vb_ref, base=0, blank=blank, bucket=bucket, group=recipe["group"],
                   vertices=_with_layout(raw, layout(old), layout(vb), vb["stride"]))


# ---- bones ---------------------------------------------------------------------------------------
#
# A corner of a person holds four numbers (texture coordinates 3) and four weights (texture coordinates 4, together 255, the
# largest first). The numbers count in the part's own list of bones: its input g_mPalette, whose values name entries of an
# extra list, each called like a bone. Checked over all 1,874 such parts of the game: no number goes beyond the list.

PALETTE = "g_mPalette"


def _palette(part):
    """(stream, value set, input) that holds the part's bones, or None."""
    types, sets = part.rl["materials"]["types"], _values_table(part.rl)["sets"]
    for st in part.record["streams"][1:]:
        if st["buffer"]["a"] < len(sets):
            one = sets[st["buffer"]["a"]]
            elements = types[one["type"]]["elements"]
            if len(elements) == 1 and elements[0]["name"] == PALETTE:
                return st, one, elements[0]
    return None


def _bone_name(rl, value):
    lists = _extra_lists(rl)
    if not 0 < value["b"] <= len(lists):
        return ""
    table = lists[value["b"] - 1]
    kind = table["types"][table["values"]["sets"][value["a"]]["type"]]
    return kind["elements"][0]["name"] if len(kind["elements"]) == 1 else ""


def bones(part):
    """The names of the bones that move the part's corners, in the order in which the corners count them."""
    found = _palette(part)
    return [_bone_name(part.rl, v) for v in found[1]["values"]] if found else []


def add_bones(part, wanted):
    """Puts more bones into the part's list. Returns those that the model doesn't have."""
    found = _palette(part)
    if found is None:
        return list(wanted)
    stream, one, element = found
    rl, known = part.rl, {}
    for k, table in enumerate(_extra_lists(rl), 1):
        for row, st in enumerate(table["values"]["sets"]):
            kind = table["types"][st["type"]]
            if kind["effect"] == "AnimatedParam" and len(kind["elements"]) == 1:
                known.setdefault(kind["elements"][0]["name"], {"_v": 0, "a": row, "b": k})
    new = [name for name in wanted if name in known and name not in bones(part)]
    if new:
        types, table = rl["materials"]["types"], _values_table(rl)
        old = types[one["type"]]
        count = element["count"] + len(new)
        size, offsets = packed([[PALETTE, 9, count]])
        kind = next((i for i, t in enumerate(types) if t["list"] == old["list"] and t["effect"] == old["effect"] and [
            (e["name"], e["count"]) for e in t["elements"]] == [(PALETTE, count)]), None)
        if kind is None:
            kind = len(types)
            types.append({**old, "elements": [{**element, "count": count}], "size": size, "offsets": offsets})
        table["sets"].append({"type": kind, "values": [dict(v) for v in one["values"]] + [dict(known[n]) for n in new]})
        table["total"] += size
        stream["buffer"]["a"] = len(table["sets"]) - 1
    return [name for name in wanted if name not in known]


def add_part(scene, template, element, vertices, lods):
    """Adds a static part drawn like `template` (same effect, vertex format, material values
    to start from, draw bucket) on `element`, with new geometry: `vertices` rows in the
    template's vertex format and per detail level the triangles (or None). Returns its record
    (find the part with `p.record is record`: adding a part renumbers the parts drawn after it)."""
    import copy
    if template.vb is None or template.kind != "static":
        raise PartsError("a new part needs a static template part with vertices")
    if not template.reaches(element):
        raise PartsError("a new part needs a template in the same group of elements")
    element -= template.first
    vertices = np.asarray(vertices, np.uint8)
    vb = vertex_buffer(scene, template.vb)
    if vertices.ndim != 2 or vertices.shape[1] != vb["stride"]:
        raise PartsError(f"vertices must be rows of {vb['stride']} bytes")
    if len(vertices) > 0xFFFF:
        raise PartsError(f"{len(vertices)} vertices in one part, at most 65535 fit")
    rl = template.rl
    rec = copy.deepcopy(template.record)

    # vertices at the end of the template's vertex buffer, strips at the end of its index buffer
    base = vb["count"]
    vb["blob"]["data"] = bytes(vb["blob"]["data"]) + vertices.tobytes()
    vb["count"] += len(vertices)
    rec["streams"][0]["w"][2] = base * vb["stride"]
    ib = index_buffer(scene, template.ib)
    strips, at = [], ib["count"]
    for level, r in enumerate(rec["ranges"]):
        tris = lods[min(level, len(lods) - 1)] if lods else None
        if tris is None or not len(tris):
            r["r"] = [at, 0, EMPTY_MIN, 0]
            continue
        tris = np.asarray(tris, np.int64)
        strip = make_indices(tris, template.primitive)   # the copied record keeps its primitive
        lo, hi = int(tris.min()), int(tris.max())
        r["r"] = [at, len(strip), lo, hi - lo + 1]
        strips.append(np.asarray(strip, np.uint16))
        at += len(strip)
    if strips:
        ib["blob"]["data"] = bytes(ib["blob"]["data"]) + np.concatenate(strips).tobytes()
    ib["count"] = at

    # its own material values (a copy of the template's, edited by the caller), its element
    table = _values_table(rl)
    types = rl["materials"]["types"]
    main = copy.deepcopy(template.blank if template.blank is not None else table["sets"][template.values])
    table["sets"].append(main)
    table["total"] += types[main["type"]]["size"]
    rec["streams"][0]["buffer"]["a"] = len(table["sets"]) - 1
    rec["w"][4] = (element & 0xFFFF) | (template.flags << 16)
    row, list_no = _element_row(rl, rec, element)
    rec["indices"]["a"], rec["indices"]["b"] = row, list_no
    # the lighting pass of a part on the same element, if one uses the same entry
    for k, st in enumerate(rec["streams"][1:], 1):
        want = table["sets"][st["buffer"]["a"]]["type"]
        for other in rl["static"]["items"]:
            if (other["w"][4] & 0xFFFF) == element and len(other["streams"]) > k:
                cand = other["streams"][k]["buffer"]["a"]
                if table["sets"][cand]["type"] == want:
                    st["buffer"]["a"] = cand
                    break

    # into the template's draw bucket, with its box and visibility
    statics = rl["static"]["items"]
    bucket = _bucket(rl, template.number) if template.bucket is None else template.bucket
    six = rl["six"]["items"]
    number = six[bucket]["w"][1] + six[bucket]["w"][0] if six else len(statics)
    statics.insert(number, rec)
    for k, item in enumerate(six):
        if k == bucket:
            item["w"][0] += 1
        elif item["w"][1] >= number and k > bucket:
            item["w"][1] += 1
    box = copy.deepcopy(rl["bounds_a"]["items"][template.number])
    pos_el = find(layout(vb), POSITION)
    if pos_el is not None and len(vertices):
        pos = decode(vertices, pos_el, 3)
        lo, hi = pos.min(0), pos.max(0)
        box["box"] = [float(x) for x in lo] + [float(x) for x in hi] + [-BIG, BIG]
        _grow(rl["cull"]["bounds"]["box"], lo, hi)
        parent = rl["cull"]["node"]["parent"]
        if template.package >= 0 and parent[0] != NULL:
            objs = scene["packages"][template.package]["levels"][0]["objects"]["items"]
            if parent[1] < len(objs) and objs[parent[1]] and objs[parent[1]].get("class", "").endswith("CullNode"):
                _grow(objs[parent[1]]["body"]["bounds"]["box"], lo, hi)
    rl["bounds_a"]["items"].insert(number, box)
    _insert_visibility(rl, number, len(statics))
    return rec


def remove_part(part):
    """Stops drawing a part (every level's range emptied); its record stays."""
    for r in part.record["ranges"]:
        r["r"] = [r["r"][0], 0, EMPTY_MIN, 0]
    part.lods = [list(r["r"]) for r in part.record["ranges"]]


def fill_empty(scene):
    """Puts a few zeros into every vertex and index buffer that holds nothing; returns how many.

    rebuild() leaves a buffer empty when the last part drawn from it is gone. Blur asks Direct3D
    for a buffer of the stored size, Direct3D refuses a size of zero, and the game stops as soon
    as it shows the model (none of its own models has an empty buffer). Nothing draws the zeros
    and every buffer keeps its number. Call it last: a part added afterwards would go behind them
    and leave a gap in the index buffer."""
    filled = 0
    for package in scene["packages"]:
        for level in package["levels"]:
            for kind in ("vb", "ib"):
                for buffer in (level.get(kind) or {}).get("items", []):
                    if buffer["count"]:
                        continue
                    size = buffer["stride"] if kind == "vb" else INDEX_SIZE[buffer["format"]]
                    buffer["count"] = SMALLEST
                    buffer["blob"]["data"] = bytes(SMALLEST * size)
                    filled += 1
    return filled


def templates(scene, effect):
    """Static parts drawn with `effect` (any case), best templates first: drawn up close,
    with a vertex buffer."""
    low = effect.lower()
    out = []
    for p in parts(scene):
        if p.kind != "static" or p.vb is None:
            continue
        table = _values_table(p.rl)
        if p.values >= len(table["sets"]):
            continue
        mt = p.rl["materials"]["types"][table["sets"][p.values]["type"]]
        if mt["effect"].lower() == low:
            near = p.rl["bounds_a"]["items"][p.number]["box"][6] <= 1.0 if p.number < len(p.rl["bounds_a"]["items"]) else True
            out.append((not near, p.number, p))
    return [p for _, _, p in sorted(out, key=lambda t: (t[0], t[1]))]


def effects_in(scene):
    """The effects the model's static parts are drawn with (names as stored)."""
    names = []
    for p in parts(scene):
        if p.kind != "static":
            continue
        table = _values_table(p.rl)
        if p.values < len(table["sets"]):
            name = p.rl["materials"]["types"][table["sets"][p.values]["type"]]["effect"]
            if name and name not in names:
                names.append(name)
    return names
