"""Collects how the game's models store each of their effects, so that the add-on can give one to a model that lacks it.

    python tools/scan_recipes.py <game folder> [26Viewer/tools/research] [out.json]

For each effect: what it is for (its group: effects of one group can take each other's place), the vertex declaration,
the draw states with the draw bucket (most common first: solid, cut out, see-through), and for each pass the inputs. Each
effect has exactly one declaration and one set of passes over all models; cars have one form of each pass, only the
lighting pass has two (g_vCodeDamageScale is a number, or read from the car). Elsewhere any number can be one that the
game changes by itself: which one usually is comes from presets/effects.json (tools/scan_effects.py, run that first).
Stops when something isn't so. Writes presets/recipes.json.
"""

import collections
import json
import os
import sys

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, REPO)
from blur import chunks, parts, scene  # noqa: E402

PRESET_TYPES = {"texture": 7, "f32": 6, "data": 9}


def models(game, research):
    """(path, scene) of every model in the game."""
    sys.path.insert(0, research)
    import blur_pak

    for pak in ("root.pak", "boot.pak"):
        f, version, entries = blur_pak.parse(os.path.join(game, "cache", pak))
        for entry in entries:
            path = entry[0].replace("\\", "/").lower().lstrip("/")
            if path.endswith(".model"):
                data = blur_pak.read(f, version, entry)
                found = chunks.find_path(chunks.parse(data), "Scene")
                if found:
                    yield path, scene.read(data, found[-1].payload_offset, found[-1].offset + found[-1].size)


def group_of(effect, decl):
    """What an effect is for, which its vertices tell."""
    if effect.startswith("veh_"):
        return "car"
    kinds = {(usage, index): t for stream, _o, t, _m, usage, index in decl if stream == 0}
    if kinds[(parts.POSITION, 0)] == parts.FLOAT4:          # four corners at one spot, spread out by the shader
        return "sprite" if (parts.TEXCOORD, 3) in kinds else "flare"
    if (parts.TEXCOORD, 4) in kinds:
        return "person" if kinds[(parts.TEXCOORD, 3)] == parts.UBYTE4 else "crowd"
    return "mesh"


def one(counter, what, effect):
    if len(counter) != 1:
        sys.exit(f"{effect} has {len(counter)} kinds of {what}: {counter.most_common(3)}")
    return json.loads(next(iter(counter)))


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    research = sys.argv[2] if len(sys.argv) > 2 else os.path.join(REPO, "..", "26Viewer", "tools", "research")
    out_path = sys.argv[3] if len(sys.argv) > 3 else os.path.join(REPO, "presets", "recipes.json")
    with open(os.path.join(REPO, "presets", "effects.json"), encoding="utf-8") as fh:
        presets = {k.lower(): v for k, v in json.load(fh).items()}
    seen = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    count = 0
    for _path, sc in models(sys.argv[1], research):
        count += 1
        decls = sc["scene"]["decls"]["items"]
        for p in parts.parts(sc):
            effect = parts.effect(p)
            if p.kind != "static" or p.vb is None or not effect or parts.is_shadow(
                    parts.layout(parts.vertex_buffer(sc, p.vb))):
                continue
            types, sets = p.rl["materials"]["types"], parts._values_table(p.rl)["sets"]
            e = seen[effect.lower()]
            e["name"][effect] += 1
            decl = [[d["stream"], d["offset"], d["type"], d["method"], d["usage"], d["index"]]
                    for d in decls[p.record["w"][1]]["items"]]
            e["decl"][json.dumps(decl)] += 1
            states = p.record["states"]
            e["looks"][json.dumps([states[:3] + [states[3].hex()] + states[4:], parts._bucket(p.rl, p.number)])] += 1
            e["kinds"][json.dumps([st["w"][1] for st in p.record["streams"]])] += 1
            for i, st in enumerate(p.record["streams"]):
                t = types[sets[st["buffer"]["a"]]["type"]]
                inputs = [[x["name"], x["type"], x["count"]] for x in t["elements"]]
                if (t["size"], t["offsets"]) != parts.packed(inputs):
                    sys.exit(f"{effect}: its values aren't one behind the other")
                e[i][json.dumps(dict(named=bool(t["effect"]), inputs=inputs, b=t["b"]))] += 1
    out = {}
    for low, e in sorted(seen.items()):
        decl, kinds = one(e["decl"], "vertex declaration", low), one(e["kinds"], "passes", low)
        group = group_of(low, decl)
        passes = [[json.loads(text) for text, _ in e[i].most_common()] for i in range(len(kinds))]
        if group == "car":
            one(e[0], "main pass", low)
        else:
            usual = passes[0][0]["inputs"]
            if low in presets:
                usual = [[i["name"], PRESET_TYPES[i["type"]], i["count"]] for i in presets[low]["passes"][0]["inputs"]]
            passes = [[dict(named=True, inputs=usual, b=passes[0][0]["b"])]] + [[forms[0]] for forms in passes[1:]]
        out[low] = dict(name=e["name"].most_common(1)[0][0], group=group, decl=decl,
                        looks=[json.loads(text) for text, _ in e["looks"].most_common()], kinds=kinds, passes=passes)
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in out.items()) + "\n}\n")
    print(f"{len(out)} effects from {count} models -> {out_path}")
    print(dict(collections.Counter(v["group"] for v in out.values())))


if __name__ == "__main__":
    main()
