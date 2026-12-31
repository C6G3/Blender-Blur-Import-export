"""The list of parts of a model: new ones, other names, another part to hang on, another zero point.

What a model file says about its parts, in five places:

    StrTab    the names
    Element   the list (104 bytes each, see model.read_elements): place, box, name, what it hangs on, the first part below
              it, the next one beside it, and a mark ("tag")
    Models    the list cut into groups; parts count from the beginning of their group (model.read_groups)
    Scene     everything drawn says to which part it belongs, by that number
    Coll      a body for every part with a mark, at the place of that part, found by the mark that both carry

Checked over all 1,744 models of the game: every group lists its parts in one fixed order (_listed), every part with a mark
has its body, and every body stands where its part stands. restructure() keeps to all of that.
"""

import struct

import numpy as np

from . import chunks, collision, model, parts, scene

NOTHING = 0xFFFFFFFF
MARK = 0xC0000000                       # the marks of parts count up from here
VERSION = 7                             # of the collision data, from which on a body's words are where they are read here
AT_MARK, AT_CENTRE = 32, 36             # bytes into a collision object: its mark, its centre of mass
BOX = 0.05                              # metres; the box of a part until something is drawn in it
OPEN = 8.507059173023462e+37            # what stands in the box of a part that draws nothing

ELEMENT = np.dtype([("zero", "<u4"), ("rotation", "<f4", (3, 3)), ("position", "<f4", 3), ("box", "<f4", (2, 3)),
                    ("name", "<u4"), ("number", "<u4"), ("parent", "<i4"), ("child", "<i4"), ("next", "<i4"),
                    ("unknown", "<u4"), ("tag", "<u4")])
GROUP = np.dtype([("rotation", "<f4", (3, 3)), ("position", "<f4", 3), ("box", "<f4", (2, 3)), ("name", "<u4"),
                  ("index", "<u4"), ("count", "<u4"), ("first", "<u4"), ("parent", "<i4"), ("child", "<i4"), ("next", "<i4")])
HEADER = np.dtype([("numbers", "<u4", 4), ("box", "<f4", (2, 3))])


class TreeError(Exception):
    pass


class New:
    """A part to add: its name, what it hangs on (a number in the file's list, or another New), and its place in the model:
    three rows of a rotation, and where its zero point is (Blur's axes)."""

    def __init__(self, name, parent, rotation=None, position=(0, 0, 0)):
        self.name, self.parent, self.position = name, parent, position
        self.rotation = np.eye(3) if rotation is None else np.asarray(rotation, float).reshape(3, 3)


def _table(data, name):
    root = chunks.parse(data)
    mdl = root.child("MdlDat") if root else None
    table = mdl.child(name) if mdl else None
    if table is None:
        raise TreeError(f"the file has no {name} table")
    return [root, mdl, table]


def _put(data, name, content):
    return chunks.replace_payload(data, _table(data, name), content)


def _read(data, name, kind):
    return np.frombuffer(bytes(_table(data, name)[-1].payload(data)), kind).copy()


def _listed(tree):
    """The parts in the order of the game's files: first all that hang on nothing; then, again and again, the last one of
    the list that hasn't had its turn gives all that hang on it. tree: [(part, what it hangs on)]"""
    below = {}
    for part, parent in tree:
        below.setdefault(parent, []).append(part)
    listed, waiting = list(below.get(None, [])), list(below.get(None, []))
    while waiting:
        found = below.get(waiting.pop(), [])
        listed += found
        waiting += found
    if len(listed) != len(tree):
        raise TreeError("some parts hang on each other in a circle")
    return listed


