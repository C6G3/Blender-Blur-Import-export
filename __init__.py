"""Blur Model Tools: Blur (2010) .model files in Blender.

File > Import > Blur Model (.model) brings in a model with its part hierarchy,
materials (Blur effects as node groups) and the textures stored in it.
File > Export > Blur Model (.model) writes it back with the meshes' edits.
File > Import and Export > Blur Animation (.cycle) do the same for the way its
parts move: keyframes on the empties that stand for them.
Material Properties > Blur Material picks a Blur effect for any material and
wires up its texture slots. The Blur tab in the sidebar of the 3D view (N) has all
of it in one place, with tools for parts, pivots, hinges and collision, and a
check. It also builds a car of your own on one of the game's (donor.py), and
works out the numbers for the camera behind it (camera.py) and for lights in its
cabin (lamps.py).
"""

import os
import textwrap
import time

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy_extras.io_utils import ExportHelper, ImportHelper

from . import animation, camera, donor, editing, exporter, importer, lamps, materials
from .blur import cycle
from .blur import model as blurmodel


class BLUR_OT_import_model(bpy.types.Operator, ImportHelper):
    """Import a Blur .model file (parts, materials and textures)"""

    bl_idname = "import_scene.blur_model"
    bl_label = "Import Blur Model"
    bl_options = {"REGISTER", "UNDO", "PRESET"}

    filename_ext = ".model"
    filter_glob: StringProperty(default="*.model", options={"HIDDEN"})
    all_lods: BoolProperty(name="All Detail Levels", default=False,
                           description="Also import the lower detail levels (each in its own hidden collection)")
    shadows: BoolProperty(name="Shadow Hulls", default=True,
                          description="Import the shadow hulls (hidden collection)")
    collisions: BoolProperty(name="Collision", default=True,
                             description="Import the collision shapes (hidden collection; each triangle's "
                                         "surface, e.g. Metal or Glass, is its material)")

    def execute(self, context):
        started = time.perf_counter()
        try:
            importer.import_model(context, self.filepath, self.all_lods, self.shadows, self.collisions)
        except (blurmodel.ModelError, OSError) as e:
            self.report({"ERROR"}, f"Can't import {self.filepath}: {e}")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Imported {os.path.basename(self.filepath)} in {time.perf_counter() - started:.1f} s")
        return {"FINISHED"}


_roots = editing.model_roots


class BLUR_OT_export_model(bpy.types.Operator, ExportHelper):
    """Write the imported Blur model back, with the meshes' edits (geometry of existing parts)"""

    bl_idname = "export_scene.blur_model"
    bl_label = "Export Blur Model"

    filename_ext = ".model"
    filter_glob: StringProperty(default="*.model", options={"HIDDEN"})
    source: StringProperty(name="Original Model", subtype="FILE_PATH",
                           description="The .model file this was imported from: the export starts from it "
                                       "and replaces the edited parts")

    @classmethod
    def poll(cls, context):
        return bool(_roots(context))

    def invoke(self, context, event):
        roots = _roots(context)
        if len(roots) == 1:
            self.source = roots[0]["blur_model"]
            base = os.path.splitext(os.path.basename(self.source))[0]
            self.filepath = os.path.join(os.path.dirname(self.source), base + "_edited.model")
        return super().invoke(context, event)

    def execute(self, context):
        roots = _roots(context)
        if len(roots) != 1:
            self.report({"ERROR"}, "Several Blur models here: click any object of the one to export")
            return {"CANCELLED"}
        root = roots[0]
        if "blur_donor" in root:
            try:
                donor.refresh(context, root)
            except donor.DonorError as e:
                self.report({"ERROR"}, f"Can't export: {e}")
                return {"CANCELLED"}
        source = bpy.path.abspath(self.source or root["blur_model"])
        if not os.path.isfile(source):
            self.report({"ERROR"}, f"The original model isn't at {source}: point Original Model at it")
            return {"CANCELLED"}
        if os.path.normcase(os.path.abspath(source)) == os.path.normcase(os.path.abspath(self.filepath)):
            self.report({"ERROR"}, "Export to a new file: the original model is what the export starts from")
            return {"CANCELLED"}
        started = time.perf_counter()
        try:
            summary, notes = exporter.export_model(context, root, source, self.filepath)
        except (exporter.ExportError, blurmodel.ModelError, OSError) as e:
            self.report({"ERROR"}, f"Can't export: {e}")
            return {"CANCELLED"}
        # a box only for what isn't in the file as it is here; the rest is for the console, and for Check Model
        notes = list(dict.fromkeys(notes))
        warnings = [n for n in notes if any(lost in n for lost in exporter.LOST)]
        for note in notes:
            self.report({"WARNING"} if note in warnings else {"INFO"}, note)
        self.report({"INFO"}, f"Exported {os.path.basename(self.filepath)} in {time.perf_counter() - started:.1f} s: {summary}")
        if warnings:
            _show(context, "Exported, but not everything as it is here", warnings)
        return {"FINISHED"}


