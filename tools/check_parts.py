"""Checks blur/parts.py on every .model in Blur's archives.

    python tools/check_parts.py <game folder> [path to 26Viewer/tools/research]

For each model, every part is "edited" with its own geometry (its vertices and
its triangles, decoded from the file), the buffers are rebuilt, the scene is
written, put back into the model and read again. A model passes when every
part then draws the same triangles with the same vertex bytes at every level
of detail. Then every part on its smallest vertex buffer is removed: no buffer
may be left with nothing in it (the game stops at one), and the other parts
still draw the same. Also checks the strip maker on random triangle lists.
"""

import collections
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from blur import chunks, parts, scene  # noqa: E402


def drawn(s, p, lod):
    """(vertex rows per triangle corner) of part p at level lod, as a sorted array of bytes."""
    start, count, lo, n = p.lods[lod]
    if not count:
        return []   # nothing drawn (an unused level, or only degenerate triangles: same thing)
    ib = np.frombuffer(parts.index_buffer(s, p.ib)["blob"]["data"], np.uint16)
    tris = parts.triangles(ib[start:start + count], p.primitive)
    raw = parts.rows(parts.vertex_buffer(s, p.vb))
    corners = raw[tris + p.base]                       # (t, 3, stride)
    # a triangle as its corners' bytes, rotated to start at the smallest corner
    flat = [tuple(bytes(c) for c in t) for t in corners]
    canon = [min(t[i:] + t[:i] for i in range(3)) for t in flat]
    return sorted(canon)


def edit_of(s, p):
    raw = parts.rows(parts.vertex_buffer(s, p.vb))
    span = p.span
    lods = []
    ib = np.frombuffer(parts.index_buffer(s, p.ib)["blob"]["data"], np.uint16)
    for start, count, lo, n in p.lods:
        lods.append(parts.triangles(ib[start:start + count], p.primitive) if count else None)
    return parts.Edit(raw[p.base:p.base + span].copy(), lods)


def empty_buffers(s):
    return sum(not buffer["count"] for package in s["packages"] for level in package["levels"]
               for kind in ("vb", "ib") for buffer in (level.get(kind) or {}).get("items", []))


def check_removed(data, path):
    """Everything on the smallest vertex buffer removed, as deleting those meshes in Blender does."""
    s = scene.read(data, path[-1].payload_offset, path[-1].offset + path[-1].size)
    if empty_buffers(s):
        return "the original has a buffer with nothing in it"
    ps = [p for p in parts.parts(s) if p.vb is not None]
    ref = min((p.vb for p in ps), key=lambda r: (parts.vertex_buffer(s, r)["count"], r))
    stride = parts.vertex_buffer(s, ref)["stride"]
    gone = {p.key for p in ps if p.vb == ref}
    before = {p.key: [drawn(s, p, i) for i in range(len(p.lods))] for p in ps if p.key not in gone}
    parts.rebuild(s, {key: parts.Edit(np.zeros((0, stride), np.uint8), [None]) for key in gone})
    if not parts.fill_empty(s):
        return "nothing became empty"
    new = chunks.replace_payload(data, path, scene.write(s))
    path2 = chunks.find_path(chunks.parse(new), "Scene")
    s2 = scene.read(new, path2[-1].payload_offset, path2[-1].offset + path2[-1].size)
    if empty_buffers(s2):
        return "a buffer is left with nothing in it"
    for p in parts.parts(s2):
        if p.key in gone and any(count for _start, count, _lo, _n in p.lods):
            return f"part {p.key} was removed but still draws"
        for i, tris in enumerate(before.get(p.key, [])):
            if drawn(s2, p, i) != tris:
                return f"part {p.key} level {i} draws differently after others were removed"
    return None


def check(data):
    root = chunks.parse(data)
    path = chunks.find_path(root, "Scene") if root else []
    if not path:
        return "no scene"
    s = scene.read(data, path[-1].payload_offset, path[-1].offset + path[-1].size)
    ps = [p for p in parts.parts(s) if p.vb is not None]
    if not ps:
        return None
    before = {p.key: [drawn(s, p, i) for i in range(len(p.lods))] for p in ps}
    edits = {p.key: edit_of(s, p) for p in ps}
    parts.rebuild(s, edits)
    new = chunks.replace_payload(data, path, scene.write(s))
    root2 = chunks.parse(new)
    path2 = chunks.find_path(root2, "Scene")
    s2 = scene.read(new, path2[-1].payload_offset, path2[-1].offset + path2[-1].size)
    if s2["_end"] != path2[-1].offset + path2[-1].size:
        return "scene doesn't end with its chunk"
    if [c.name for c in root2.children] != [c.name for c in root.children]:
        return "chunk tree changed"
    after = {p.key: p for p in parts.parts(s2)}
    for key, old in before.items():
        p = after[key]
        for i, tris in enumerate(old):
            if drawn(s2, p, i) != tris:
                return f"part {key} level {i} draws differently"
    return check_removed(data, path)


def check_strips(rng):
    for _ in range(300):
        n = rng.integers(3, 40)
        tris = rng.integers(0, n, size=(rng.integers(1, 60), 3))
        tris = tris[(tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])]
        got = parts.strip_triangles(parts.make_strip(tris))
        canon = lambda t: sorted(min(tuple(x[i:]) + tuple(x[:i]) for i in range(3)) for x in t.tolist())
        if canon(got) != canon(tris):
            return f"strip of {tris.tolist()} draws {got.tolist()}"
    return None


def main():
    why = check_strips(np.random.default_rng(1))
    print("strips:", why or "ok")
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    game = sys.argv[1]
    research = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), "..", "..",
                                                                     "26Viewer", "tools", "research")
    sys.path.insert(0, research)
    import blur_pak

    fails, examples, total = collections.Counter(), {}, 0
    for name in ("root.pak", "boot.pak"):
        f, version, entries = blur_pak.parse(os.path.join(game, "cache", name))
        for entry in entries:
            if not entry[0].lower().endswith(".model"):
                continue
            total += 1
            try:
                why = check(blur_pak.read(f, version, entry))
            except (parts.PartsError, scene.SceneError) as e:
                why = f"{type(e).__name__}: {e}"
            if why:
                key = why.split(" part ")[0][:60] if "part" in why else why[:60]
                fails[key] += 1
                examples.setdefault(key, (entry[0], why))
    print(f"{total - sum(fails.values())} of {total} models rebuilt with the same drawing")
    for key, n in fails.most_common():
        print(f"  {n} x {key}\n      e.g. {examples[key][0]}: {examples[key][1]}")


if __name__ == "__main__":
    main()
