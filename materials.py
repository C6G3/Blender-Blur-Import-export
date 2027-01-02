"""Blur materials in Blender.

Every Blur effect (veh_Paint_a.fx, veh_Glass_c_h.fx, default_NB...) becomes a
node group "Blur: <effect>" with one input socket per input the game gives
that effect: textures (plug an Image Texture node into them) and numbers
(g_vMtlParameters 0..7, ...). A material made from a preset holds that group,
wired to the Material Output, plus an Image Texture node per texture input,
so you only pick images. Inside, the group approximates the look with a
Principled BSDF (colour texture, normal map, alpha); the game's own shading is
not reproduced.

Which inputs an effect has, their usual values and which textures the game
puts in them come from presets/effects.json (tools/scan_effects.py, from every
model in the game). The exporter reads the group's sockets back: texture
inputs from the linked Image Texture nodes, numbers from the socket values.
"""

import json
import os
import re

import bpy

PRESETS_FILE = os.path.join(os.path.dirname(__file__), "presets", "effects.json")
GROUP_PREFIX = "Blur: "

RECIPES_FILE = os.path.join(os.path.dirname(__file__), "presets", "recipes.json")

_presets = None
_recipes = None


def recipes():
    """effect name in small letters -> how a car stores it (see tools/scan_recipes.py): what a car can be given."""
    global _recipes
    if _recipes is None:
        try:
            with open(RECIPES_FILE, encoding="utf-8") as fh:
                _recipes = json.load(fh)
        except OSError:
            _recipes = {}
    return _recipes


def presets():
    """effect name -> preset (see tools/scan_effects.py)."""
    global _presets
    if _presets is None:
        try:
            with open(PRESETS_FILE, encoding="utf-8") as fh:
                _presets = json.load(fh)
        except OSError:
            _presets = {}
    return _presets


def category(effect):
    """Menu section for an effect."""
    low = effect.lower()
    if low.startswith("veh_"):
        return "Vehicle"
    if "skin" in low:
        return "Characters"
    if low.startswith(("mesheffect", "screenfacing", "lightflare", "softlightflare", "carlightflare",
                       "flashinglightflare")):
        return "Effects"
    return "World"


def main_inputs(effect):
    """The inputs of the effect's main pass: [(name, type, count)]."""
    preset = presets().get(effect)
    if not preset or not preset["passes"]:
        return []
    return [(i["name"], i["type"], i["count"]) for i in preset["passes"][0]["inputs"]]


_ROLES = {
    "g_talbedo": "color", "g_meshtexture": "color", "g_tcolour": "color", "g_ttexture": "color",
    "g_sofftexture": "color",
    "g_tnormal": "normal", "g_bumptexture": "normal",
    "g_tneon": "emission", "g_sontexture": "emission",
}


def texture_role(name):
    """How the preview uses a texture input: 'color', 'normal', 'emission' or None (damage,
    scratches, material maps, distortion... aren't part of the preview)."""
    return _ROLES.get(name.lower())


# Empty in a new part, these show what its colour texture shows: a lamp that is on, a sign that is damaged
LIKE_THE_COLOUR = ("g_DamageTexture", "g_sOnTexture", "g_sOffTextureDamage", "g_sOnTextureDamage")


def stand_ins(effect, available):
    """Those of the effects `available` that can take the place of `effect` where it can't be added, the nearest first: the
    same kind of surface ("veh_Neon"), and never one without a colour texture for one that has it. The letters behind it
    only switch details off (docs/MATERIALS.md)."""
    def kind(name):
        return "_".join(name.rsplit(".", 1)[0].lower().split("_")[:2])

    def letters(name):
        return set(name.rsplit(".", 1)[0].lower().split("_")[2:])

    def inputs(name):
        exact = next((p for p in presets() if p.lower() == name.lower()), name)
        return {i[0] for i in main_inputs(exact)}

    def has_colour(name):
        return any(texture_role(i) == "color" for i in inputs(name))

    like = [e for e in available if e.lower() != effect.lower() and kind(e) == kind(effect)
            and effect.lower().startswith("veh_") and (has_colour(e) or not has_colour(effect))]
    return sorted(like, key=lambda e: (has_colour(e) != has_colour(effect), len(inputs(e) ^ inputs(effect)),
                                       len(letters(e) ^ letters(effect)), e.lower()))


