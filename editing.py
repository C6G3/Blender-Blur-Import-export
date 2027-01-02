"""The Blur tab in the sidebar of the 3D view (N), and what its buttons do: parts, pivots, collision, and a check of the model.

What they change is what the exporter reads: a new part is an empty with "blur_new", a part's name is its "blur_name", its
zero point is its "blur_matrix", and a new collision shape is a mesh with "blur_collision" but no "blur_shape".
"""

import os
import re
import tempfile
import textwrap

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from bpy_extras.io_utils import ImportHelper
from mathutils import Matrix, Vector

from . import animation, camera, donor, exporter, importer, lamps, materials, shapes, wheels
from .blur import collision, names, parts
from .blur import model as blurmodel

LARGEST = 4096          # pixels; the game's own pictures go up to 2048
_found = {"model": "", "lines": []}      # what Check Model said last: [(icon, text, name of the object)]


def _flat(matrix):
    return [x for row in matrix for x in row]


def _in_model(root, obj):
    return exporter._world(root).inverted_safe() @ exporter._world(obj)


def _put(obj, place):
    """Puts an object somewhere, whatever it hangs on. place: in the world. (matrix_world isn't kept up to date for objects in
    hidden collections.)"""
    above = exporter._world(obj.parent) if obj.parent is not None else Matrix.Identity(4)
    obj.matrix_basis = (above @ obj.matrix_parent_inverse).inverted_safe() @ place


def _hang(obj, on):
    """Hangs an object on another one, where it is."""
    place = exporter._world(obj)
    obj.parent = on
    obj.matrix_parent_inverse.identity()
    _put(obj, place)


class _OnPart:
    """For what needs a part of a model: click it, or anything that hangs on it."""

    @classmethod
    def poll(cls, context):
        if context.mode != "OBJECT":
            cls.poll_message_set("Only in Object Mode")
            return False
        if animation.part_of(context.active_object) is None:
            cls.poll_message_set("Click a part of an imported Blur model first")
            return False
        return True


# ---- parts ---------------------------------------------------------------------------------------

def _about_name(root, name, own=None):
    """What there is to say about the name of a part: (icon, text), or None."""
    for obj in animation.part_objects(root):
        if obj is own:
            continue
        other = animation.part_name(obj)
        if other.lower() == name.lower():
            return "ERROR", f"There is a part called {other} already"
        if names.meaning(name) is not None and names.meaning(name) == names.meaning(other):
            return "ERROR", f"To the game this is the same part as {other}: only one of them will work"
    if not any(e.lower().startswith("veh_") for e in str(root.get("blur_effects", "")).split(";")):
        return None
    if names.meaning(name) is not None:
        return "CHECKMARK", "The game knows this name and treats the part accordingly"
    lamp = names.numbered_lamp(name)
    if lamp is not None:
        return "PLUGIN", f"For the plugin BlurAddOns: one more lamp like {lamp}, which goes on and off with it. The plain game only draws it"
    word = names.for_plugin(name)
    if word is not None:
        return "PLUGIN", f"For the plugin BlurAddOns: {names.PLUGIN[word]}. The plain game only draws it"
    return "INFO", "Not a name that the game knows: it draws the part, and nothing more"


