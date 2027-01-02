# What goes in and out

This page tells you what the import reads, what the check finds, and what the export writes.

- [Import](#import)
- [Check Model](#check-model)
- [Export](#export)
- [What is not possible](#what-is-not-possible)

## Import

Click *File ▸ Import ▸ Blur Model (.model)*. You get these items:

| In Blender | In the file |
| --- | --- |
| empties | The parts of the model. Each one is below its parent, and you can move it as the game does. |
| meshes | With their normals, UV maps and vertex colors. |
| materials | One for each material of the model, with [the effect of the game](MATERIALS.md) and its values. |
| pictures | The textures in the model. They are packed into the `.blend` file, with the names and the compression of the game. |

If you select them in the import window, you also get these items:

| In Blender | In the file |
| --- | --- |
| hidden collections `LOD1` to `LOD3` | The simpler versions of the meshes, which the game shows from a large distance. |
| the hidden collection *Shadow* | The shape that makes the shadow. |
| the hidden collection *Collision* | The shapes for crashes: meshes, hulls, boxes, spheres, cylinders and capsules. The material of a triangle tells you what it is, for example tarmac, metal or glass. |

**A mesh can have more than one UV map.** On a lamp, each map is for one picture of the lamp: [How lights work](MATERIALS.md#how-lights-work). On paint and glass, `UV On / Dents` tells the game
where the dents and the scratches are. If you delete one of these maps, the model keeps its own values.

## Check Model

This button looks for errors before the export. It does not write a file. It also shows all messages of the export. Click the arrow at the right of a line to select the object.

In each model, it finds for example:

- pictures with incorrect dimensions: [Textures](MATERIALS.md#textures)
- a mesh without a UV map
- an object that is mirrored
- a name that is there two times
- a mesh that is far from its part, and the part that it touches. An example is a door mesh below the bonnet.

In a car [on a donor](GO-KART.md), it also finds:

- a part with a different parent than in the donor. This is not always an error.
- two empties for the same part
- a mesh with the name of a part, when there is no such part
- a wheel without a tire, and a rim that has its spokes in the model of the car
- a mesh without light, or with light that is older than its shape
- a part without its collision shape
- a wheelbase that is different from that of the donor

The button cannot tell you how your model looks in the game. Do a test in the game.

## Export

Click *File ▸ Export ▸ Blur Model (.model)*. This writes the model of the object that you selected. If there is only one model in the scene, you do not have to select it.

The export always makes a new file, `<name>_edited.model`, if you do not write a different name. If you changed nothing, the new file is the same as the original, byte for byte.

| You do this in Blender | The file gets |
| --- | --- |
| You change, move, add or delete vertices and faces. You change UV maps or vertex colors. | The new shape. Changes in Edit Mode and in hidden objects are also included. |
| You move an object, or its empty. | The new position. [The pivot stays](PARTS.md#pivots), if you do not change it. |
| You delete a mesh, or all faces of a material. | No such part. Only the items that you did not import, for example the simpler versions, stay. |
| You put a mesh or an empty below a different part. | The new parent. The mesh then moves together with this part. |
| You make a new mesh, or use a new material on a mesh. | New parts, one for each Blur material: [Make a new part](PARTS.md#make-a-new-part) |
| You select a different effect, or change its numbers and pictures. | The new material: [Select a different effect](MATERIALS.md#select-a-different-effect) |
| You change, move, add or delete a collision shape. | The new shape: [Collision](PARTS.md#collision) |
| You change the vertex groups of a person. | The new weights: [Persons](PARTS.md#persons) |

- **Simpler versions for a large distance.** The export uses a mesh with the name `LOD1`, `LOD2` or `LOD3` for its level. If there is no such mesh, the game shows your change from a large
  distance also. A car of the game has approximately 21,000, 13,000 and 6,000 triangles in these levels. If you add a new material, give the `LOD` mesh of the same part this material also.
- **Animations are not in this file.** The export writes the parts at the position that they have in the file. To export a movement, use a [`.cycle` file](ANIMATIONS.md).
- **Data that Blender does not show** stays, for example how a panel bends in a crash. A new vertex gets this data from the nearest old vertex.
- **Vertices that did not move keep their normals**, until you click *Clear Custom Split Normals Data*.

## What is not possible

- The skeleton and the animations of persons.
- A triangle mesh as a collision shape.
- A model without a model of the game: an export always starts from a file.

We drove cars with added effects, parts and collision shapes in the game. We examined the other models only as files.
