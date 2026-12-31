"""A first car of one's own, the way it comes from another program: what a user forgets, and what the Blur tab then says and does.

    blender -b --factory-startup --python tools/blender_mycar_test.py -- <donor.model without e_RearAndBrakeLight> <out folder>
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
from blur_model_tools import animation, donor, editing, exporter, importer, light, materials  # noqa: E402
from blur_model_tools.blur import chunks, model as blurmodel, parts  # noqa: E402

donor_path, folder = sys.argv[sys.argv.index("--") + 1:]
os.makedirs(folder, exist_ok=True)
failed = []


def check(label, ok, saw=""):
    print(("PASS " if ok else "FAIL ") + label + f"   {saw}")
    if not ok:
        failed.append(label)


def picture(name, size, colour):
    image = bpy.data.images.new(name, size, size)
    image.generated_color = colour
    image.pack()
    return image


def foreign(name, *pictures):
    """A material as an importer of another game makes it: pictures that are mixed on their way to the shader."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    above = shader.inputs["Base Color"]
    for node_name, image in pictures:
        tex, mix = tree.nodes.new("ShaderNodeTexImage"), tree.nodes.new("ShaderNodeMix")
        tex.name, tex.image, mix.data_type = node_name, image, "RGBA"
        tree.links.new(mix.outputs[2], above)
        tree.links.new(tex.outputs["Color"], mix.inputs[7])
        above = mix.inputs[6]
    return mat


def box(name, middle, size, mat, coll):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
    obj = bpy.context.object
    for vertex in obj.data.vertices:
        vertex.co = [m + v * s for m, v, s in zip(middle, vertex.co, size)]
    obj.name, obj.data.name = name, name
    obj.data.materials.append(mat)
    for old in list(obj.users_collection):
        old.objects.unlink(obj)
    coll.objects.link(obj)
    strange = obj.data.color_attributes.new("Color 1", "BYTE_COLOR", "CORNER")        # another game's own use of it
    strange.data.foreach_set("color", np.tile([1.0, 0.0, 1.0, 1.0], len(strange.data)).astype(np.float32))
    return obj


for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj)
bpy.ops.import_scene.blur_model(filepath=donor_path)
giver = next(o for o in bpy.data.objects if "blur_model" in o).users_collection[0]
names_there = {animation.part_name(o).lower() for o in giver.all_objects if o.type == "EMPTY"}
assert "e_rearandbrakelight_left" not in names_there, "choose a donor without this lamp"
mine = bpy.data.collections.new("Box Car")
bpy.context.scene.collection.children.link(mine)

livery = picture("my_livery", 256, (0.8, 0.1, 0.1, 1))
paint = foreign("paint", ("DirtSampler", picture("mud", 512, (0.3, 0.2, 0.1, 1))), ("DiffuseSampler2", livery), ("DiffuseSampler", picture("tiny", 4, (1, 1, 1, 1))))
black, lamp = foreign("black"), foreign("lamp", ("Image Texture", picture("my_lamp", 64, (1, 0, 0, 1))))
hull = box("body", (0, 0, 0.1), (1.6, 3.6, 0.5), paint, mine)
under = box("floor", (0, 0, -0.2), (1.2, 2.0, 0.05), black, mine)
box("e_RearAndBrakeLight_Left", (-0.5, -1.82, 0.2), (0.3, 0.05, 0.1), lamp, mine)
box("e_RearAndBrakeLight_Right_2", (0.5, -1.82, 0.2), (0.3, 0.05, 0.1), lamp, mine)
bumper = box("e_bumper_back", (0, -1.85, -0.05), (1.5, 0.1, 0.15), black, mine)
for word, x, y in (("FrontLeft", -0.75, 1.2), ("FrontRight", 0.75, 1.2), ("BackLeft", -0.75, -1.2), ("BackRight", 0.75, -1.2)):
    box("e_Tyre_" + word, (x, y, 0), (0.2, 0.6, 0.6), black, mine)