def usual_numbers(effect):
    """{input: values} that a new part with this effect starts with. What the game would change by itself has no usual value
    in its presets: that of the same input of another effect, else 1 for a colour or a brightness and 0 for a movement."""
    recipe = recipes()[effect.lower()]
    own = next((p for n, p in presets().items() if n.lower() == effect.lower()), {}).get("defaults", {})
    out = {}
    for name, kind, _count in recipe["passes"][0][0]["inputs"]:
        if kind in (6, 9):
            others = [p["defaults"][name] for p in presets().values() if name in p.get("defaults", {})]
            guess = [1.0] * 4 if any(word in name for word in ("Colour", "Intensity", "Size")) else [0.0] * 4
            out[name] = own.get(name) or (others[0] if others else guess)
    return out


def without_bending(effect):
    """The same effect for a part that doesn't follow the bend points of the car (the letter c), or None. The game hasn't
    got every combination: the one that switches the least off besides."""
    def letters(name):
        return set(name.rsplit(".", 1)[0].lower().split("_")[2:])

    wanted = letters(effect) | {"c"}
    kind = effect.lower().rsplit(".", 1)[0].split("_")[:2]
    fits = [name for name in recipes() if name.rsplit(".", 1)[0].split("_")[:2] == kind and letters(name) >= wanted]
    return min(fits, key=lambda name: (len(letters(name)), name), default=None)


def number_sockets(name, count):
    """Socket names for a number input of `count` values."""
    if count == 1:
        return [name]
    return [f"{name} {i}" for i in range(count)]


PLAIN_COLOUR = "g_vMtlParameters"       # its numbers 4, 5 and 6 are red, green and blue where there is no colour texture


def has_plain_colour(effect):
    """Whether a surface with this effect has one colour, which is in its numbers. (Paint and rims get theirs from the game.)"""
    return effect.lower().startswith(("veh_default", "veh_matt")) and not any(texture_role(n) == "color" for n in texture_inputs(effect)) \
        and any(name == PLAIN_COLOUR and count >= 7 for name, _kind, count in main_inputs(effect))


# ---- node groups ---------------------------------------------------------------------------

