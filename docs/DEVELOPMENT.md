# How it is built

Plain Python and numpy, and Blender's own API. Nothing to compile.

`python tools/pack.py` makes the zip for Blender in `dist`. A tag such as `v0.3.0` lets GitHub do the same and publish it, with
`docs/releases/v0.3.0.md` as its text.

## What is where

| Path | What |
| --- | --- |
| `blur/` | The files of the game, without Blender: chunks (`chunks.py`), the scene (`scene.py`), its parts, buffers and new parts (`parts.py`), textures and DXT compression (`textures.py`), collision (`collision.py`), adding and changing parts (`tree.py`), what their names mean (`names.py`), animations (`cycle.py`), DDS (`dds.py`), the list of parts and an older reader (`model.py`) |
| `importer.py`, `exporter.py`, `animation.py`, `materials.py`, `__init__.py` | The Blender side |
| `editing.py` | The Blur tab: its buttons, and Check Model |
| `donor.py`, `shapes.py` | A car of your own on a donor: its buttons and their part of the check; the convex shapes and the shadow |
| `light.py` | *Bake Light*: how much daylight comes to each corner, and from which side |
| `wheels.py` | *Make Wheels*: divides the rims, joins the rings to the tires, builds the rim file, calculates the numbers. *Close Wheel Gaps* |
| `camera.py` | *Chase Camera*: the camera behind the car, and its numbers for the data of the car |
| `lamps.py` | *Cabin Lights*: the lights that the plugin BlurAddOns makes in a cabin, and their lines for `BlurAddOns.json` |
| `presets/effects.json` | Every effect's passes, inputs, usual values and textures, and where it is used |
| `presets/recipes.json` | How the game stores each effect: vertex format, draw states, passes. What a model gets that lacks it |
| `docs/MATERIALS.md` | Every effect explained: `python tools/make_materials_doc.py`. Change the text in there, not in the document |

## How it is tried

`[game]` is the folder of the game. These don't need Blender:

| | |
| --- | --- |
| `python tools/check_scene.py [game]` | reads and writes the scene of every model: byte for byte the same (1,744 of 1,744) |
| `python tools/check_parts.py [game]` | takes every model's buffers apart and builds them again: the same is drawn (1,744 of 1,744) |
| `python tools/check_cycles.py <folder>` | reads and writes every `.cycle` in a folder: the same movement (all 805 read). Without a folder, it tries one it has made up |
| `python tools/check_all_models.py [game]` | the older reader |
| `python tools/check_recipes.py [game]` | gives every model every effect that goes with it (55,181 times) and reads it back |
| `python tools/check_tree.py [game]` | adds, renames, moves and re-hangs parts in every model: what is drawn and solid stays in its place (1,730; the other 14 say why not) |
| `python tools/scan_effects.py [game]` | makes `effects.json` anew |
| `python tools/scan_recipes.py [game]` | makes `recipes.json` anew |

These run in a Blender without a window, `blender -b --factory-startup --python tools/<name> -- <arguments>`. What they need stands at the
top of each.

| | |
| --- | --- |
| `blender_test.py` | imports a model and takes a picture |
| `blender_export_test.py` | exports it unchanged, and with a part that has grown |
| `blender_edit_test.py` | moves a part, edits in Edit Mode, changes materials and textures |
| `blender_newparts_test.py` | a new object, a new slot, another effect |
| `blender_changes_test.py` | deletes meshes and a level of detail, moves a mesh to another part, gives parts different materials, edits collision |
| `blender_effects_test.py` | gives parts of any model every effect that goes with them |
| `blender_parts_test.py` | the buttons of the Blur tab: a new part, a name, a pivot, collision, the check |
| `blender_donor_test.py` | builds one car of the game on another one, exports it and measures the file; the donor's wheels on a different body; an imported car that lacks parts |
| `blender_mycar_test.py` | a first car from a different program: light, shared textures, pictures that stay, lamps that the donor lacks |
| `blender_collision_test.py` | deletes and moves collision shapes, makes them again, and looks for each one below its part |
| `blender_camera_test.py` | the chase camera: its usual position, moving it, and the numbers that come out |
| `blender_lamps_test.py` | lights in the cabin: where they are, and the lines that come out |
| `blender_wheels_test.py` | puts a rim of the game back on its car, divides it again, and compares it with the file and the numbers of the game. Looks through the wheels for gaps |
| `measure_light.py` | compares *Bake Light* with the light in the cars of the game |
| `blender_bones_test.py` | the vertex groups of a person |
| `blender_uv_test.py` | the UV maps of lights that are on |
| `blender_animation_test.py` | an animation of the game onto a model and back, and a new one with a hinge |

## Done, and still to do

1. ✅ Import: shape, list of parts, materials, textures, levels of detail, shadow, collision.
2. ✅ The game's 106 effects as materials.
3. ✅ The scene of all 1,744 models, read and written byte for byte. The order of its fields is that of the game's own loader.
4. ✅ Export of changed shapes, on every level of detail.
5. ✅ Export of the numbers and textures of materials.
6. ✅ New parts, and other effects for old ones.
7. ✅ Everything that gets deleted or moved in Blender, and collision hulls.
8. ✅ Animations of parts, in and out.
9. ✅ Effects that a model doesn't have, new parts and names, pivots, all collision shapes but triangle meshes, the weights of people.
10. Skeletons, and the animations of people.