# 3. another program's material becomes one of Blur's
bpy.context.view_layer.objects.active = hull
bpy.ops.material.blur_set_effect(effect="veh_Paint_b_c_h.fx")
check("the livery stays, not the dirt and not the plain colour", paint.node_tree.nodes["g_MeshTexture"].image is livery, paint.node_tree.nodes["g_MeshTexture"].image)
check("and one sees front faces only", paint.use_backface_culling)
bpy.context.view_layer.objects.active = under
bpy.ops.material.blur_set_effect(effect="veh_Default_a_b_c_f_h.fx")
bpy.context.view_layer.objects.active = bpy.data.objects["e_RearAndBrakeLight_Left"]
bpy.ops.material.blur_set_effect(effect="veh_Light_c_h.fx")

# 4. a plain colour shows
group = materials.group_node(black).node_tree
shader = next(n for n in group.nodes if n.type == "BSDF_PRINCIPLED")
source = shader.inputs["Base Color"].links[0].from_node if shader.inputs["Base Color"].is_linked else None
check("the colour of a plain surface comes from its numbers", source is not None and [l.from_socket.name for i in source.inputs[:3] for l in i.links]
      == [f"g_vMtlParameters {i}" for i in (4, 5, 6)])
check("paint and rims have none", not materials.has_plain_colour("veh_Paint_a_b_c_h.fx") and not materials.has_plain_colour("veh_Alloy_a_b_f.fx"))

# 5. pictures stay when one tries other effects
def effect(name):
    bpy.context.view_layer.objects.active = hull
    bpy.ops.material.blur_set_effect(effect=name + ".fx")
    return {n.name: n.image for n in paint.node_tree.nodes if n.type == "TEX_IMAGE" and n.name != materials.PREVIEW_NODE}


check("another effect with a colour texture has the same picture", effect("veh_Default_b_c_f_h")["g_MeshTexture"] is livery)
check("a lamp has it as the lamp that is off", effect("veh_Light_c_h")["g_sOffTexture"] is livery)
check("one without a colour texture has no place for it", "g_MeshTexture" not in effect("veh_Default_a_b_c_f_h"))
effect("veh_Default_a_b_c")
back = effect("veh_Paint_b_c_h")
check("and it comes back after that", back["g_MeshTexture"] is livery, back["g_MeshTexture"])
check("then nothing is remembered any more", materials.KEPT not in paint, dict(paint.get(materials.KEPT) or {}))
other = picture("another_livery", 256, (0, 0, 1, 1))
materials.assign_image(paint, "g_MeshTexture", other)
check("the newest picture counts, not an older one", effect("veh_Default_b_c")["g_MeshTexture"] is other and effect("veh_Paint_b_c_h")["g_MeshTexture"] is other)
materials.assign_image(paint, "g_MeshTexture", livery)
node = materials.group_node(black)
node.inputs["g_vMtlParameters 4"].default_value = 0.4
bpy.context.view_layer.objects.active = under
bpy.ops.material.blur_set_effect(effect="veh_Default_a_b_c.fx")
check("a colour that one has set stays with the same kind of surface", abs(materials.group_node(black).inputs["g_vMtlParameters 4"].default_value - 0.4) < 1e-6)
bpy.ops.material.blur_set_effect(effect="veh_Default_a_b_c_f_h.fx")

# 6. pictures that all cars share
dents, cracks = effect("veh_Paint_b_c_h"), effect("veh_Glass_a_c_h")
check("dents on paint are filled in from the scene", dents["g_DentTexture"] is not None and dents["g_DentTexture"].name.startswith("paintdent"), dents["g_DentTexture"])
check("scratches on paint aren't: they are made for one car", dents["g_ScratchTexture"] is None)
check("cracks in glass are", all(cracks[n] is not None and cracks[n].name.startswith("smashedglass") for n in ("g_DentTexture", "g_ScratchTexture")), cracks)
check("and glass has no dents of paint afterwards, nor paint cracks", effect("veh_Paint_b_c_h")["g_DentTexture"].name.startswith("paintdent"))
bare = bpy.data.materials.new("bare")
hidden = [i for i in bpy.data.images if i.name.lower().startswith(("paintdent", "smashedglass"))]
for i, image in enumerate(hidden):
    image.name = f"hidden {i} {image.name}"
materials.setup_material(bare, "veh_Glass_a_c_h.fx")
check("without them in the scene the slots stay empty", materials.fill_shared(bare) == [] and bare.node_tree.nodes["g_DentTexture"].image is None)
for i, image in enumerate(hidden):
    image.name = image.name.split(" ", 2)[2]

