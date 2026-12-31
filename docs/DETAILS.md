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
- **Another part to hang on.** Put a mesh under the empty of another part, a mirror under `e_door_right` say, and it moves with that one in
  the game. The same goes for the empty of a part, with all that hangs on it.
- **New parts, names and pivots**: [how to](PARTS.md). Moving an empty moves what the part draws; its pivot stays, unless you say otherwise.
- **New parts.** Faces in a new material slot, and new meshes under the model, become new parts, one for each Blur material. So does a part
  that gets [another effect](#another-effect).
- **Levels of detail.** A mesh called `LOD1` to `LOD3` is used for its level. Without one, the edit of the most detailed level is drawn from
  far away, too. A new material slot can have levels as well: give the `LOD` mesh of the same part a slot with the same material.
- **Collision.** Shapes that you change, scale, move, delete or [add](PARTS.md#collision), and bodies that you move.
- **Bones** of people: the vertex groups.
- **The boxes** around the parts that changed. The game leaves a part out when its box isn't in view.
- **Animations** stay out of it: a part that is animated is written where the file has it. How it moves goes into a
  [`.cycle`](ANIMATIONS.md).

What Blender doesn't show, such as how the bodywork of a car gives way in a crash, is kept, or copied from the nearest old vertex for new
ones. Vertices that didn't move keep their exact normals until you use *Clear Custom Split
Normals Data*.

### Materials

*Material Properties ▸ Blur Material ▸ Choose Blur Effect…* gives a material one of the game's 106 effects. It gets a node called *Blur
Shader* with an input for everything that the effect wants to know, and an Image Texture node for each of its textures. The panel says
which textures the game itself mostly puts there, and shows the effect's numbers with the game's usual values.
[BLUR_MATERIALS.md](../BLUR_MATERIALS.md) explains every effect.

The numbers of that node and the pictures in its texture nodes are written to the part. A picture can be one that the model has, or a new
one: a `.dds` with mipmaps is stored as it is, anything else is compressed to DXT1 (DXT5 if it is see-through) with mipmaps. Parts that had one set of
values in common get their own as soon as you give them different materials.

#### Another effect

Pick any effect in the list. When the model doesn't have it yet, **the export adds it**, stored just as the game's own models store it.

The list shows the effects that go with your model:

| Model | Effects |
| --- | --- |
| cars and rims | 69 (`veh_…`) |
| props, scenery, power-ups | 28 (`default_…`, `HighVis…`, `MeshEffect…`, water, neon …) |
| light flares | 4 |
| people | 2 |

Those of another kind of model can't be used: a car's surface reads the light around the car, which nothing else has, and a person's reads
their bones.

Good to know:

- One material is often on several parts, like the tread of the four tyres. They all change. For one part only, click the number next to the
  material's name first: that makes a copy.
- **Your pictures stay.** If the new effect has a texture for the color, it uses the picture that the material already has. This is also correct for a material from a
  different program or game. If the new effect has no place for a picture, the material remembers it, and it comes back with the next effect that has
  one.
- **Textures that all cars share** go into empty fields by themselves: the dents of paint (`paintdent`) and the cracks in glass (`smashedglass`,
  `smashedglass_nrm`). This occurs only if the picture is in the scene. If it is not there, the field stays empty. The scratches of paint are different for each
  car, thus this field also stays empty.
- **A texture slot that you leave empty** gets what the game itself puts there: plain grey for a colour, flat for bumps, no shine, no glow.
- **A part that had no picture**, such as paint, was never laid out for one. Its picture looks smeared until you unwrap it (*UV ▸ Unwrap*).
- **Glass** on a part that had no glass before: we did a test with the lamp covers of one car, and the game drew them correctly.
- **Effects that bend** with the bodywork in a crash (car effects without a `c` in their letters) need to know which way. On a part that never
  bent, the export takes the same effect without bending, and says so.
- What the game changes by itself in an effect, such as a power-up that pulses, stands still on a part that didn't have it before.

The paint of a car has no texture, because the game paints it. Its colour in Blender is only to look at.

### Not yet

- The skeleton of a person, and animations of people.
- Collision that is a triangle mesh.
- Models that aren't made from one of the game's: an export always starts from a file.
- We drove two cars with added effects, parts and collision in the game. The other models were only checked as files.

## Cars and their wheels

The `.model` of a car has its four tires, its brakes, and the ring in each tire (`e_AlloyRim_…`). The spokes, the lip and the cap come from a second model,
`models/vehicles/wheels/<car>.model`. One rim is for all four wheels. This file has two parts:

| Part | What it is |
| --- | --- |
| `m_Alloy` | the rim. Its radius is 0.5 or 1, and its outer side points to +X. The data of the car gives the real size. |
| `e_AlloyBlur` | a flat picture of a rim that turns. The game shows it at high speed. |

*Make Wheels…* makes this file from your own rims, and calculates the numbers for the data of the car:
[Make Wheels](MY-CAR.md#make-wheels).