def _show(context, title, lines, most=12):
    """A box with these lines, broken where they are long (without a window there is only the console)."""
    if bpy.app.background:
        return

    def draw(menu, _context):
        for line in lines[:most]:
            for i, piece in enumerate(textwrap.wrap(line, 110)):
                menu.layout.label(text=piece, icon="BLANK1" if i else "ERROR")
        if len(lines) > most:
            menu.layout.label(text=f"… and {len(lines) - most} more: Window > Toggle System Console", icon="BLANK1")

    context.window_manager.popup_menu(draw, title=title, icon="INFO")


def _effects_there(obj):
    """The effects that the model of an object has, or None when that isn't known."""
    root = exporter.model_root(obj)
    if root is None:
        return None
    if "blur_effects" not in root:          # imported with 0.3.1 or before
        source = bpy.path.abspath(root["blur_model"])
        try:
            root["blur_effects"] = ";".join(exporter.effects_of(source))
        except (blurmodel.ModelError, exporter.ExportError, OSError):
            return None
    return [e for e in root["blur_effects"].split(";") if e]


def _about_effect(obj, effect):
    """What the export will make of a material's new effect, where that isn't what was asked for."""
    lines = []
    there = _effects_there(obj)
    if there is not None and effect.lower() not in (e.lower() for e in there) and not (
            effect.lower() in materials.recipes() and any(          # a rim can only get what rims have
                e.lower().startswith("veh_") and (effect.lower().startswith("veh_alloy") or not e.lower().startswith("veh_alloy"))
                for e in there)):
        near = materials.stand_ins(effect, there)
        name = effect.rsplit(".", 1)[0]
        lines.append(f"{name} can't be added to this model, so "
                     + (f"the export draws it with {near[0].rsplit('.', 1)[0]}, the nearest one it has" if near else
                        "the export leaves the part as it was. The model has: " + ", ".join(e.rsplit(".", 1)[0] for e in there)))
    return lines


def _is_model_there(cls, context):
    if _roots(context):
        return True
    cls.poll_message_set("Import the model first: File > Import > Blur Model (.model)")
    return False


class BLUR_OT_import_animation(bpy.types.Operator, ImportHelper):
    """Put an animation of Blur (.cycle) onto the imported model: keyframes on the empties that stand for its parts"""

    bl_idname = "import_anim.blur_cycle"
    bl_label = "Import Blur Animation"
    bl_options = {"REGISTER", "UNDO", "PRESET"}

    filename_ext = ".cycle"
    filter_glob: StringProperty(default="*.cycle", options={"HIDDEN"})
    first: IntProperty(name="First Frame", default=1, min=0,
                       description="The frame of the scene at which the animation begins")
    set_scene: BoolProperty(name="Set Range and Frame Rate", default=True,
                            description="Make the scene as long and as fast as the animation")

    @classmethod
    def poll(cls, context):
        return _is_model_there(cls, context)

    def execute(self, context):
        roots = _roots(context)
        if len(roots) != 1:
            self.report({"ERROR"}, "Several Blur models here: click any object of the one that shall move")
            return {"CANCELLED"}
        try:
            moving, missing = animation.import_cycle(context, roots[0], self.filepath, self.first, self.set_scene)
        except (animation.AnimationError, cycle.CycleError, OSError) as e:
            self.report({"ERROR"}, f"Can't import {self.filepath}: {e}")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Imported {os.path.basename(self.filepath)}: {len(moving)} part(s) move")
        if missing:
            self.report({"INFO"}, f"Not in the model, so left out: {', '.join(missing)}")
        return {"FINISHED"}


