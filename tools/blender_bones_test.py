"""The bones of a person: vertex groups in a background Blender, changed, exported and read back.

    blender -b --factory-startup --python tools/blender_bones_test.py -- <person.model> <out folder>
"""

import importlib.util
import os
import sys

import bpy
import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
failed = []


def check(label, ok):
    print(("PASS " if ok else "FAIL ") + label)
    if not ok:
        failed.append(label)


def main():
    path, folder = sys.argv[sys.argv.index("--") + 1:][:2]
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, "bones.model")
    spec = importlib.util.spec_from_file_location("blur_model_tools", os.path.join(REPO, "__init__.py"),
                                                  submodule_search_locations=[REPO])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["blur_model_tools"] = mod
    spec.loader.exec_module(mod)
    mod.register()
    importer, parts = mod.importer, mod.exporter.parts

    def bring(file):
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj)
        bpy.ops.import_scene.blur_model(filepath=file)
        return sorted((o for o in bpy.data.objects if o.type == "MESH" and "blur_parts" in o), key=lambda o: o.name)

    def weights(obj):
        """{bone: how much it moves in all}"""
        out = {}
        for v in obj.data.vertices:
            for g in v.groups:
                name = obj.vertex_groups[g.group].name
                out[name] = out.get(name, 0) + g.weight
        return out

    meshes = bring(path)
    obj = next(o for o in meshes if len(o.vertex_groups) > 1)
    print("  bones:", ", ".join(g.name for g in obj.vertex_groups))
    sums = [sum(g.weight for g in v.groups) for v in obj.data.vertices]
    check("every corner's weights make 1", abs(min(sums) - 1) < 0.01 and abs(max(sums) - 1) < 0.01)
    bpy.ops.export_scene.blur_model(filepath=out, source=path)
    with open(path, "rb") as a, open(out, "rb") as b:
        check("untouched export is the original byte for byte", a.read() == b.read())

    # everything that the first part draws goes to one bone, which only another part knows, if there is one
    with open(path, "rb") as fh:
        sd = importer.SceneData(fh.read())
    keys = str(obj["blur_parts"]).split(";")
    part = next(p for p in sd.parts if p.key == keys[0])
    others = [b for p in sd.parts for b in parts.bones(p) if b not in parts.bones(part)]
    bone = (others or parts.bones(part))[0]
    print("  all of the first part to", bone, "(new to it)" if others else "")
    corners = sorted({v for p in obj.data.polygons if p.material_index == 0 for v in p.vertices})
    for group in obj.vertex_groups:
        group.remove(corners)
    (obj.vertex_groups.get(bone) or obj.vertex_groups.new(name=bone)).add(corners, 1.0, "REPLACE")
    want, name = weights(obj), obj.name
    bpy.ops.export_scene.blur_model(filepath=out, source=path)
    with open(out, "rb") as fh:
        sd = importer.SceneData(fh.read())
    part = next(p for p in sd.parts if p.key == keys[0])
    check("the part knows the bone", bone in parts.bones(part))
    have = weights(next(o for o in bring(out) if o.name.split(".")[0] == name.split(".")[0]))
    worst = max(abs(want.get(b, 0) - have.get(b, 0)) for b in {*want, *have})
    check(f"the weights are those of Blender (off by {worst:.2f} of {sum(want.values()):.0f})", worst < 0.01 * sum(want.values()))
    print("FAILED:", ", ".join(failed) or "none")


main()
