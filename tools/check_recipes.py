"""Gives every model of the game every effect that goes with its parts, and reads the result back.

    python tools/check_recipes.py <game folder> [26Viewer/tools/research]

Each effect gets one part of a single triangle, on the element of a part that is there. No Blender needed.
"""

import collections
import json
import os
import sys

import numpy as np

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from blur import parts, scene  # noqa: E402
from scan_recipes import models  # noqa: E402

KEYS = ("stream", "offset", "type", "method", "usage", "index")


def drawn(sc):
    """What each part draws: its effect, element and indices, whatever its number is."""
    out = []
    for p in parts.parts(sc):
        indices = parts.index_buffer(sc, p.ib)["blob"]["data"]
        size = parts.INDEX_SIZE[parts.index_buffer(sc, p.ib)["format"]]
        rows = b"" if p.vb is None else parts.rows(parts.vertex_buffer(sc, p.vb))[p.base:p.base + p.span].tobytes()
        out.append((parts.effect(p), p.element, tuple(bytes(indices[s * size:(s + n) * size]) for s, n, _m, _c in p.lods), rows))
    return sorted(out)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    research = sys.argv[2] if len(sys.argv) > 2 else os.path.join(REPO, "..", "26Viewer", "tools", "research")
    with open(os.path.join(REPO, "presets", "recipes.json"), encoding="utf-8") as fh:
        recipes = json.load(fh)
    count = made = 0
    refused, wrong, groups = collections.Counter(), [], collections.Counter()
    for path, sc in models(sys.argv[1], research):
        count += 1
        before = drawn(sc)
        hosts = collections.defaultdict(list)
        for p in parts.parts(sc):
            low = parts.effect(p).lower()
            if p.kind == "static" and p.vb and p.span > 2 and low in recipes:
                hosts[recipes[low]["group"]].append(p)
        mine = []
        for group, there in hosts.items():
            groups[group] += 1
            for n, (low, recipe) in enumerate((k, r) for k, r in recipes.items() if r["group"] == group):
                host = there[n % len(there)]
                try:
                    template = parts.with_effect(sc, host, recipe)
                    template = parts.replace(template, number=next(
                        p.number for p in parts.parts(sc) if p.record is host.record))
                    rows = template.vertices[:3].copy()
                    parts.write_tangents(rows, parts.layout(parts.vertex_buffer(sc, template.vb)), [[0, 1, 2]], group)
                    mine.append((low, parts.add_part(sc, template, host.element, rows, [np.array([[0, 1, 2]])])))
                except parts.PartsError as e:
                    refused[f"{group}: {low}: {e}"] += 1
        parts.fill_empty(sc)
        data = scene.write(sc)
        again = scene.read(data)
        if scene.write(again) != data:
            wrong.append(f"{path}: isn't the same when it is read back")
        now = collections.Counter(drawn(again))
        lost = collections.Counter(before) - now
        for one in lost:
            wrong.append(f"{path}: a part changed ({one[0]})")
        if now.total() != len(before) + len(mine):
            wrong.append(f"{path}: {len(mine)} parts added to {len(before)}, {now.total()} there")
        keys = {id(p.record): p.key for p in parts.parts(sc)}
        read = {p.key: p for p in parts.parts(again)}
        for low, rec in mine:
            made += 1
            q, recipe = read[keys[id(rec)]], recipes[low]
            decl = [[e[k] for k in KEYS] for e in again["scene"]["decls"]["items"][q.record["w"][1]]["items"]]
            types, sets = q.rl["materials"]["types"], parts._values_table(q.rl)
            passes = [types[sets["sets"][st["buffer"]["a"]]["type"]] for st in q.record["streams"]]
            states = q.record["states"]
            look = [states[:3] + [states[3].hex()] + states[4:], parts._bucket(q.rl, q.number)]
            fits = (parts.effect(q).lower() == low and decl == recipe["decl"] and look in recipe["looks"]
                    and [o for s, o, *_ in recipe["decl"] if s == 0] == [e.offset for e in parts.layout(
                        parts.vertex_buffer(again, q.vb))]
                    and [st["w"][1] for st in q.record["streams"]] == recipe["kinds"]
                    and all((t["size"], t["offsets"]) == parts.packed([[e["name"], e["type"], e["count"]] for e in t["elements"]])
                            and (not t["effect"] or t["list"] == q.record["w"][0]) for t in passes)
                    and sets["total"] == sum(types[one["type"]]["size"] for one in sets["sets"])
                    and again["scene"]["effects"]["items"][q.record["w"][0]]["name"].lower() == low)
            if not fits:
                wrong.append(f"{path}: {low} isn't stored as the game does")
    for line in wrong[:40]:
        print("FAIL", line)
    for line, n in refused.most_common(20):
        print("refused", n, "times:", line)
    print(f"{count} models ({dict(groups)}), {made} effects added, {refused.total()} refused, {len(wrong)} wrong")
    sys.exit(bool(wrong))


if __name__ == "__main__":
    main()
