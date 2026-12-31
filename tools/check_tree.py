"""Adds parts to every model of the game, renames, hangs elsewhere, moves zero points, and checks what comes out.

    python tools/check_tree.py <game folder> [26Viewer/tools/research]

What is drawn has to stay where it is in the model, to the exactness of the stored numbers. No Blender needed.
"""

import collections
import os
import sys

import numpy as np

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, REPO)
from blur import chunks, collision, model, parts, scene, tree  # noqa: E402


def files(game, research):
    sys.path.insert(0, research)
    import blur_pak

    for pak in ("root.pak", "boot.pak"):
        f, version, entries = blur_pak.parse(os.path.join(game, "cache", pak))
        for entry in entries:
            if entry[0].lower().endswith(".model"):
                yield entry[0].replace("\\", "/").lower().lstrip("/"), blur_pak.read(f, version, entry)


def seen(data):
    """(what each part of the scene draws, where in the model: {part key: (name of its element, corners)}, the solid ones)"""
    root = chunks.parse(data)
    elements, path = model.read_elements(data, root), chunks.find_path(root, "Scene")
    sc = scene.read(data, path[-1].payload_offset, path[-1].offset + path[-1].size)
    sc["groups"] = model.read_groups(data, root)
    drawn = {}
    for p in parts.parts(sc):
        if p.vb is None or p.element >= len(elements):
            continue
        vb = parts.vertex_buffer(sc, p.vb)
        e = elements[p.element]
        pos = parts.decode(parts.rows(vb)[p.base:p.base + p.span], parts.find(parts.layout(vb), parts.POSITION), 3)
        drawn[p.key] = (e.name, pos @ np.reshape(e.rotation, (3, 3)) + np.array(e.position))
    solid = {}
    coll = chunks.find_path(root, "Coll")
    if coll and data[coll[-1].payload_offset:coll[-1].payload_offset + 4] == b"Head":
        marked = {e.tag: e for e in elements}
        for body in collision.read(data, coll[-1].payload_offset, coll[-1].offset + coll[-1].size):
            e = marked.get(body["handle"])
            if e is not None:
                solid[e.name] = (np.add(body["position"], body["centre"]), np.allclose(body["position"], e.position, atol=1e-3))
    return elements, drawn, solid


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    research = sys.argv[2] if len(sys.argv) > 2 else os.path.join(REPO, "..", "26Viewer", "tools", "research")
    count, boxes, wrong, refused = 0, 0, [], collections.Counter()
    for path, data in files(sys.argv[1], research):
        root = chunks.parse(data)
        if not chunks.find_path(root, "Scene") or not model.read_elements(data, root):
            continue
        count += 1
        boxes += tree.fit_boxes(data) == data
        elements, drawn, solid = seen(data)
        groups = model.read_groups(data, root)
        first, size = max(groups, key=lambda g: g[1])
        low = first + size // 2
        new = tree.New("e_Extra_1", low, position=(0.5, 0.25, -1))
        below = tree.New("e_Extra_2", new, position=(0.5, 0.5, -1))
        last = first + size - 1
        places = {low: (0.1, 0.2, 0.3)}
        parents = {last: first} if size > 2 else {}
        try:
            out, moved, made = tree.restructure(data, [new, below], {first: "renamed_part"}, parents, places)
        except tree.TreeError as e:
            refused[str(e)] += 1
            continue
        now, drawn2, solid2 = seen(out)
        problems = []
        if len(now) != len(elements) + 2 or now[made[new]].name != "e_Extra_1" or now[made[below]].parent != made[new]:
            problems.append("the added parts aren't there")
        if now[moved[first]].name != "renamed_part" or not np.allclose(now[moved[low]].position, places[low]):
            problems.append("name or place")
        for n, e in enumerate(elements):
            q = now[moved[n]]
            above = parents.get(n, e.parent)
            if q.tag != e.tag or (n != first and q.name != e.name) or q.parent != (moved[above] if above >= 0 else -1):
                problems.append(f"{e.name} isn't what it was")
        for key, (name, where) in drawn.items():
            name2, where2 = drawn2[key]
            if name2 != (name if name != elements[first].name else "renamed_part") or len(where) != len(where2) or (
                    len(where) and np.abs(where - where2).max() > 6e-3 * max(1, np.abs(where).max() / 8)):
                problems.append(f"{name} is drawn elsewhere: {np.abs(where - where2).max() if len(where) == len(where2) else '?'}")
        for name, (where, _at) in solid.items():
            name = name if name != elements[first].name else "renamed_part"
            if name not in solid2 or not np.allclose(solid2[name][0], where, atol=1e-3) or not solid2[name][1]:
                problems.append(f"the body of {name} is elsewhere")
        if problems:
            wrong.append(f"{path}: {'; '.join(sorted(set(problems))[:4])}")
    for line in wrong[:25]:
        print("FAIL", line)
    print("refused:", dict(refused))
    print(f"{count} models, {len(wrong)} wrong; the boxes of {boxes} untouched ones are as this add-on would have them")
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
