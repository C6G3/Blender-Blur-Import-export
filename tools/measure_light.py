"""Measures how Blur's cars keep daylight in their vertex colours, and how near light.py comes to it.

    blender -b --factory-startup --python tools/measure_light.py -- <car.model> ...
"""

import importlib.util
import os
import sys

import bpy
import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("blur_model_tools", os.path.join(REPO, "__init__.py"), submodule_search_locations=[REPO])
addon = importlib.util.module_from_spec(spec)
sys.modules["blur_model_tools"] = addon
spec.loader.exec_module(addon)
addon.register()
from blur_model_tools import light  # noqa: E402

SAMPLES = 6000
for path in sys.argv[sys.argv.index("--") + 1:]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon.register() if not hasattr(bpy.types.Scene, "blur_car") else None
    bpy.ops.import_scene.blur_model(filepath=path)
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and "blur_collision" not in o and not o.get("blur_shadow") and len(o.data.polygons)]
    tree = light.tree_of(meshes, lambda o: o.matrix_world)
    places, normals, stored = [], [], []
    for obj in meshes:
        layer = obj.data.color_attributes.get(light.NAME)
        if layer is None or "yre" in obj.name or "lloy" in obj.name or "ake" in obj.name:
            continue
        where, ways = light.corners(obj, obj.matrix_world)
        values = np.empty(len(layer.data) * 4, np.float32)
        layer.data.foreach_get("color", values)
        values = values.reshape(-1, 4)
        if layer.domain == "POINT":
            vertex = np.empty(len(obj.data.loops), np.int32)
            obj.data.loops.foreach_get("vertex_index", vertex)
            values = values[vertex]
        places.append(where)
        normals.append(ways)
        stored.append(values)
    places, normals, stored = map(np.concatenate, (places, normals, stored))
    pick = np.random.default_rng(1).choice(len(places), min(SAMPLES, len(places)), replace=False)
    places, normals, stored = places[pick], normals[pick], stored[pick]
    seen, mean = light.measure(places, normals, tree, 96)
    print("CAR", os.path.basename(path), len(pick), "corners")
    for name, channel, value in (("red", 0, mean[:, 1]), ("green", 1, mean[:, 2]), ("blue", 2, seen), ("alpha", 3, mean[:, 0])):
        slope, zero = np.polyfit(value, stored[:, channel], 1)
        print(f"  {name:6} = {zero:.4f} + {slope:.4f} * value, correlation {np.corrcoef(value, stored[:, channel])[0, 1]:.3f}")
    print("  light.py is off by", np.abs(light.colours(seen, mean) - stored).mean(0).round(3), "on average")
