# What goes in and out

The short version: what you see in Blender is what gets written. Here is the long one.

## Import

- Every part of the model, placed as its own list of parts says (`e_exterior` › `e_door_left` › `e_mirror_left`), as empties that you can
  move like the game does.
- Normals, both sets of UVs, and vertex colours.
- The textures that are stored in the model, packed into the .blend, with the game's compression (DXT1, 3, 5 …) and names.
- One material for each of the model's, with the game's effect: see [below](#materials).
- If you want: all levels of detail (each in a hidden collection of its own), the shape that throws the shadow, and what it
  collides with (hidden collection *Collision*: meshes, hulls, boxes, spheres, cylinders and capsules; the material of a triangle says
  what it is made of: Tarmac, Metal, Glass …).

### More UV maps

A set of UVs can hold a second position. What that is for depends on the effect.

| UV map | On lights (`veh_Light`) | On paint and glass |
| --- | --- | --- |
| `UVMap` | the light when it is off | the picture |
| **UV On / Dents** | the light when it is on | where the maps of dents and scratches go |
| `UVMap.001` | smashed, and off | |
| **UV Smashed On** | smashed, and on | |

The texture of a light holds each light three times: off, on (glowing) and smashed. The game fades from one to the other when the light is
switched on. So move *UV On / Dents* together with `UVMap`, or the glow appears in the wrong place. When you delete one of these maps,
the model keeps its own values.

## Export

*File ▸ Export ▸ Blur Model (.model)* writes the model of the active object. When the scene has only one, nothing needs to be selected.
It always makes a new file (`<name>_edited.model`, unless you say otherwise): the original is what it starts from. An untouched export is
byte for byte the original.

- **Shape.** Each material slot of a mesh is one part in the file, and its faces become that part's new shape: move, add or delete
  vertices and faces, change UVs, paint vertex colours. Moving an object, or the empty it hangs on, moves the part. Edits that are still in Edit
  Mode are included, and so are hidden objects.
- **Deleting** a mesh, or all faces of a slot, takes its parts out of the model. Only what you didn't import (levels of detail,
  shadows) stays as it was.
- **Another place in the list of parts.** Put a mesh under the empty of another part, a mirror under `e_door_right` say, and it moves
  with that one in the game.
- **New parts.** Faces in a new material slot, and new meshes under the model, become new parts, one for each Blur material. Their effect has
  to be one that the model already uses. If it isn't, the export lists those that are.
- **Levels of detail.** A mesh called `LOD1` to `LOD3` is used for its level. Without one, the edit of the most detailed level is drawn from
  far away, too. A new material slot can have levels as well: give the `LOD` mesh of the same part a slot with the same material.
- **Collision.** Hulls that you change, scale, move or delete, and bodies that you move. (A body keeps one shape at least.)
- **Animations** stay out of it: a part that is animated is written where the file has it. How it moves goes into a
  [`.cycle`](ANIMATIONS.md).

What Blender doesn't show, such as how the bodywork of a car gives way in a crash or which bones move a person's skin, is kept, or
copied from the nearest old vertex for new ones. Vertices that didn't move keep their exact normals until you use *Clear Custom Split
Normals Data*.

### Materials

*Material Properties ▸ Blur Material ▸ Choose Blur Effect…* gives a material one of the game's 106 effects. It gets a node called *Blur
Shader* with an input for everything that the effect wants to know, and an Image Texture node for each of its textures. The panel says
which textures the game itself mostly puts there, and shows the effect's numbers with the game's usual values.
[BLUR_MATERIALS.md](../BLUR_MATERIALS.md) explains every effect.

The numbers of that node and the pictures in its texture nodes are written to the part. A picture can be one that the model has, or a new
one: a `.dds` with mipmaps is stored as it is, anything else is compressed to DXT1 (DXT5 if it is see-through) with mipmaps. Parts that had one set of
values in common get their own as soon as you give them different materials.

The paint of a car has no texture, because the game paints it. Its colour in Blender is only to look at.

### Not yet

- Effects that the model doesn't use, new names in the list of parts, and another zero point for a part.
- Collision that isn't a hull, and new collision shapes.
- Bones.

## Cars and their wheels

A `.model` of a car has its own four tyres, brake discs and callipers. The **rim** that the game shows comes from a second model,
`models/vehicles/wheels/<car>.model`, one for all four wheels. It has the rim (`m_Alloy`) and a blurred picture of it for a wheel that turns
fast (`e_AlloyBlur`). The parts of the car that are called `e_alloyRim_…` are most likely not what you see in a race.
