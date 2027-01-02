"""The camera behind the car, which the game has in a race.

It isn't in the model. The data of a car has four numbers for it, AmaxChaseParam in <car>.bin, which were measured on a car that stands
still: Distance says how far behind the zero point of the car it is and Height how far above it, both along the car's own axes, Tilt
how many degrees it looks up (less than 0: down), and Fov what it sees from the bottom to the top of the screen. It is always in the
middle, looks straight ahead, and never leans.
"""

import math

import bpy
from bpy.props import FloatProperty
from mathutils import Euler, Matrix, Vector

from . import donor, exporter

MARK = "blur_chase"
USUAL = {"distance": 4.65, "height": 1.4, "tilt": -8.0, "fov": 65.0}        # of most cars of the game: 50 of its 67 records
BESIDE, TURNED = 0.01, math.radians(0.5)        # metres and an angle that are worth a word


def of(root):
    """The chase camera of a car, or None."""
    return next((o for o in root.children if o.type == "CAMERA" and MARK in o), None) if root is not None else None


def _seen(camera):
    """(its place in the car, where it looks, which way is up for it)"""
    root = exporter.model_root(camera)
    place = (exporter._world(root).inverted_safe() if root is not None else Matrix.Identity(4)) @ exporter._world(camera)
    turn = place.to_quaternion()
    return place.translation, turn @ Vector((0, 0, -1)), turn @ Vector((0, 1, 0))


def numbers(camera):
    """{distance, height, tilt, fov} of a camera, wherever it is."""
    place, ahead, _up = _seen(camera)
    frame = camera.data.view_frame(scene=bpy.context.scene)
    top, bottom = max(p.y for p in frame), min(p.y for p in frame)
    return {"distance": -place.y, "height": place.z, "tilt": math.degrees(math.atan2(ahead.z, math.hypot(ahead.x, ahead.y))),
            "fov": math.degrees(2 * math.atan((top - bottom) / 2 / max(-frame[0].z, 1e-6)))}


def put(camera, **changed):
    """Puts a camera where the game would have it with these numbers: in the middle, and looking straight ahead."""
    now = numbers(camera) | changed
    camera.matrix_parent_inverse.identity()
    camera.rotation_mode = "XYZ"
    camera.matrix_basis = Matrix.LocRotScale(Vector((0, -now["distance"], now["height"])),
                                             Euler((math.radians(90 + now["tilt"]), 0, 0)), None)
    camera.data.type, camera.data.sensor_fit = "PERSP", "VERTICAL"
    camera.data.shift_x = camera.data.shift_y = 0
    camera.data.angle = math.radians(now["fov"])


def add(context, root):
    """A camera where the game has it in most cars. Moving it by hand keeps it in the middle and straight."""
    camera = bpy.data.objects.new("Chase Camera", bpy.data.cameras.new("Chase Camera"))
    camera[MARK] = True
    camera.data.clip_end = 1000
    (root.users_collection[0] if root.users_collection else context.scene.collection).objects.link(camera)
    camera.parent = root
    put(camera, **USUAL)
    camera.lock_location = True, False, False
    camera.lock_rotation = False, True, True
    return camera


def look_through(context, camera):
    """Makes it the camera of the scene, and shows the 3D views through it."""
    context.scene.camera = camera
    for obj in context.selected_objects:
        obj.select_set(False)
    camera.select_set(True)
    context.view_layer.objects.active = camera
    for area in context.screen.areas if context.screen is not None else ():
        if area.type == "VIEW_3D":
            area.spaces.active.region_3d.view_perspective = "CAMERA"


def lines_of(camera):
    """The numbers as the file of the car has them."""
    now = numbers(camera)
    return [f"    {name} = {round(now[key], digits) + 0.0:.7g}"
            for name, key, digits in (("Distance", "distance", 3), ("Height", "height", 3), ("Fov", "fov", 2), ("Tilt", "tilt", 2))]


def generate(root):
    """(the lines for the file, what there is to say about them). The camera goes to where the game will have it."""
    camera = of(root)
    if camera is None:
        raise donor.DonorError("Click Add Chase Camera first")
    place, ahead, up = _seen(camera)
    if -place.y < 0.1:
        raise donor.DonorError("The camera is in front of the center of the car: move it behind the car")
    said = []
    if abs(place.x) > BESIDE:
        said.append(f"The camera was {abs(place.x):.2f} m beside the middle of the car. The game has it in the middle, so it is there now")
    side = abs(math.atan2(ahead.x, ahead.y))
    if side > TURNED or abs(math.asin(max(-1, min(1, up.x)))) > TURNED:
        said.append("The camera was turned to the side. In the game it looks straight ahead, so it does so now")
    put(camera)
    return lines_of(camera), said


# ---- the numbers in the sidebar --------------------------------------------------------------------

def _reads(key):
    return lambda self: numbers(self.id_data)[key]


def _writes(key):
    return lambda self, value: put(self.id_data, **{key: value})


class BLUR_PG_chase(bpy.types.PropertyGroup):
    """What the camera says now. To write a number here moves it."""

    distance: FloatProperty(name="Distance", unit="LENGTH", min=0.1, soft_max=15, precision=3, get=_reads("distance"), set=_writes("distance"),
                            description="From the center of the car to the camera behind it")
    height: FloatProperty(name="Height", unit="LENGTH", soft_min=0, soft_max=6, precision=3, get=_reads("height"), set=_writes("height"),
                          description="From the center of the car up to the camera. The center is as high as the middle of the wheels")
    tilt: FloatProperty(name="Tilt", min=-89, max=89, precision=2, get=_reads("tilt"), set=_writes("tilt"),
                        description="In degrees. Less than 0: the camera looks down")
    fov: FloatProperty(name="Field of View", min=10, max=150, precision=2, get=_reads("fov"), set=_writes("fov"),
                       description="In degrees, from the bottom to the top of the screen. Almost all cars of the game have 65")