def restructure(data, added=(), names=None, parents=None, places=None, carried=()):
    """The file with another list of parts. added: [New]; names: {number: new name}; parents: {number: number, New or None};
    places: {number: where its zero point is now}: what is drawn and what is solid stays where it is in the model, but of the
    parts in `carried` it goes along. Numbers are rows of the file's list. Returns (data, {old number: new number}, {New: its number})."""
    names, parents, places = dict(names or {}), dict(parents or {}), dict(places or {})
    rows, groups, header = _read(data, "Element", ELEMENT), _read(data, "Models", GROUP), _read(data, "Header", HEADER)
    total = len(rows)
    if not (added or names or parents or places):
        return data, {n: n for n in range(total)}, {}
    group_of = np.zeros(total, int)
    for g, one in enumerate(groups):
        group_of[one["first"]:one["first"] + one["count"]] = g
    hangs = {}
    for n in range(total):
        above = int(rows["parent"][n])
        hangs[n] = above + int(groups["first"][group_of[n]]) if above >= 0 else None
    main = int(np.argmax(groups["count"]))

    def group(part):
        while isinstance(part, New):
            part = part.parent
        return main if part is None else int(group_of[part])

    for n, above in parents.items():
        if above is not None and group(above) != group_of[n]:
            raise TreeError(f"{_name(data, n)} can't hang on a part of another group of the model")
        hangs[n] = above
    for new in added:
        hangs[new] = new.parent

    # the new order, group by group
    order, sizes = [], []
    for g in range(len(groups)):
        mine = [(part, above) for part, above in hangs.items() if group(part) == g]
        listed = _listed(mine)
        order += listed
        sizes.append(len(listed))
    number = {part: n for n, part in enumerate(order)}
    firsts = np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(int)
    tags = rows["tag"][rows["tag"] != NOTHING]
    last_tag = int(tags.max()) if len(tags) else MARK
    marks = {new: MARK | (last_tag + 1 + i & 0xFFFFFF) for i, new in enumerate(added)}

    # from the end of the file to its beginning, so that every step finds its place unmoved
    data = _bodies(data, added, marks, {int(rows["tag"][n]): (place if n in carried else rows["position"][n], place)
                                        for n, place in places.items()})
    data = _drawn(data, rows, groups, group_of, number, firsts, {n: place for n, place in places.items() if n not in carried})
    texts, spelled = _with_names(data, [*names.values(), *(new.name for new in added)])
    spelled = dict(zip([*names, *added], spelled))
    out = np.zeros(len(order), ELEMENT)
    for part, n in number.items():
        row = out[n]
        if isinstance(part, New):
            row["rotation"], row["position"], row["box"] = part.rotation, part.position, [[-BOX] * 3, [BOX] * 3]
            row["unknown"], row["tag"] = NOTHING, marks[part]
        else:
            out[n] = rows[part]
            if part in places:
                shift = 0 if part in carried else _shift(rows[part], places[part])
                row["position"] = places[part]
                if sizes[group(part)] == 1:             # a bend point is a group of its own, at the same place
                    groups["position"][group(part)] = places[part]
                if abs(row["box"]).max() < OPEN / 2:
                    row["box"] = row["box"] + shift
        row["name"] = spelled.get(part, row["name"])
        first = firsts[group(part)]
        row["number"] = n - first
        above = hangs[part]
        row["parent"] = number[above] - first if above is not None else -1
        row["child"] = row["next"] = -1
    for g, first in enumerate(firsts):
        last_below = {}
        for n in range(first, first + sizes[g]):
            above = int(out["parent"][n])
            if above in last_below:
                out["next"][last_below[above]] = n - first
            elif above >= 0:
                out["child"][first + above] = n - first
            last_below[above] = n
    groups["count"], groups["first"] = sizes, firsts
    header["numbers"][0][2] = len(order)
    data = _put(data, "Element", out.tobytes())
    data = _put(data, "Models", groups.tobytes())
    data = _put(data, "StrTab", texts)
    data = _put(data, "Header", header.tobytes())
    return data, {n: number[n] for n in range(total)}, {new: number[new] for new in added}


def _name(data, number):
    return model.read_elements(data, chunks.parse(data))[number].name


def _shift(row, place):
    """How far everything of a part moves in the part's own space when its zero point goes to `place`."""
    return (np.asarray(row["position"], float) - np.asarray(place, float)) @ np.asarray(row["rotation"], float).T


def _with_names(data, more):
    """(the table of names with more at its end, their numbers)"""
    table = bytes(_table(data, "StrTab")[-1].payload(data))
    count, = struct.unpack_from("<I", table)
    starts = list(struct.unpack_from(f"<{count}I", table, 4))
    pool = table[8 + 4 * count:]
    numbers = []
    for name in more:
        numbers.append(len(starts))
        starts.append(len(pool))
        pool += name.encode("latin-1", "replace") + b"\0"
    return struct.pack(f"<{len(starts) + 2}I", len(starts), *starts, len(pool)) + pool, numbers


