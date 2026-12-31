"""Gives parts of an imported model every effect that goes with them, one after the other, exports, and reads back.

    blender -b --factory-startup --python tools/blender_effects_test.py -- <any.model> <out folder>

Each time up to four parts get a new material with the effect. Checks that no face is lost, that the parts are drawn with
that effect (or the one that the export says it took), and that every texture is one that the model holds.
"""

import importlib.util
import os
import sys
import traceback

import bpy

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_addon():
    spec = importlib.util.spec_from_file_location("blur_model_tools", os.path.join(REPO, "__init__.py"),
                                                  submodule_search_locations=[REPO])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["blur_model_tools"] = mod
    spec.loader.exec_module(mod)
    mod.register()
    return mod


def main():
    path, out_dir = sys.argv[sys.argv.index("--") + 1:][:2]
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "effects.model")
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    mod = load_addon()
    exporter, importer, materials, parts = mod.exporter, mod.importer, mod.materials, mod.exporter.parts
    bpy.ops.import_scene.blur_model(filepath=path)
    root = next(o for o in bpy.data.objects if "blur_model" in o)

    def read(file):
        with open(file, "rb") as fh:
            return importer.SceneData(fh.read())

    def faces(sd):
        return sum(len(sd.triangles(p, 0)) for p in sd.parts if p.kind == "static")

    original = read(path)
    before = faces(original)
    recipes = materials.recipes()
    slots = {}          # group -> [(object, slot)], one for each effect that is there
    for obj in bpy.data.objects:
        if obj.type != "MESH" or "blur_parts" not in obj or obj.get("blur_shadow"):
            continue
        used = {p.material_index for p in obj.data.polygons}
        for i, slot in enumerate(obj.material_slots):
            effect = materials.material_effect(slot.material).lower()
            if i in used and effect in recipes:
                slots.setdefault(recipes[effect]["group"], {}).setdefault(effect, (obj, i))
    names = {n.lower(): n for n in materials.presets()}
    tried, failed = 0, []
    for group, there in slots.items():
        targets = list(there.values())[:4]
        for low, recipe in recipes.items():
            if recipe["group"] != group or low not in names:
                continue
            tried += 1
            mat = materials.new_material(names[low], "trial " + low)
            had = [obj.material_slots[i].material for obj, i in targets]
            for obj, i in targets:
                obj.material_slots[i].material = mat
            problems = []
            try:
                _summary, notes = exporter.export_model(bpy.context, root, path, out)
                sd = read(out)
                if faces(sd) != before:
                    problems.append(f"{before} faces before, {faces(sd)} now")
                now = {parts.effect(p).lower() for p in sd.parts if p.lods[0][1]}
                other = {(materials.without_bending(low) or "")} if group == "car" else set()
                if not now & ({low} | other):
                    problems.append("nothing is drawn with it")
                if any("can't be added" in n or "left out" in n for n in notes):
                    problems.append("; ".join(notes))
                for p in sd.parts:
                    table = parts._values_table(p.rl)["sets"]
                    if p.values < len(table):
                        kinds = p.rl["materials"]["types"][table[p.values]["type"]]["elements"]
                        flat = [e for e in kinds for _ in range(e["count"])]
                        for e, v in zip(flat, table[p.values]["values"]):
                            if e["type"] == 7 and int.from_bytes(v, "little") >= len(p.rl["textures"]["items"]):
                                problems.append(f"{e['name']} is a texture that isn't there")
            except Exception:
                problems.append(traceback.format_exc())
            if problems:
                failed.append(low)
                print("FAIL", low, *sorted(set(problems))[:3])
            for (obj, i), old in zip(targets, had):
                obj.material_slots[i].material = old
            bpy.data.materials.remove(mat)
    exporter.export_model(bpy.context, root, path, out)
    with open(path, "rb") as a, open(out, "rb") as b:
        same = a.read() == b.read()
    print("PASS" if same else "FAIL", "with the old materials the export is the original byte for byte")
    print("PASS" if tried and not failed else "FAIL", f"{tried} effects on {os.path.basename(path)} ({', '.join(slots) or 'nothing'}), "
          f"{len(failed)} failed")


main()