class BLUR_OT_new_part(bpy.types.Operator):
    """Add a part to the list of the model. It hangs on the active part and has its pivot at the 3D cursor; what is selected
    besides goes into it"""

    bl_idname = "object.blur_new_part"
    bl_label = "New Part"
    bl_options = {"REGISTER", "UNDO"}

    name: StringProperty(name="Name", default="e_Extra_1", description="What the part is called in the game. A name like "
                         "e_Door_Left makes it a door")
    take: BoolProperty(name="Take the Selected Meshes", default=True,
                       description="Hang the selected meshes on the new part, where they are")

    @classmethod
    def poll(cls, context):
        if context.mode != "OBJECT" or exporter.model_root(context.active_object) is None:
            cls.poll_message_set("In Object Mode, click the part that the new one shall hang on")
            return False
        return True

    def invoke(self, context, event):
        root, number = exporter.model_root(context.active_object), 1
        taken = {animation.part_name(o).lower() for o in animation.part_objects(root)}
        while f"e_extra_{number}" in taken:
            number += 1
        self.name = f"e_Extra_{number}"
        return context.window_manager.invoke_props_dialog(self, width=380)

    def draw(self, context):
        self.layout.prop(self, "name")
        self.layout.prop(self, "take")
        about = _about_name(exporter.model_root(context.active_object), self.name)
        if about is not None:
            self.layout.label(text=about[1], icon=about[0])

    def execute(self, context):
        active = context.active_object
        root = exporter.model_root(active)
        name = self.name.strip()
        if not name:
            self.report({"ERROR"}, "The part needs a name")
            return {"CANCELLED"}
        about = _about_name(root, name)
        if about is not None and about[0] == "ERROR":
            self.report({"ERROR"}, about[1])
            return {"CANCELLED"}
        on = animation.part_of(active) or root
        meshes = [o for o in context.selected_objects if o.type == "MESH" and "blur_collision" not in o] if self.take else []
        part = bpy.data.objects.new(name, None)
        part.empty_display_type = "PLAIN_AXES"
        part.empty_display_size = 0.1
        part["blur_new"] = True
        part["blur_name"] = name
        for coll in on.users_collection:
            coll.objects.link(part)
        part.parent = on
        turn = exporter._world(on).to_quaternion().to_matrix().to_4x4()
        _put(part, Matrix.Translation(context.scene.cursor.location) @ turn)
        for obj in meshes:
            _hang(obj, part)
        for obj in context.selected_objects:
            obj.select_set(False)
        part.select_set(True)
        context.view_layer.objects.active = part
        self.report({"INFO"}, f"{name} hangs on {animation.part_name(on) if on is not root else 'the model itself'}"
                    + (f" and has {len(meshes)} mesh(es)" if meshes else ""))
        return {"FINISHED"}


class BLUR_OT_rename_part(_OnPart, bpy.types.Operator):
    """Give the part another name in the game. What a part of a car does follows from its name"""

    bl_idname = "object.blur_rename_part"
    bl_label = "Rename Part"
    bl_options = {"REGISTER", "UNDO"}

    name: StringProperty(name="Name")

    def invoke(self, context, event):
        self.name = animation.part_name(animation.part_of(context.active_object))
        return context.window_manager.invoke_props_dialog(self, width=380)

    def draw(self, context):
        self.layout.prop(self, "name")
        part = animation.part_of(context.active_object)
        about = _about_name(exporter.model_root(part), self.name, part)
        if about is not None:
            self.layout.label(text=about[1], icon=about[0])

    def execute(self, context):
        part, name = animation.part_of(context.active_object), self.name.strip()
        about = _about_name(exporter.model_root(part), name, part)
        if not name or about is not None and about[0] == "ERROR":
            self.report({"ERROR"}, about[1] if name else "The part needs a name")
            return {"CANCELLED"}
        part["blur_name"] = part.name = name
        return {"FINISHED"}


class BLUR_OT_set_pivot(_OnPart, bpy.types.Operator):
    """Give the part another pivot, the point it turns about in the game. Nothing moves"""

    bl_idname = "object.blur_set_pivot"
    bl_label = "Set Pivot"
    bl_options = {"REGISTER", "UNDO"}

    to: EnumProperty(name="To", items=(
        ("CURSOR", "3D Cursor", "The pivot goes to the 3D cursor"),
        ("EMPTY", "Where the Empty Is", "After moving a part: the pivot goes along with it. Otherwise it stays where the file "
                                        "has it, and only what is drawn moves")))

    def execute(self, context):
        part = animation.part_of(context.active_object)
        root = exporter.model_root(part)
        if animation._is_animated(part) or part.parent is not None and "blur_hinge" in part.parent:
            self.report({"ERROR"}, f"{part.name} is animated or has a hinge: remove that first")
            return {"CANCELLED"}
        place = exporter._world(part)
        if self.to == "CURSOR":
            place = Matrix.Translation(context.scene.cursor.location) @ Matrix.Translation(-place.translation) @ place
            below = {child: exporter._world(child) for child in part.children}
            _put(part, place)
            for child, where in below.items():
                _put(child, where)
        location, turn, _scale = _in_model(root, part).decompose()
        part["blur_pivot"] = True           # chosen by hand: a wheel's isn't put into its tyre any more
        # (only its place is written, not how the empty is turned or scaled)
        file_turn = Matrix([part["blur_matrix"][i:i + 4] for i in range(0, 16, 4)]).to_quaternion() if "blur_matrix" in part else turn
        if "blur_new" not in part:
            part["blur_matrix"] = _flat(Matrix.LocRotScale(location, file_turn, None))
        self.report({"INFO"}, f"{animation.part_name(part)} turns about ({location.x:.3f}, {location.y:.3f}, {location.z:.3f})")
        return {"FINISHED"}


