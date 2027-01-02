"""Lights in the cabin of a car, for the plugin BlurAddOns.

The game has no light that falls into a cabin; the plugin makes it, and the BlurAddOns.json of the car says where it hangs, what it is aimed
at, how wide and how far it shines, and its colour. Here it is a spot light of Blender that hangs on the car. Nothing is kept beside it:
what the light itself says is what goes into the file.
"""

import json
import math

import bpy
from bpy.props import FloatProperty
from mathutils import Matrix, Vector

from . import animation, donor, exporter

MARK = "blur_cabin_light"       # on the light: its name in the file
LAMP = "cabinlight"             # the part that one sees of it is called e_CabinLight_..., in any writing
MOST = 3                        # so many shine at the same time
USUAL = {"angle": 75.0, "reach": 1.3, "intensity": 1.0, "colour": (1.0, 0.88, 0.7)}
WATTS = 20.0                    # a spot light with so many looks like one with intensity 1 in the game, half a metre away


def _letters(name):
    """To the plugin, "Reading Left", "reading_left" and "READINGLEFT" are the same."""
    return "".join(c for c in name.lower() if c.isalnum())


def of(root):
    """All lights of a car, by their names."""
    return sorted((o for o in root.children_recursive if o.type == "LIGHT" and MARK in o), key=lambda o: str(o[MARK]).lower()) if root is not None else []


def called(root, name):
    """The light of a car with this name, or nothing."""
    return next((light for light in of(root) if _letters(str(light[MARK])) == _letters(name)), None)


def _lamp_name(part):
    """"Reading Left" for the part e_CabinLight_Reading_Left, or nothing."""
    name = animation.part_name(part)
    words = [word for word in name.split("_") if word and word.lower() != "e"]
    return " ".join(words[1:]) if words and words[0].lower() == LAMP and len(words) > 1 else ""


def lamp_at(obj, name=None):
    """(the name, the place in the world) of the lamp that is selected, or nothing. name: only when it is called like this."""
    part = animation.part_of(obj)
    if part is None or not _lamp_name(part) or (name is not None and _letters(_lamp_name(part)) != _letters(name)):
        return None
    corners = [exporter._world(o) @ Vector(corner) for o in part.children if o.type == "MESH" and "blur_collision" not in o for corner in o.bound_box]
    return _lamp_name(part), sum(corners, Vector()) / len(corners) if corners else exporter._world(part).translation


def add(context, root, name, place):
    """A light at a place in the world, aimed down."""
    data = bpy.data.lights.new(f"Cabin Light {name}", "SPOT")
    light = bpy.data.objects.new(data.name, data)
    light[MARK] = name
    (root.users_collection[0] if root.users_collection else context.scene.collection).objects.link(light)
    light.parent = root
    light.matrix_parent_inverse.identity()
    light.matrix_basis = Matrix.Translation(exporter._world(root).inverted_safe() @ place)
    light.empty_display_size = 0.05
    data.spot_size, data.spot_blend = math.radians(USUAL["angle"]), 0.45
    data.color = USUAL["colour"]
    data.shadow_soft_size = 0.01
    data.show_cone = False
    data.use_custom_distance = True
    data.cutoff_distance = USUAL["reach"]
    data.energy = WATTS * USUAL["intensity"]
    return light


def show(context, light):
    """Selects a light, and lets the 3D views show what it does."""
    for obj in context.selected_objects:
        obj.select_set(False)
    light.select_set(True)
    context.view_layer.objects.active = light
    for area in context.screen.areas if context.screen is not None else ():
        if area.type == "VIEW_3D":
            shading = area.spaces.active.shading
            if shading.type in ("SOLID", "WIREFRAME"):
                shading.type = "MATERIAL"
            shading.use_scene_lights = True


def _short(number, digits=3):
    number = round(number, digits) + 0.0
    return int(number) if number == int(number) else number


def _as_in_game(vector):
    """Right, up, forward."""
    return [_short(vector.x), _short(vector.z), _short(vector.y)]


def settings_of(light):
    """What the file says about a light."""
    root = exporter.model_root(light)
    place = exporter._world(root).inverted_safe() @ exporter._world(light)
    data = light.data
    ahead = place.to_quaternion() @ Vector((0, 0, -1))
    return {"from": _as_in_game(place.translation), "towards": _as_in_game(place.translation + ahead * data.cutoff_distance),
            "angle": _short(math.degrees(data.spot_size), 1), "reach": _short(data.cutoff_distance, 2),
            "colour": "".join(f"{round(max(0.0, min(1.0, level)) * 255):02X}" for level in data.color), "intensity": _short(data.energy / WATTS, 2)}


def generate(root):
    """(the lines for the file, what there is to say about them)."""
    lights = of(root)
    if not lights:
        raise donor.DonorError("Click Add Cabin Light first")
    said, names = [], [str(light[MARK]) for light in lights]
    for number, name in enumerate(names):
        if _letters(name) in map(_letters, names[:number]):
            raise donor.DonorError(f"Two lights are called {name}: change one of the names")
    if len(lights) > MOST:
        said.append(f"The plugin lets {MOST} lights shine at the same time. If more are on, the others only glow")
    lamps = {_letters(_lamp_name(part)) for part in animation.part_objects(root)}
    for name in names:
        if _letters(name) not in lamps:
            said.append(f"There is no lamp for {name}. The light shines, but nobody sees where it comes from: give the lamp the name e_CabinLight_{name.replace(' ', '_')}")
    rows = [f"    {json.dumps(str(light[MARK]))}: {{ \"cookie\": {json.dumps(settings_of(light))[1:-1].join(('{ ', ' }'))} }}" for light in lights]
    return ['"cabin": {', *(row + "," for row in rows[:-1]), rows[-1], "}"], said


# ---- the numbers in the sidebar --------------------------------------------------------------------

class BLUR_PG_cabin_light(bpy.types.PropertyGroup):
    """What a light says now. To write a number here changes the light."""

    reach: FloatProperty(name="Reach", unit="LENGTH", min=0.05, max=20, soft_max=3, precision=2,
                         get=lambda self: self.id_data.data.cutoff_distance, set=lambda self, value: setattr(self.id_data.data, "cutoff_distance", value),
                         description="How far the light goes. At this distance nothing is left of it")
    intensity: FloatProperty(name="Intensity", min=0, max=100, soft_max=5, precision=2,
                             get=lambda self: self.id_data.data.energy / WATTS, set=lambda self, value: setattr(self.id_data.data, "energy", value * WATTS),
                             description="1 is a reading lamp")