def _drawn(data, rows, groups, group_of, number, firsts, places):
    """The scene with the new number of every part, and with what moved ones draw where it was."""
    path = chunks.find_path(chunks.parse(data), "Scene")
    if not path:
        return data
    sc = scene.read(data, path[-1].payload_offset, path[-1].offset + path[-1].size)
    sc["groups"] = [(int(g["first"]), int(g["count"])) for g in groups]
    if places:
        _move_drawn(sc, rows, places)
    for _package, rl in parts.render_lists(sc):
        first, count = parts._group(sc, rl)
        g = int(group_of[first]) if first < len(group_of) else 0

        def renumbered(old):
            row = first + old
            if row >= len(group_of) or old >= count:
                return old
            return number[row] - int(firsts[g])

        for kind in ("static", "geometry"):
            for record in (rl.get(kind) or {}).get("items", []):
                old = record["w"][4]
                record["w"][4] = old & ~0xFFFF | renumbered(old & 0xFFFF)
        for table in parts._extra_lists(rl):
            for entry in table["values"]["sets"]:
                if table["types"][entry["type"]]["effect"] == "Element":
                    entry["values"][0] = renumbered(int.from_bytes(entry["values"][0], "little")).to_bytes(4, "little")
    return chunks.replace_payload(data, path, scene.write(sc))


def _move_drawn(sc, rows, places):
    shifts = {n: _shift(rows[n], place) for n, place in places.items()}
    every = [p for p in parts.parts(sc) if p.vb is not None]
    corners = {}                        # vertex buffer -> which element its vertices belong to
    for p in every:
        owner = corners.setdefault(p.vb, np.full(parts.vertex_buffer(sc, p.vb)["count"], -1))
        span = owner[p.base:p.base + p.span]
        if any(n in shifts and n != p.element or p.element in shifts and n != p.element for n in np.unique(span) if n >= 0):
            raise TreeError("a part that shares its corners with another one can't get another zero point")
        span[:] = p.element
    for ref, owner in corners.items():
        vb = parts.vertex_buffer(sc, ref)
        raw, pos = parts.rows(vb).copy(), parts.find(parts.layout(vb), parts.POSITION)
        for n, shift in shifts.items():
            mine = owner == n
            if pos is not None and mine.any():
                some = raw[mine]
                parts.encode(some, pos, parts.decode(some, pos, 3) + shift)
                raw[mine] = some
        vb["blob"]["data"] = raw.tobytes()
    for p in every:
        if p.element in shifts and p.kind == "static" and p.number < len(p.rl["bounds_a"]["items"]):
            box = p.rl["bounds_a"]["items"][p.number]["box"]
            if max(abs(x) for x in box[:6]) < OPEN / 2:
                box[:6] = [float(x) for x in np.asarray(box[:6]) + np.tile(shifts[p.element], 2)]
                parts._grow(p.rl["cull"]["bounds"]["box"], box[:3], box[3:6])


def _bodies(data, added, marks, moved):
    """The collision data with an empty body for every added part, and the bodies of moved ones at their new place. moved:
    {mark: (old place, new place)}"""
    path = chunks.find_path(chunks.parse(data), "Coll")
    if not path or not (added or moved):
        return data
    start, end = path[-1].payload_offset, path[-1].offset + path[-1].size
    if data[start:start + 4] != b"Head":
        return data
    if struct.unpack_from("<I", data, start + 4)[0] < VERSION:
        raise TreeError("the collision data of this model is of an old kind that this add-on can't add to")
    objects = collision.read(data, start, end)
    out = bytearray(data[start:end])
    for body in objects:
        if body["handle"] in moved:
            old, new = (np.asarray(x, float) for x in moved[body["handle"]])
            struct.pack_into("<3f", out, body["_place"] - start, *new)
            struct.pack_into("<3f", out, body["_at"] - start + AT_CENTRE, *(np.asarray(body["centre"]) + old - new))
    if added:
        empty = next((b for b in objects if b["type"] == 7 and [s["type"] for s in b["shapes"]] == [0]
                      and not b["shapes"][0]["vertices"]), None)
        pattern = bytes(out[empty["_at"] - start:empty["_end"] - start]) if empty is not None else EMPTY_BODY
        after = (max(b["_end"] for b in objects) if objects else start + 8) - start
        made = b""
        for new in added:
            body = bytearray(pattern)
            struct.pack_into("<I", body, AT_MARK, marks[new])
            struct.pack_into("<3f", body, AT_CENTRE, 0, 0, 0)
            struct.pack_into("<12f", body, len(body) - 84, *new.position, *np.asarray(new.rotation).ravel())
            made += bytes(body)
        out[after:after] = made
    return chunks.replace_payload(data, path, bytes(out))