# ---- collision ------------------------------------------------------------------------------------

def _shape_object(kind, points, name):
    """A mesh for a new collision shape around these points, in their space."""
    if kind == "hull":
        corners, triangles, _off = shapes.fitted(points, mirrored=False)
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(corners.tolist(), [], triangles.tolist())
        return mesh, Vector((0, 0, 0))
    low = Vector([min(p[k] for p in points) for k in range(3)])
    high = Vector([max(p[k] for p in points) for k in range(3)])
    half, middle = (high - low) / 2, (high + low) / 2
    half = Vector([max(x, 0.005) for x in half])
    radius, tall = max(half.x, half.y), half.z * 2
    shape = {"box": {"type": 2, "half": (half.x, half.z, half.y)}, "sphere": {"type": 4, "radius": max(half)},
             "cylinder": {"type": 6, "height": tall, "radius": radius}, "cone": {"type": 15, "height": tall, "radius": radius},
             "capsule": {"type": 5, "height": max(tall - 2 * radius, 0.01), "radius": radius}}[kind]
    mesh = importer._shape_mesh(shape, name)
    mesh.name = name
    return mesh, middle


class BLUR_OT_add_collision(_OnPart, bpy.types.Operator):
    """Make the part solid: adds a collision shape around the selected meshes, or around all that the part draws"""

    bl_idname = "object.blur_add_collision"
    bl_label = "Add Collision Shape"
    bl_options = {"REGISTER", "UNDO"}

    kind: EnumProperty(name="Shape", default="hull", items=[(k, k.capitalize(), d) for k, d in (
        ("hull", "Close around the mesh, without dents"), ("box", "The fastest for the game"), ("sphere", "A ball"),
        ("cylinder", "Upright"), ("capsule", "A cylinder with round ends, upright"), ("cone", "Upright, its tip on top"))])
    surface: EnumProperty(name="Surface", items=[(s, s, "What it is made of") for s in collision.SURFACES])

    def execute(self, context):
        part = animation.part_of(context.active_object)
        root = exporter.model_root(part)
        if "blur_shapes" not in root:
            self.report({"ERROR"}, "Import the model with its collision first (Collision, in the import window)")
            return {"CANCELLED"}
        chosen = [o for o in context.selected_objects if o.type == "MESH" and "blur_collision" not in o]
        chosen = chosen or [o for o in part.children if o.type == "MESH" and "blur_collision" not in o
                            and not o.get("blur_shadow") and not o.get("blur_lod", 0)]
        back = exporter._world(part).inverted_safe()
        points = [back @ exporter._world(o) @ v.co for o in chosen for v in o.data.vertices]
        if len(points) < 4:
            self.report({"ERROR"}, "Nothing to put a shape around: select a mesh as well")
            return {"CANCELLED"}
        name = f"COL {animation.part_name(part)} {self.kind}"
        mesh, middle = _shape_object(self.kind, points, name)
        mesh.materials.clear()
        mesh.materials.append(importer._surface_material(self.surface))
        obj = bpy.data.objects.new(name, mesh)
        obj["blur_collision"] = self.kind
        obj.display_type = "WIRE"
        for coll in part.users_collection:
            coll.objects.link(obj)
        obj.parent = part
        obj.matrix_basis = Matrix.Translation(middle)
        for other in context.selected_objects:
            other.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        self.report({"INFO"}, f"{name}: move and scale it as you like")
        return {"FINISHED"}


# ---- a car on a donor -----------------------------------------------------------------------------

class _OnCar:
    """For what works on the collection that is chosen as My Car."""

    @classmethod
    def poll(cls, context):
        chosen = donor.settings(context)
        if context.mode != "OBJECT":
            cls.poll_message_set("Only in Object Mode")
            return False
        if chosen is None or chosen.car is None or cls.needs_donor and chosen.donor is None:
            cls.poll_message_set("Choose the donor and your car above" if cls.needs_donor else "Choose your car above")
            return False
        return True

    def execute(self, context):
        chosen = donor.settings(context)
        try:
            lines = self.work(context, chosen)
        except (donor.DonorError, OSError) as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        for line in lines:
            self.report({"INFO"}, line)
        root = donor.root_in(chosen.car)
        _found["model"], _found["lines"] = root.name, [("CHECKMARK", line, "") for line in lines]
        return {"FINISHED"}