def effect_group(effect):
    """The node group for `effect`, made on first use."""
    name = GROUP_PREFIX + effect
    group = bpy.data.node_groups.get(name)
    if group is not None:
        _show_plain_colour(group, effect)       # a file from an older version
        return group
    group = bpy.data.node_groups.new(name, "ShaderNodeTree")
    group["blur_effect"] = effect
    iface = group.interface
    iface.new_socket("BSDF", in_out="OUTPUT", socket_type="NodeSocketShader")

    preset = presets().get(effect, {})
    defaults = preset.get("defaults", {})
    color_socket = normal_socket = emission_socket = None
    for input_name, kind, count in main_inputs(effect):
        if kind in ("texture", "texture_ptr"):
            sock = iface.new_socket(input_name, in_out="INPUT", socket_type="NodeSocketColor")
            sock.default_value = (0.8, 0.8, 0.8, 1.0)
            alpha = iface.new_socket(input_name + " Alpha", in_out="INPUT", socket_type="NodeSocketFloat")
            alpha.default_value = 1.0
            alpha.hide_value = True
            role = texture_role(input_name)
            if role == "color" and color_socket is None:
                color_socket = input_name
            elif role == "normal" and normal_socket is None:
                normal_socket = input_name
            elif role == "emission" and emission_socket is None:
                emission_socket = input_name
        elif kind == "f32":
            values = defaults.get(input_name, [0.0] * count)
            for i, sock_name in enumerate(number_sockets(input_name, count)):
                sock = iface.new_socket(sock_name, in_out="INPUT", socket_type="NodeSocketFloat")
                sock.default_value = values[i] if i < len(values) else 0.0
        elif kind in ("s8", "u8", "s16", "u16", "s32", "u32"):
            values = defaults.get(input_name, [0] * count)
            for i, sock_name in enumerate(number_sockets(input_name, count)):
                sock = iface.new_socket(sock_name, in_out="INPUT", socket_type="NodeSocketInt")
                sock.default_value = int(values[i]) if i < len(values) else 0
        # "data" inputs (lighting, wheel spin...) are filled in by the game, not the material

    nodes, links = group.nodes, group.links
    inp = nodes.new("NodeGroupInput")
    inp.location = (-600, 0)
    out = nodes.new("NodeGroupOutput")
    out.location = (400, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (0, 0)
    links.new(bsdf.outputs["BSDF"], out.inputs["BSDF"])
    low = effect.lower()
    if low.startswith("veh_glass"):
        bsdf.inputs["Roughness"].default_value = 0.05
        bsdf.inputs["Alpha"].default_value = 0.35
    elif low.startswith(("veh_paint", "veh_alloy")):
        bsdf.inputs["Metallic"].default_value = 0.6
        bsdf.inputs["Roughness"].default_value = 0.25
    elif low.startswith(("veh_light", "veh_neon", "animatedneon")):
        bsdf.inputs["Emission Strength"].default_value = 1.0
    if color_socket:
        links.new(inp.outputs[color_socket], bsdf.inputs["Base Color"])
        if low.startswith(("veh_neon", "meshe", "lightflare", "softlightflare", "carlightflare", "flashing")):
            links.new(inp.outputs[color_socket], bsdf.inputs["Emission Color"])
        if low.startswith(("veh_alpha", "veh_glass", "mesheffect", "lightflare", "softlightflare", "carlightflare",
                           "flashing", "screenfacing")) or "alpha" in low:
            links.new(inp.outputs[color_socket + " Alpha"], bsdf.inputs["Alpha"])
        elif not low.startswith("veh_"):  # fences and leaves: the game leaves out what is less than half there
            cut = nodes.new("ShaderNodeMath")
            cut.operation = "GREATER_THAN"
            cut.inputs[1].default_value = 0.5
            cut.location = (-250, -80)
            links.new(inp.outputs[color_socket + " Alpha"], cut.inputs[0])
            links.new(cut.outputs[0], bsdf.inputs["Alpha"])
    elif low.startswith(("veh_paint", "veh_shadow")):
        bsdf.inputs["Base Color"].default_value = (0.25, 0.3, 0.45, 1.0)  # the game picks the paint colour
    _show_plain_colour(group, effect)
    if emission_socket:
        links.new(inp.outputs[emission_socket], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 1.0
    if normal_socket:
        nmap = nodes.new("ShaderNodeNormalMap")
        nmap.location = (-250, -300)
        links.new(inp.outputs[normal_socket], nmap.inputs["Color"])
        links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return group


def _show_plain_colour(group, effect):
    """Lets the numbers for the colour of a surface without a colour texture show in Blender."""
    shader = next((n for n in group.nodes if n.type == "BSDF_PRINCIPLED"), None)
    inp = next((n for n in group.nodes if n.type == "GROUP_INPUT"), None)
    if not has_plain_colour(effect) or shader is None or inp is None or shader.inputs["Base Color"].is_linked:
        return
    mix = group.nodes.new("ShaderNodeCombineColor")
    mix.location = (-250, 60)
    for i, channel in enumerate(("Red", "Green", "Blue")):
        group.links.new(inp.outputs[f"{PLAIN_COLOUR} {i + 4}"], mix.inputs[channel])
    group.links.new(mix.outputs["Color"], shader.inputs["Base Color"])


def texture_inputs(effect):
    return [n for n, kind, _ in main_inputs(effect) if kind in ("texture", "texture_ptr")]


def new_material(effect, name=None, images=None, values=None):
    """A material drawn with `effect`: its group, an Image Texture node per texture input
    (filled from `images`: input name -> bpy image) and number values (`values`:
    input name -> [floats])."""
    mat = bpy.data.materials.new(name or effect.rsplit(".", 1)[0])
    mat.use_backface_culling = True   # Blur draws front faces only (two-sided parts have both)
    setup_material(mat, effect, images, values)
    return mat


_FIRST = re.compile(r"diff|albedo|base.?colou?r|livery|sign|colou?r|_d\b", re.IGNORECASE)
_LAST = re.compile(r"dirt|mud|snow|damage|scratch|spec|gloss|rough|metal|mask|noise|occlusion|(^|_)ao\b|detail|env", re.IGNORECASE)


def _foreign_images(tree):
    """{"color": image, "normal": image} that a material made elsewhere shows: what leads to these inputs of its shader."""
    shader = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if shader is None:
        return {}
    found = {}
    for role, socket in (("color", "Base Color"), ("normal", "Normal")):
        waiting, seen, images = [shader.inputs[socket]], set(), []
        while waiting:
            for link in waiting.pop(0).links:
                node = link.from_node
                if node in seen:
                    continue
                seen.add(node)
                if node.type == "TEX_IMAGE":
                    if node.image is not None and min(node.image.size) > 8:     # smaller ones are a plain colour, or missing
                        images.append(node)
                else:
                    waiting.extend(node.inputs)
        def rank(node):
            words = f"{node.name} {node.label} {node.image.name}"
            return bool(_LAST.search(words)), not _FIRST.search(words)
        if images:
            found[role] = min(images, key=rank).image
    return found


# These pictures are the same on nearly every car of the game: {input: {kind of surface: picture}}. (Scratches on paint aren't: each
# car has its own, made for its body.)
SHARED = {"g_DentTexture": {"veh_glass": "smashedglass_nrm", "veh_": "paintdent"}, "g_ScratchTexture": {"veh_glass": "smashedglass"}}


def _base_name(image):
    """What a picture is called in the game: without the ending of its file, and the number that Blender adds."""
    return re.sub(r"(\.dds)?(\.\d{3,})?$", "", image.name).lower()


def _shared_for(input_name, effect):
    """The picture that all cars have in this slot of an effect, or None."""
    return next((name for kind, name in SHARED.get(input_name, {}).items() if effect.lower().startswith(kind)), None)


def _is_strange(input_name, image, effect):
    """Whether this is a shared picture for another kind of surface: dents of paint on glass."""
    return _base_name(image) in SHARED.get(input_name, {}).values() and _base_name(image) != _shared_for(input_name, effect)


def fill_shared(mat, model_path=""):
    """Puts the pictures that all cars share into the empty slots of a material, when the scene has them: those of the model at
    `model_path` first, because the export needn't add them again. Returns their names."""
    effect, filled = material_effect(mat) or "", []
    for input_name in SHARED:
        node = mat.node_tree.nodes.get(input_name) if effect else None
        wanted = _shared_for(input_name, effect)
        if node is None or node.type != "TEX_IMAGE" or node.image is not None or wanted is None:
            continue
        there = [i for i in bpy.data.images if _base_name(i) == wanted and min(i.size) > 0]
        if there:
            assign_image(mat, input_name, min(there, key=lambda i: i.get("blur_model_path") != model_path))
            filled.append(wanted)
    return filled


KEPT = "blur_kept"                  # pictures that the effect of a material has no slot for: they come back with one that has


def setup_material(mat, effect, images=None, values=None):
    """(Re)builds `mat`'s nodes for `effect`, keeping the images already plugged in where
    the new effect has an input of the same name or for the same thing. What it has no place for is
    remembered, and comes back with the next effect that has one."""
    images, values = dict(images or {}), dict(values or {})
    kept = {name: img for name, img in (mat.get(KEPT) or {}).items() if img is not None and not _is_strange(name, img, effect)}
    if getattr(mat, "node_tree", None) is None and hasattr(mat, "use_nodes"):
        mat.use_nodes = True
    tree = mat.node_tree
    old = group_node(mat)
    if old is None:             # a material of another program: Blur draws front faces only, and its pictures stay
        mat.use_backface_culling = True
        for role, img in _foreign_images(tree).items():
            wants = next((n for n in texture_inputs(effect) if texture_role(n) == role), None)
            if wants is not None:
                images.setdefault(wants, img)
    had_images = {}
    if old is not None:  # keep what's plugged in
        _keep_numbers(mat, old, effect, values)
        for sock in old.inputs:
            if sock.is_linked and sock.links[0].from_node.type == "TEX_IMAGE":
                img = sock.links[0].from_node.image
                if img is not None and not sock.name.endswith(" Alpha") and not _is_strange(sock.name, img, effect):
                    had_images[sock.name] = img
                    images.setdefault(sock.name, img)
        # a colour picture and bumps stay with the surface, too, where the new effect has another name for them
        for role in ("color", "normal"):
            had = next((images[s.name] for s in old.inputs if texture_role(s.name) == role and s.name in images), None)
            wants = next((n for n in texture_inputs(effect) if texture_role(n) == role), None)
            if had is not None and wants is not None:
                images.setdefault(wants, had)
    slots, carried = texture_inputs(effect), set()
    for name, img in kept.items():      # what an earlier effect had
        wants = name if name in slots else next((n for n in slots if texture_role(n) and texture_role(n) == texture_role(name)), None)
        if wants is not None:
            images.setdefault(wants, img)
            carried.add(name)
    left = {name: img for name, img in {**kept, **had_images}.items() if name not in slots and name not in carried
            and not (texture_role(name) in ("color", "normal") and any(texture_role(n) == texture_role(name) for n in slots))}
    if left:
        mat[KEPT] = left
    elif KEPT in mat:
        del mat[KEPT]
    tree.nodes.clear()
    group = effect_group(effect)
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    out.location = (400, 0)
    node = tree.nodes.new("ShaderNodeGroup")
    node.node_tree = group
    node.name = node.label = "Blur Shader"
    node.width = 260
    node.location = (0, 0)
    tree.links.new(node.outputs["BSDF"], out.inputs["Surface"])
    y = 300
    active = None
    for input_name in texture_inputs(effect):
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.name = tex.label = input_name
        tex.location = (-420, y)
        y -= 280
        img = images.get(input_name)
        if img is not None:
            tex.image = img
            if texture_role(input_name) != "color":
                img.colorspace_settings.name = "Non-Color"
        tree.links.new(tex.outputs["Color"], node.inputs[input_name])
        tree.links.new(tex.outputs["Alpha"], node.inputs[input_name + " Alpha"])
        if texture_role(input_name) == "color" and active is None:
            active = tex
    if active is None:
        active = _preview_node(tree, effect)
    # Solid view and Workbench show the active image node: make it the colour texture
    tree.nodes.active = active or node
    for input_name, numbers in (values or {}).items():
        for i, sock_name in enumerate(number_sockets(input_name, len(numbers))):
            if sock_name in node.inputs:
                node.inputs[sock_name].default_value = numbers[i]
    mat["blur_effect"] = effect
    low = effect.lower()
    blended = low.startswith(("veh_glass", "veh_alpha")) or "alpha" in low
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED" if blended else "DITHERED"
    return node


def _keep_numbers(mat, old, effect, values):
    """Numbers that the user has changed stay when the new effect is one for the same kind of surface."""
    before = material_effect(mat) or ""
    if before.lower().split("_")[:2] != effect.lower().split("_")[:2]:
        return
    defaults = (presets().get(before) or {}).get("defaults", {})
    for name, kind, count in main_inputs(effect):
        sockets = [old.inputs.get(s) for s in number_sockets(name, count)] if kind not in ("texture", "texture_ptr", "data") else []
        if sockets and None not in sockets and name not in values:
            now = [s.default_value for s in sockets]
            usual = list(defaults.get(name, [0.0] * count)) + [0.0] * count
            if any(abs(a - b) > 1e-5 for a, b in zip(now, usual)):
                values[name] = now


PREVIEW_NODE = "Preview Colour"


def _preview_colour(effect):
    low = effect.lower()
    if low.startswith(("veh_paint", "veh_shadow")):
        return (0.25, 0.3, 0.45, 1.0)       # the game picks the car's paint colour
    if low.startswith("veh_glass"):
        return (0.05, 0.06, 0.07, 1.0)
    if has_plain_colour(effect):
        return (0.02, 0.02, 0.02, 1.0)      # black, unless its numbers say otherwise
    return (0.6, 0.6, 0.6, 1.0)


def _preview_node(tree, effect):
    """Effects without a colour texture (paint: Blur picks the colour; untextured parts):
    a plain-colour image node, not connected, so Solid view / Workbench show that colour
    instead of a damage or scratch map. Preview only: it isn't exported."""
    name = f"Blur preview: {effect.rsplit('.', 1)[0]}"
    img = bpy.data.images.get(name)
    if img is None:
        img = bpy.data.images.new(name, 8, 8)
        img.generated_color = _preview_colour(effect)
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.name = tex.label = PREVIEW_NODE
    tex.image = img
    tex.location = (-420, 560)
    return tex


def preview_image(mat):
    """The plain preview colour image of a material, or None."""
    node = mat.node_tree.nodes.get(PREVIEW_NODE) if getattr(mat, "node_tree", None) else None
    return node.image if node is not None else None


def assign_image(mat, input_name, img):
    """Puts `img` in the material's texture slot `input_name` (its Image Texture node)."""
    tex = mat.node_tree.nodes.get(input_name)
    if tex is None or tex.type != "TEX_IMAGE":
        return False
    tex.image = img
    if texture_role(input_name) != "color":
        img.colorspace_settings.name = "Non-Color"
    else:
        mat.node_tree.nodes.active = tex
    return True


def group_node(mat):
    """The material's Blur Shader node, or None."""
    tree = getattr(mat, "node_tree", None)
    if tree is None:
        return None
    for node in tree.nodes:
        if node.type == "GROUP" and node.node_tree is not None and "blur_effect" in node.node_tree:
            return node
    return None


def material_effect(mat):
    node = group_node(mat)
    return node.node_tree["blur_effect"] if node is not None else mat.get("blur_effect", "")