# 2. lamps that the donor hasn't got
chosen = bpy.context.scene.blur_car
chosen.donor, chosen.car = giver, mine
bpy.ops.scene.blur_add_missing()
root = donor.root_in(mine)
print(editing._found["lines"])
for name in ("e_RearAndBrakeLight_Left", "e_RearAndBrakeLight_Right_2", "e_bumper_back"):
    mesh = next(o for o in mine.all_objects if o.type == "MESH" and donor._own_name(o) == name)
    part = animation.part_of(mesh.parent)
    check(f"{name} is a part", part is not None and animation.part_name(part).lower() == name.lower(), part and animation.part_name(part))
again = len(mine.all_objects)
bpy.ops.scene.blur_add_missing()
check("a second click makes nothing twice", len(mine.all_objects) == again)

# 1. light
bpy.ops.scene.blur_generate_collision()
lines = editing.check(bpy.context, root)
check("the check names what has no light", any(icon == "ERROR" and "Bake Light" in text for icon, text, _o in lines), [t for i, t, _o in lines if i == "ERROR"])
dark = os.path.join(folder, "dark.model")
exporter.export_model(bpy.context, root, donor_path, dark)


def stored(path):
    """{part: its corners' colours, red green blue alpha}"""
    data = open(path, "rb").read()
    sd, elements = importer.SceneData(data), blurmodel.read_elements(data, chunks.parse(data))
    found = {}
    for p in sd.parts:
        if p.lods and len(sd.triangles(p, 0)) and parts.find(sd.layout(p), parts.COLOR) is not None:
            rows = sd.rows(p.vb)[p.base:p.base + p.span]
            found.setdefault(elements[p.element].name.lower(), []).append(importer.attribute(rows, sd.layout(p), parts.COLOR, 0, 4)[:, [2, 1, 0, 3]])
    return {name: np.concatenate(values) for name, values in found.items()}


before = stored(dark)
check("without it the export takes a neutral light, not the other game's colours", np.abs(before["e_exterior"] - light.NEUTRAL).max() < 0.01, before["e_exterior"].mean(0).round(2))
bpy.ops.object.select_all(action="DESELECT")
bpy.ops.scene.blur_bake_light()
check("the check is content then", not any("ight" in text for icon, text, _o in editing.check(bpy.context, root) if icon != "CHECKMARK"),
      [t for i, t, _o in editing.check(bpy.context, root) if i != "CHECKMARK"])


def seen(obj, way):
    """(blue, the three others) of the corners whose face looks that way."""
    layer = np.empty(len(obj.data.loops) * 4, np.float32)
    obj.data.color_attributes["Color"].data.foreach_get("color", layer)
    layer = layer.reshape(-1, 4)
    return layer[[l for face in obj.data.polygons if face.normal.dot(way) > 0.9 for l in face.loop_indices]].mean(0)


top, low = seen(hull, (0, 0, 1)), seen(under, (0, 0, 1))
check("the top of the car is bright and lit from above", top[2] > 0.39 and top[1] < 0.3, top.round(2))
check("the floor below it is dark", low[2] < 0.15, low.round(2))
left, right = seen(hull, (-1, 0, 0)), seen(hull, (1, 0, 0))
check("left and right are lit from their own side", left[3] > 0.6 and right[3] < 0.4, (left.round(2), right.round(2)))
bright = os.path.join(folder, "bright.model")
notes = exporter.export_model(bpy.context, root, donor_path, bright)[1]
check("the shared pictures of the donor aren't added a second time", not any("paintdent" in n or "smashedglass" in n for n in notes))
after = stored(bright)
check("and it is in the file", after["e_exterior"][:, 2].max() > 0.39 and after["e_exterior"][:, 2].min() < 0.2, after["e_exterior"].max(0).round(2))
check("the new lamps are in the file", {"e_rearandbrakelight_left", "e_rearandbrakelight_right_2"} <= set(after), sorted(after))
hull.data.vertices[0].co.z += 0.5
hull.data.update()
bpy.context.view_layer.update()
check("a changed shape asks for new light", any("click Bake Light again" in text for _i, text, _o in editing.check(bpy.context, root)))

print("FAILED:" if failed else "ALL PASSED", *failed)
sys.exit(1 if failed else 0)