class BLUR_OT_add_missing(_OnCar, bpy.types.Operator):
    """Add the empties that every Blur car needs and yours lacks, with the names, parents and pivots of the donor. Your own
    empties stay. Click it again after you change the wheels"""

    bl_idname = "scene.blur_add_missing"
    bl_label = "Add Missing Essential Empties"
    bl_options = {"REGISTER", "UNDO"}
    needs_donor = True

    def work(self, context, chosen):
        return donor.add_missing(context, chosen.car, chosen.donor)


class BLUR_OT_generate_collision(_OnCar, bpy.types.Operator):
    """Make the shapes that your car hits things with: one for each part that is solid in the donor, and those around the whole
    car. Also makes the shadow. Click it again after you change the meshes"""

    bl_idname = "scene.blur_generate_collision"
    bl_label = "Generate Collision"
    bl_options = {"REGISTER", "UNDO"}
    needs_donor = False

    def work(self, context, chosen):
        return donor.generate(context, chosen.car, chosen.donor)


class BLUR_OT_bake_light(_OnCar, bpy.types.Operator):
    """Work out how much daylight reaches each corner of your meshes. The game doesn't do this by itself: without it a car looks
    flat. For all your meshes, or only for the selected ones. Do it last, and again after you change the shape"""

    bl_idname = "scene.blur_bake_light"
    bl_label = "Bake Light"
    bl_options = {"REGISTER", "UNDO"}
    needs_donor = False

    def work(self, context, chosen):
        return donor.bake_light(context, chosen.car, set(context.selected_objects))


class BLUR_OT_make_wheels(_OnCar, bpy.types.Operator, ImportHelper):
    """Blur keeps the spokes of a wheel in a file of their own. This takes them out of your car and makes that file. Choose the rim
    file of the donor for it: it is in models\\vehicles\\wheels and is called like the donor"""

    bl_idname = "scene.blur_make_wheels"
    bl_label = "Make Wheels"
    bl_options = {"REGISTER", "UNDO"}
    needs_donor = False

    filename_ext = ".model"
    filter_glob: StringProperty(default="*.model", options={"HIDDEN"})

    def work(self, context, chosen):
        said, numbers, _rim_root = wheels.make(context, chosen.car, self.filepath)
        name = f"{chosen.car.name} numbers"
        note = bpy.data.texts.get(name) or bpy.data.texts.new(name)
        note.clear()
        note.write("Write these numbers into the data of the car, in 26Viewer. Without them the wheels stand where the donor has them.\n")
        for table, title in (("handling", "<car> handling.bin"), ("car", "<car>.bin, AmaxVehicle")):
            note.write(f"\n{title}\n" + "".join(f"    {field} = {value}\n" for where, field, value in numbers if where == table))
        return said + [f"The numbers for the data of the car are in the text \"{name}\" (Text Editor): "
                       + ", ".join(f"{field} {value}" for _t, field, value in numbers)]


# ---- for a car that is there, with a donor or without -----------------------------------------------

class _OnOneCar:
    """For what works on the one model that is meant."""

    @classmethod
    def poll(cls, context):
        if context.mode != "OBJECT":
            cls.poll_message_set("Only in Object Mode")
            return False
        if len(model_roots(context)) != 1:
            cls.poll_message_set("Click a part of the car that you mean")
            return False
        return True


class BLUR_OT_close_wheels(_OnOneCar, bpy.types.Operator):
    """At speed the game takes the spokes and the lip away. Where the ring in a tyre ends too soon, one looks between the two then. This
    joins the rings to their tyres, on a car whose wheels are divided already. Make Wheels does it by itself"""

    bl_idname = "scene.blur_close_wheels"
    bl_label = "Close Wheel Gaps"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        root = model_roots(context)[0]
        try:
            lines = wheels.close(root)
        except donor.DonorError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        for line in lines:
            self.report({"INFO"}, line)
        _found["model"], _found["lines"] = root.name, [("CHECKMARK", line, "") for line in lines]
        return {"FINISHED"}


# ---- the camera behind the car --------------------------------------------------------------------

class BLUR_OT_add_chase_camera(_OnOneCar, bpy.types.Operator):
    """Put a camera behind the car, where the game has it in most of its cars, and look through it. Then move it until you like what
    you see: it stays in the middle and looks straight ahead, as in the game"""

    bl_idname = "scene.blur_add_chase_camera"
    bl_label = "Add Chase Camera"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        root = model_roots(context)[0]
        camera.look_through(context, camera.of(root) or camera.add(context, root))
        return {"FINISHED"}