EMPTY_BODY = bytes.fromhex(         # the usual body of a part that isn't solid: 2,400 of them are like this
    "07000000000000000ad7233c000000000000000000000000010000000000803f000000000000000000000000000000000100"
    "00000000000001000000ffffffff00000000000000000ad7233c000000000000000000000000010000000000000000000000"
    "0000000000000000000000000100000000000000000000000000000000000000000000000000000000000000000000000000"
    "0000000000000000000000000000000000000000803f0000000000000000000000000000803f000000000000000000000000"
    "0000803f00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000")


def fit_boxes(data, numbers=None, anew=False):
    """The file with the boxes of these parts (all: None) around what they draw and what is solid of them, and the boxes of
    the groups and of the model around those. By its box the game leaves a part out when it isn't in view. anew: it is another
    car now, so what draws nothing any more gets a small box inside it, and nothing stays as large as it was."""
    rows, groups, header = _read(data, "Element", ELEMENT), _read(data, "Models", GROUP), _read(data, "Header", HEADER)
    root = chunks.parse(data)
    path = chunks.find_path(root, "Scene")
    sc = scene.read(data, path[-1].payload_offset, path[-1].offset + path[-1].size)
    sc["groups"] = [(int(g["first"]), int(g["count"])) for g in groups]
    boxes = {}

    def around(n, points):
        points = np.asarray(points, float).reshape(-1, 3)
        if len(points) and n < len(rows):
            low, high = boxes.get(n, (np.full(3, np.inf), np.full(3, -np.inf)))
            boxes[n] = np.minimum(low, points.min(0)), np.maximum(high, points.max(0))

    for p in parts.parts(sc):
        if p.kind == "static" and p.span and p.number < len(p.rl["bounds_a"]["items"]):
            box = p.rl["bounds_a"]["items"][p.number]["box"][:6]
            if max(abs(x) for x in box) < OPEN / 2:
                around(p.element, box)
    coll = chunks.find_path(root, "Coll")
    if coll and data[coll[-1].payload_offset:coll[-1].payload_offset + 4] == b"Head":
        marked = {int(tag): n for n, tag in enumerate(rows["tag"]) if tag != NOTHING}
        for body in collision.read(data, coll[-1].payload_offset, coll[-1].offset + coll[-1].size):
            if any(shape["type"] not in (0, 3) for shape in body.get("shapes", [])) and body["handle"] in marked:
                around(marked[body["handle"]], rows["box"][marked[body["handle"]]])     # boxes and such: as it was, or more
            for shape in body.get("shapes", []):
                if body["handle"] in marked and shape["type"] == 3:
                    turned = np.asarray(shape["vertices"]) @ np.asarray(shape["rotation"]).reshape(3, 3) + shape["position"]
                    around(marked[body["handle"]], turned + np.asarray(body["centre"]))
    changed = False
    if anew and boxes:
        placed = np.array([boxes[n] + rows["position"][n] for n in boxes])
        low, high = placed[:, 0].min(0), placed[:, 1].max(0)
        room = (high - low) * 0.3
        for n, row in enumerate(rows):
            if n not in boxes and abs(row["box"]).max() < OPEN / 2 and np.ptp(row["box"], axis=0).max() > 2 * BOX + 1e-3:
                middle = np.clip(row["box"].mean(0) + row["position"], low + room, high - room) - row["position"]
                boxes[n] = middle - BOX / 2, middle + BOX / 2
    for n in range(len(rows)) if numbers is None else numbers:
        if n in boxes and not np.allclose(rows["box"][n], boxes[n], atol=2e-3):
            rows["box"][n] = boxes[n]
            changed = True
    if not changed:
        return data
    for g in groups:
        low, high = np.full(3, np.inf), np.full(3, -np.inf)
        for row in rows[g["first"]:g["first"] + g["count"]]:
            if abs(row["box"]).max() < OPEN / 2:
                corners = np.array([[row["box"][i][0], row["box"][j][1], row["box"][k][2]]
                                    for i in (0, 1) for j in (0, 1) for k in (0, 1)]) @ row["rotation"] + row["position"]
                low, high = np.minimum(low, corners.min(0)), np.maximum(high, corners.max(0))
        if np.isfinite(low).all():
            keep = not anew and abs(g["box"]).max() < OPEN / 2
            g["box"] = np.minimum(g["box"][0], low) if keep else low, np.maximum(g["box"][1], high) if keep else high
    there = groups["box"][np.abs(groups["box"]).max((1, 2)) < OPEN / 2]
    if len(there):
        header["box"][0] = there[:, 0].min(0), there[:, 1].max(0)
    data = _put(data, "Element", rows.tobytes())
    data = _put(data, "Models", groups.tobytes())
    return _put(data, "Header", header.tobytes())