class BLUR_OT_export_animation(bpy.types.Operator, ExportHelper):
    """Write how the parts of the imported model move, from the first frame to the last, as an animation of Blur (.cycle)"""

    bl_idname = "export_anim.blur_cycle"
    bl_label = "Export Blur Animation"

    filename_ext = ".cycle"
    filter_glob: StringProperty(default="*.cycle", options={"HIDDEN"})
    first: IntProperty(name="First Frame", default=1, min=0,
                       description="Here every part should be where the model has it")
    last: IntProperty(name="Last Frame", default=250, min=0, description="Here the movement is over")

    @classmethod
    def poll(cls, context):
        return _is_model_there(cls, context)

    def invoke(self, context, event):
        self.first, self.last = animation.frame_range(context.scene)
        roots = _roots(context)
        if len(roots) == 1:
            folder = os.path.dirname(bpy.path.abspath(roots[0]["blur_model"]))
            self.filepath = os.path.join(folder, animation.clip_name(roots[0]) + self.filename_ext)
        return super().invoke(context, event)

    def execute(self, context):
        roots = _roots(context)
        if len(roots) != 1:
            self.report({"ERROR"}, "Several Blur models here: click any object of the one that moves")
            return {"CANCELLED"}
        first, last = animation.frame_range(context.scene)
        if self.properties.is_property_set("first"):
            first = self.first
        if self.properties.is_property_set("last"):
            last = self.last
        try:
            moving, notes = animation.export_cycle(context, roots[0], self.filepath, first, last)
        except (animation.AnimationError, cycle.CycleError, OSError) as e:
            self.report({"ERROR"}, f"Can't export: {e}")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Exported {os.path.basename(self.filepath)}: {len(moving)} part(s) move, {last - first + 1} frames")
        for note in notes:
            self.report({"WARNING"}, note)
        return {"FINISHED"}


class BLUR_OT_add_hinge(bpy.types.Operator):
    """Put a hinge for the active part of a Blur model at the 3D cursor. Turn the hinge, and the part turns around it"""

    bl_idname = "object.blur_add_hinge"
    bl_label = "Add Hinge for Blur Part"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        if context.mode == "OBJECT" and animation.part_of(context.active_object) is not None:
            return True
        cls.poll_message_set("Click a part of an imported Blur model first, in Object Mode")
        return False

    def execute(self, context):
        part = animation.part_of(context.active_object)
        if part.parent is not None and "blur_hinge" in part.parent:
            self.report({"ERROR"}, f"{part.name} has a hinge already: {part.parent.name}")
            return {"CANCELLED"}
        hinge = animation.add_hinge(context, part)
        for obj in context.selected_objects:
            obj.select_set(False)
        hinge.select_set(True)
        context.view_layer.objects.active = hinge
        self.report({"INFO"}, f"{hinge.name}: keyframe its rotation to open and shut {part.name}")
        return {"FINISHED"}


_items = []         # Blender doesn't keep the texts of a menu that is made while it opens; somebody has to