class BLUR_OT_camera_numbers(_OnOneCar, bpy.types.Operator):
    """Work out the numbers of the camera for the data of the car. They are in the clipboard then, and in a text of this file"""

    bl_idname = "scene.blur_camera_numbers"
    bl_label = "Generate Camera Numbers"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        root = model_roots(context)[0]
        try:
            lines, said = camera.generate(root)
        except donor.DonorError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        context.window_manager.clipboard = "\n".join(lines) + "\n"
        name = f"{root.name} camera"
        note = bpy.data.texts.get(name) or bpy.data.texts.new(name)
        note.clear()
        note.write("Write these numbers into the data of the car, in 26Viewer: <car>.bin, AmaxChaseParam.\n\n" + "\n".join(lines) + "\n")
        said.append(f"{', '.join(line.strip() for line in lines)}. Copied, and in the text \"{name}\"")
        for line in said:
            self.report({"INFO"}, line)
        _found["model"], _found["lines"] = root.name, [("CHECKMARK", line, "") for line in said]
        return {"FINISHED"}


# ---- the lights in the cabin, which the plugin BlurAddOns makes -----------------------------------

class BLUR_OT_add_cabin_light(_OnOneCar, bpy.types.Operator):
    """Put a light into the cabin, for the plugin BlurAddOns: the plain game has none. It hangs at the selected lamp (e_CabinLight_...), or else
    at the 3D cursor. Then move and turn it as you like"""

    bl_idname = "scene.blur_add_cabin_light"
    bl_label = "Add Cabin Light"
    bl_options = {"REGISTER", "UNDO"}

    name: StringProperty(name="Name", default="Reading", description="What the light is called in BlurAddOns.json and in scripts: car.light(\"Reading\"). "
                         "Its lamp in the model is the part e_CabinLight_Reading")

    def invoke(self, context, event):
        lamp = lamps.lamp_at(context.active_object)
        if lamp is not None:
            self.name = lamp[0]
            return self.execute(context)
        return context.window_manager.invoke_props_dialog(self, width=380)

    def execute(self, context):
        root, name = model_roots(context)[0], " ".join(self.name.replace("_", " ").split())
        if not name:
            self.report({"ERROR"}, "The light needs a name")
            return {"CANCELLED"}
        there = lamps.called(root, name)
        lamp = lamps.lamp_at(context.active_object, name)
        place = lamp[1] if lamp is not None else context.scene.cursor.location
        lamps.show(context, there or lamps.add(context, root, name, place))
        self.report({"INFO"}, f"{name}: move it with G, turn it with R")
        return {"FINISHED"}


class BLUR_OT_cabin_lights(_OnOneCar, bpy.types.Operator):
    """Write down what the file BlurAddOns.json says about these lights. The lines are in the clipboard then, and in a text of this file"""

    bl_idname = "scene.blur_cabin_lights"
    bl_label = "Generate Light Settings"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        root = model_roots(context)[0]
        try:
            lines, said = lamps.generate(root)
        except donor.DonorError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        context.window_manager.clipboard = "\n".join(lines) + "\n"
        name = f"{root.name} cabin lights"
        note = bpy.data.texts.get(name) or bpy.data.texts.new(name)
        note.clear()
        note.write("Put these lines into the group \"lights\" of BlurAddOns.json in the add-on. The plugin BlurAddOns makes these lights: the plain game has none.\n\n"
                   + "\n".join(lines) + "\n")
        said.append(f"{len(lines) - 2} cabin light(s): copied, and in the text \"{name}\"")
        for line in said:
            self.report({"INFO"}, line)
        _found["model"], _found["lines"] = root.name, [("CHECKMARK", line, "") for line in said]
        return {"FINISHED"}


# ---- the check ------------------------------------------------------------------------------------

