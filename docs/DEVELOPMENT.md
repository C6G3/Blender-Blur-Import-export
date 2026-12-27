# How it is built

Plain Python and numpy, and Blender's own API. Nothing to compile.

`python tools/pack.py` makes the zip for Blender in `dist`. A tag such as `v0.3.0` lets GitHub do the same and publish it, with
`docs/releases/v0.3.0.md` as its text.

## What is where

| Path | What |
| --- | --- |
| `blur/` | The files of the game, without Blender: chunks (`chunks.py`), the scene (`scene.py`), its parts, buffers and new parts (`parts.py`), textures and DXT compression (`textures.py`), collision (`collision.py`), animations (`cycle.py`), DDS (`dds.py`), the list of parts and an older reader (`model.py`) |
| `importer.py`, `exporter.py`, `animation.py`, `materials.py`, `__init__.py` | The Blender side |
| `presets/effects.json` | Every effect's passes, inputs, usual values and textures, and where it is used |
| `BLUR_MATERIALS.md` | Every effect explained: `python tools/make_materials_doc.py` |

## How it is tried

`[game]` is the folder of the game. These don't need Blender:

| | |
| --- | --- |
| `python tools/check_scene.py [game]` | reads and writes the scene of every model: byte for byte the same (1,744 of 1,744) |
| `python tools/check_parts.py [game]` | takes every model's buffers apart and builds them again: the same is drawn (1,744 of 1,744) |
| `python tools/check_cycles.py <folder>` | reads and writes every `.cycle` in a folder: the same movement (all 805 read). Without a folder, it tries one it has made up |
| `python tools/check_all_models.py [game]` | the older reader |
| `python tools/scan_effects.py [game]` | makes `effects.json` anew |

These run in a Blender without a window, `blender -b --factory-startup --python tools/<name> -- <arguments>`. What they need stands at the
top of each.

| | |
| --- | --- |
| `blender_test.py` | imports a model and takes a picture |
| `blender_export_test.py` | exports it unchanged, and with a part that has grown |
| `blender_edit_test.py` | moves a part, edits in Edit Mode, changes materials and textures |
| `blender_newparts_test.py` | a new object, a new slot, another effect |
| `blender_changes_test.py` | deletes meshes and a level of detail, moves a mesh to another part, gives parts different materials, edits collision |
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
9. Effects that a model doesn't use, new names in the list of parts, other collision shapes.
10. Skeletons, and the animations of people.