def _effect_items(self, context):
    """The effects to choose from: on a part of a model, those that go with what the model has (cars, props, people...)."""
    root = exporter.model_root(getattr(context, "object", None))
    recipes = materials.recipes()
    there = [e.lower() for e in str(root.get("blur_effects", "")).split(";")] if root is not None else []
    groups = {recipes[e]["group"] for e in there if e in recipes}

    def fits(effect):
        low = effect.lower()
        return not groups or low in there or low in recipes and recipes[low]["group"] in groups

    items = []
    by_cat = {}
    for effect in sorted(filter(fits, materials.presets()), key=str.lower):
        by_cat.setdefault(materials.category(effect), []).append(effect)
    for cat in ("Vehicle", "World", "Characters", "Effects"):
        for effect in by_cat.get(cat, []):
            p = materials.presets()[effect]
            desc = f"{cat}: used on {p['parts']} part(s) in {p['models']} model(s)"
            items.append((effect, effect.rsplit(".", 1)[0], desc))
    _items[:] = items or [("NONE", "No presets", "presets/effects.json is missing")]
    return _items


def _donor_path(context):
    chosen = donor.settings(context)
    root = donor.root_in(chosen.donor) if chosen is not None else None
    return str(root["blur_model"]) if root is not None else ""


class BLUR_OT_set_effect(bpy.types.Operator):
    """Make the active material a Blur material drawn with the chosen effect"""

    bl_idname = "material.blur_set_effect"
    bl_label = "Set Blur Effect"
    bl_property = "effect"
    bl_options = {"REGISTER", "UNDO"}

    effect: EnumProperty(name="Effect", items=_effect_items)

    @classmethod
    def poll(cls, context):
        return context.object is not None and context.object.type == "MESH"

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        if self.effect == "NONE":
            return {"CANCELLED"}
        obj = context.object
        mat = obj.active_material
        before = materials.material_effect(mat) if mat else ""
        if mat is None:
            mat = materials.new_material(self.effect)
            if obj.material_slots:
                obj.material_slots[obj.active_material_index].material = mat
            else:
                obj.data.materials.append(mat)
        else:
            materials.setup_material(mat, self.effect)
        root = donor.chosen_root(context) or exporter.model_root(obj)
        materials.fill_shared(mat, str(root["blur_model"]) if root is not None else _donor_path(context))
        if materials.texture_inputs(self.effect) and (not before or not materials.texture_inputs(before)):
            mat["blur_new_effect"] = True       # its faces were never laid out for a picture (Check Model looks)
        kept = [n.image.name for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image is not None and materials.texture_role(n.name) == "color"]
        self.report({"INFO"}, f"{mat.name}: {self.effect}" + (f", with the picture {kept[0]}" if kept and not before else ""))
        lines = _about_effect(obj, self.effect) if before.lower() != self.effect.lower() else []
        for line in lines:
            self.report({"WARNING"}, line)
        if lines:
            _show(context, f"{mat.name}: {self.effect}", lines)
        return {"FINISHED"}