def check(context, root):
    """[(icon, text, object name)]: what stands in the way of a good export, and what the export would say."""
    found = []

    def say(icon, text, obj=None):
        if (icon, text) not in [(i, t) for i, t, _o in found]:
            found.append((icon, text, obj.name if obj is not None else ""))

    source = bpy.path.abspath(root["blur_model"])
    if os.path.isfile(source):
        for icon, text, obj in donor.check(context, root):
            say(icon, text, obj)
    else:
        say("ERROR", f"The original model isn't at {source}. The export starts from it: put it back, or choose it there")
    if "blur_donor" in root:
        whole = wheels.uncut(root)
        if whole:
            say("ERROR", "The spokes of the rims are still in the car. The game shows those of the rim file as well, so there are two rims in "
                "each wheel: click Make Wheels", whole[0])
    objects = exporter._model_objects(root)
    drawn = [o for o in objects if o.type == "MESH" and "blur_collision" not in o and not o.get("blur_shadow")]
    seen = {}
    for part in animation.part_objects(root):
        about = _about_name(root, animation.part_name(part), part)
        meaning = names.meaning(animation.part_name(part))
        if about is not None and about[0] == "ERROR" and ("blur_new" in part or meaning in seen):
            say("ERROR", f"{animation.part_name(part)}: {about[1]}", part)
        if meaning is not None:
            seen[meaning] = part
    pictures = {}
    for obj in drawn:
        if len(obj.data.polygons) == 0:
            continue
        if exporter._world(obj).determinant() < 0:
            say("ERROR", f"{obj.name} is mirrored by a negative scale, so its faces look inwards: Object > Apply > Scale, then "
                "flip its normals", obj)
        used = {p.material_index for p in obj.data.polygons}
        for i, slot in enumerate(obj.material_slots):
            mat = slot.material
            effect = materials.material_effect(mat) if mat is not None else ""
            if i not in used or not effect:
                continue
            slots = [n for n in materials.texture_inputs(effect) if n not in parts.DENTS]
            for name in slots:
                node = mat.node_tree.nodes.get(name)
                img = getattr(node, "image", None)
                if img is not None:
                    pictures[img] = obj
            if slots and not obj.data.uv_layers:
                say("ERROR", f"{obj.name} has no UV map, so its picture can't lie on it: unwrap it", obj)
            elif slots and "blur_new_effect" in mat and _smeared(obj, i):
                say("INFO", f"{obj.name}: {mat.name} was never laid out for a picture: unwrap it (UV > Unwrap)", obj)
    for img, obj in pictures.items():
        width, height = img.size
        if not width or not height:
            say("ERROR", f"The picture {img.name} is missing: {img.filepath or 'it has no file'}", obj)
        elif width & width - 1 or height & height - 1:
            say("ERROR", f"The picture {img.name} is {width} x {height}: the sides have to be 256, 512, 1024...", obj)
        elif max(width, height) > LARGEST:
            say("INFO", f"The picture {img.name} is {width} x {height}: the game's own go up to 2048", obj)
    if any(icon == "ERROR" and "original model" in text for icon, text, _o in found):
        return found
    # the export itself knows the rest best
    handle, path = tempfile.mkstemp(suffix=".model")
    os.close(handle)
    try:
        summary, notes = exporter.export_model(context, root, source, path)
        size = os.path.getsize(path)
        for note in dict.fromkeys(notes):
            subject = re.split(r", slot \d+|: ", note)[0]
            say("CHECKMARK" if any(news in note for news in exporter.NEWS) else "INFO", note, bpy.data.objects.get(subject))
        found.append(("CHECKMARK", f"It can be exported, {size / 1e6:.1f} MB: {summary}", ""))
    except (exporter.ExportError, blurmodel.ModelError, OSError) as e:
        say("ERROR", f"It can't be exported: {e}")
    finally:
        os.remove(path)
    order = {"ERROR": 0, "INFO": 1, "CHECKMARK": 2}
    return sorted(found, key=lambda line: order[line[0]])


def _smeared(obj, slot):
    """Whether all corners of a slot's faces are at one place on the picture."""
    layer = obj.data.uv_layers[0].data
    first = None
    for poly in obj.data.polygons:
        if poly.material_index == slot:
            for loop in poly.loop_indices:
                uv = layer[loop].uv
                if first is None:
                    first = uv.copy()
                elif (uv - first).length > 1e-4:
                    return False
    return True


class BLUR_OT_check_model(bpy.types.Operator):
    """Look for what would go wrong in the game or in the export. Nothing is written"""

    bl_idname = "scene.blur_check_model"
    bl_label = "Check Model"

    @classmethod
    def poll(cls, context):
        return bool(model_roots(context))

    def execute(self, context):
        roots = model_roots(context)
        if len(roots) != 1:
            self.report({"ERROR"}, "Several Blur models here: click any object of the one to check")
            return {"CANCELLED"}
        _found["model"], _found["lines"] = roots[0].name, check(context, roots[0])
        for icon, line, _obj in _found["lines"]:
            print(f"Blur check: {line}")
        errors = sum(icon == "ERROR" for icon, _l, _o in _found["lines"])
        self.report({"WARNING"} if errors else {"INFO"}, f"{roots[0].name}: {errors} problem(s), see the Blur tab" if errors
                    else f"{roots[0].name}: no problems")
        return {"FINISHED"}


class BLUR_OT_show_object(bpy.types.Operator):
    """Select the object that this is about"""

    bl_idname = "object.blur_show"
    bl_label = "Show"
    bl_options = {"UNDO", "INTERNAL"}

    name: StringProperty()

    def execute(self, context):
        obj = context.scene.objects.get(self.name)
        if obj is None or obj.name not in context.view_layer.objects:
            self.report({"INFO"}, f"{self.name} is hidden or gone")
            return {"CANCELLED"}
        for other in context.selected_objects:
            other.select_set(False)
        obj.hide_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        return {"FINISHED"}


# ---- the sidebar ----------------------------------------------------------------------------------

def model_roots(context):
    """The model that is meant: the user's own car while its donor or nothing is active; else the active object's, else the one
    that the selection belongs to, else the scene's."""
    active, mine = exporter.model_root(context.active_object), donor.chosen_root(context)
    if mine is not None and active in (None, donor.root_in(donor.settings(context).donor)):
        return [mine]
    if active is not None:
        return [active]
    picked = {exporter.model_root(o) for o in context.selected_objects}
    picked.discard(None)
    if not picked:
        picked = {o for o in context.scene.objects if "blur_model" in o}
    return sorted(picked, key=lambda o: o.name)


class _Side:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Blur"


class BLUR_PT_model(_Side, bpy.types.Panel):
    bl_label = "Model"

    def draw(self, context):
        layout = self.layout
        layout.operator_context = "INVOKE_DEFAULT"
        roots = model_roots(context)
        layout.operator("import_scene.blur_model", text="Import Model", icon="IMPORT")
        if not roots:
            return
        if len(roots) > 1:
            layout.label(text="Click a part of the model you mean", icon="INFO")
            return
        box = layout.box()
        box.label(text=roots[0].name, icon="OUTLINER_OB_EMPTY")
        box.label(text=os.path.basename(str(roots[0]["blur_model"])), icon="FILE")
        column = layout.column(align=True)
        column.operator(BLUR_OT_check_model.bl_idname, icon="CHECKMARK")
        column.operator("export_scene.blur_model", text="Export Model", icon="EXPORT")
        row = layout.row(align=True)
        row.operator("import_anim.blur_cycle", text="Import Animation")
        row.operator("export_anim.blur_cycle", text="Export")


class BLUR_PT_car(_Side, bpy.types.Panel):
    bl_label = "My Car"

    def draw(self, context):
        layout, chosen = self.layout, donor.settings(context)
        if chosen is None:
            return
        layout.use_property_split, layout.use_property_decorate = True, False
        column = layout.column()
        column.prop(chosen, "donor")
        column.prop(chosen, "car")
        column = layout.column(align=True)
        column.operator(BLUR_OT_add_missing.bl_idname, icon="EMPTY_AXIS")
        column.operator(BLUR_OT_generate_collision.bl_idname, icon="MOD_PHYSICS")
        row = column.row(align=True)
        row.operator_context = "INVOKE_DEFAULT"
        row.operator(BLUR_OT_make_wheels.bl_idname, text="Make Wheels…", icon="MESH_TORUS")
        column.operator(BLUR_OT_close_wheels.bl_idname, icon="MESH_CIRCLE")
        column.operator(BLUR_OT_bake_light.bl_idname, icon="LIGHT_SUN")


class BLUR_PT_camera(_Side, bpy.types.Panel):
    bl_label = "Chase Camera"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout, roots = self.layout, model_roots(context)
        layout.use_property_split, layout.use_property_decorate = True, False
        there = camera.of(roots[0]) if len(roots) == 1 else None
        if there is None:
            layout.operator(BLUR_OT_add_chase_camera.bl_idname, icon="OUTLINER_OB_CAMERA")
            return
        column = layout.column(align=True)
        for name in ("distance", "height", "tilt", "fov"):
            column.prop(there.blur_chase_view, name)
        column = layout.column(align=True)
        column.operator(BLUR_OT_add_chase_camera.bl_idname, text="Look Through It", icon="VIEW_CAMERA")
        column.operator(BLUR_OT_camera_numbers.bl_idname, icon="COPYDOWN")