class BLUR_OT_open_texture(bpy.types.Operator, ImportHelper):
    """Load a picture from disk into this texture slot (replaces the one there)"""

    bl_idname = "material.blur_open_texture"
    bl_label = "Open Texture"
    bl_options = {"REGISTER", "UNDO"}

    filter_glob: StringProperty(default="*.dds;*.png;*.jpg;*.jpeg;*.tga;*.bmp;*.tif;*.tiff",
                                options={"HIDDEN"})
    input_name: StringProperty(options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return context.object is not None and context.object.active_material is not None

    def execute(self, context):
        mat = context.object.active_material
        try:
            img = bpy.data.images.load(self.filepath, check_existing=True)
        except RuntimeError as e:
            self.report({"ERROR"}, f"Can't open {self.filepath}: {e}")
            return {"CANCELLED"}
        if not materials.assign_image(mat, self.input_name, img):
            self.report({"ERROR"}, f"{mat.name} has no {self.input_name} slot")
            return {"CANCELLED"}
        self.report({"INFO"}, f"{self.input_name}: {img.name}")
        return {"FINISHED"}


class BLUR_PT_material(bpy.types.Panel):
    bl_label = "Blur Material"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "material"

    @classmethod
    def poll(cls, context):
        return context.object is not None and context.object.type == "MESH"

    def draw(self, context):
        layout = self.layout
        mat = context.object.active_material
        effect = materials.material_effect(mat) if mat else ""
        row = layout.row()
        row.operator(BLUR_OT_set_effect.bl_idname, text=effect.rsplit(".", 1)[0] if effect else "Choose Blur Effect…",
                     icon="MATERIAL")
        if not mat or not effect:
            layout.label(text="Pick a Blur effect to set this material up for export.")
            return
        node = materials.group_node(mat)
        if node is None:
            layout.label(text="The Blur Shader node is missing: choose the effect again.", icon="ERROR")
            return
        preset = materials.presets().get(effect)
        if preset is None:
            layout.label(text="Not a known effect (kept as imported).", icon="INFO")
        preview = materials.preview_image(mat)
        if preview is not None and not materials.has_plain_colour(effect):
            box = layout.box()
            row = box.row()
            row.prop(preview, "generated_color", text="Viewport colour")
            if effect.lower().startswith("veh_paint"):
                box.label(text="Paint has no colour texture: the game picks the colour.", icon="INFO")
        box = layout.box()
        box.label(text="Textures", icon="TEXTURE")
        for input_name in materials.texture_inputs(effect):
            tex = mat.node_tree.nodes.get(input_name)
            col = box.column(align=True)
            col.label(text=input_name)
            if tex is not None and tex.type == "TEX_IMAGE":
                row = col.row(align=True)
                row.template_ID(tex, "image")
                op = row.operator(BLUR_OT_open_texture.bl_idname, text="", icon="FILEBROWSER")
                op.input_name = input_name
            if preset:
                usual = preset.get("textures", {}).get(input_name)
                if usual:
                    col.label(text="Game uses: " + ", ".join(usual[:3]), icon="INFO")
        numbers = [s for s in node.inputs if not s.is_linked and s.type in ("VALUE", "INT")]
        if numbers:
            box = layout.box()
            box.label(text="Parameters", icon="PROPERTIES")
            plain = {f"{materials.PLAIN_COLOUR} {i}": word for i, word in ((4, "red"), (5, "green"), (6, "blue"))} \
                if materials.has_plain_colour(effect) else {}
            for sock in numbers:
                box.prop(sock, "default_value", text=f"{sock.name} ({plain[sock.name]})" if sock.name in plain else sock.name)


def menu_import(self, context):
    self.layout.operator(BLUR_OT_import_model.bl_idname, text="Blur Model (.model)")
    self.layout.operator(BLUR_OT_import_animation.bl_idname, text="Blur Animation (.cycle)")


def menu_export(self, context):
    self.layout.operator(BLUR_OT_export_model.bl_idname, text="Blur Model (.model)")
    self.layout.operator(BLUR_OT_export_animation.bl_idname, text="Blur Animation (.cycle)")


classes = (BLUR_OT_import_model, BLUR_OT_export_model, BLUR_OT_import_animation, BLUR_OT_export_animation,
           BLUR_OT_add_hinge, BLUR_OT_set_effect, BLUR_OT_open_texture, BLUR_PT_material, *editing.CLASSES)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.TOPBAR_MT_file_import.append(menu_import)
    bpy.types.TOPBAR_MT_file_export.append(menu_export)
    bpy.types.Scene.blur_car = bpy.props.PointerProperty(type=donor.BLUR_PG_car)
    bpy.types.Object.blur_chase_view = bpy.props.PointerProperty(type=camera.BLUR_PG_chase)
    bpy.types.Object.blur_cabin_light_view = bpy.props.PointerProperty(type=lamps.BLUR_PG_cabin_light)


def unregister():
    del bpy.types.Object.blur_cabin_light_view
    del bpy.types.Object.blur_chase_view
    del bpy.types.Scene.blur_car
    bpy.types.TOPBAR_MT_file_export.remove(menu_export)
    bpy.types.TOPBAR_MT_file_import.remove(menu_import)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