class BLUR_PT_cabin(_Side, bpy.types.Panel):
    bl_label = "Cabin Lights (BlurAddOns)"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout, roots = self.layout, model_roots(context)
        layout.operator_context = "INVOKE_DEFAULT"
        column = layout.column(align=True)
        column.scale_y = 0.8
        column.label(text="A function of the plugin,", icon="PLUGIN")
        column.label(text="not of the game", icon="BLANK1")
        layout.operator(BLUR_OT_add_cabin_light.bl_idname, icon="LIGHT_SPOT")
        lights = lamps.of(roots[0]) if len(roots) == 1 else []
        if not lights:
            return
        column = layout.column(align=True)
        for light in lights:
            column.operator(BLUR_OT_show_object.bl_idname, text=str(light[lamps.MARK]), icon="LIGHT_SPOT",
                            depress=light == context.active_object).name = light.name
        light = context.active_object
        if light in lights:
            layout.use_property_split, layout.use_property_decorate = True, False
            column = layout.column(align=True)
            column.prop(light, f'["{lamps.MARK}"]', text="Name")
            column.prop(light.data, "spot_size", text="Angle")
            column.prop(light.blur_cabin_light_view, "reach")
            column.prop(light.data, "color", text="Color")
            column.prop(light.blur_cabin_light_view, "intensity")
        layout.operator(BLUR_OT_cabin_lights.bl_idname, icon="COPYDOWN")


class BLUR_PT_check(_Side, bpy.types.Panel):
    bl_label = "Check"

    @classmethod
    def poll(cls, context):
        return bool(_found["lines"]) and [r.name for r in model_roots(context)] == [_found["model"]]

    def draw(self, context):
        wide = max(int(context.region.width / 7.5) - 11, 24)
        for icon, text, name in _found["lines"][:40]:
            box = self.layout.box()
            row = box.row()
            column = row.column(align=True)
            column.scale_y = 0.8
            for i, piece in enumerate(textwrap.wrap(text, wide)):
                column.label(text=piece, icon="BLANK1" if i else icon)
            if name:
                row.operator(BLUR_OT_show_object.bl_idname, text="", icon="RESTRICT_SELECT_OFF", emboss=False).name = name


class BLUR_PT_part(_Side, bpy.types.Panel):
    bl_label = "Part"

    def draw(self, context):
        layout = self.layout
        layout.operator_context = "INVOKE_DEFAULT"
        layout.operator("object.blur_add_hinge", text="Add Hinge at 3D Cursor", icon="EMPTY_ARROWS")
        if exporter.model_root(context.active_object) is None:
            return
        part = animation.part_of(context.active_object)
        if part is not None:
            row = layout.row(align=True)
            row.label(text=animation.part_name(part), icon="EMPTY_AXIS")
            row.operator(BLUR_OT_rename_part.bl_idname, text="", icon="GREASEPENCIL")
            above = animation.part_of(part.parent)
            layout.label(text=f"hangs on {animation.part_name(above) if above is not None else 'the model itself'}")
        layout.operator(BLUR_OT_new_part.bl_idname, icon="ADD")
        column = layout.column(align=True)
        column.label(text="Pivot")
        row = column.row(align=True)
        row.operator(BLUR_OT_set_pivot.bl_idname, text="To 3D Cursor", icon="PIVOT_CURSOR").to = "CURSOR"
        row.operator(BLUR_OT_set_pivot.bl_idname, text="To Empty").to = "EMPTY"
        layout.operator_menu_enum(BLUR_OT_add_collision.bl_idname, "kind", icon="MOD_PHYSICS")
        obj = context.active_object
        if obj is not None and obj.type == "MESH" and "blur_collision" not in obj:
            mat = obj.active_material
            effect = materials.material_effect(mat) if mat is not None else ""
            column = layout.column(align=True)
            column.label(text="Effect of the active material")
            column.operator("material.blur_set_effect", text=effect.rsplit(".", 1)[0] or "Choose...", icon="MATERIAL")


CLASSES = (donor.BLUR_PG_car, camera.BLUR_PG_chase, lamps.BLUR_PG_cabin_light, BLUR_OT_add_chase_camera, BLUR_OT_camera_numbers, BLUR_OT_add_cabin_light,
           BLUR_OT_cabin_lights, BLUR_OT_add_missing, BLUR_OT_generate_collision, BLUR_OT_make_wheels, BLUR_OT_close_wheels, BLUR_OT_bake_light, BLUR_OT_new_part, BLUR_OT_rename_part, BLUR_OT_set_pivot, BLUR_OT_add_collision, BLUR_OT_check_model,
           BLUR_OT_show_object, BLUR_PT_model, BLUR_PT_car, BLUR_PT_camera, BLUR_PT_cabin, BLUR_PT_check, BLUR_PT_part)
