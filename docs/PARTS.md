# Parts, pivots and collision

This page tells you how to add parts to a car, what their names do, and how to change their pivots and their collision shapes. All buttons are in the **Blur**
tab: press **N** in the 3D view.

To make a full car from your own meshes, read [Make your own car on a donor](MY-CAR.md) first.

## What a part is

A model of Blur contains meshes and a list of **parts**. In Blender, a part is an empty in the Outliner, for example `e_door_left`. The meshes below this empty are what
you see of the part.

The game moves the part, not the mesh. If the door opens, the game turns the part `e_door_left`, and all meshes and parts below it turn also. Thus the parent of an object
is important: it tells the game what moves together.

To select a part, click its empty or one of its meshes.

## Make a new part

Example: a piece of the bonnet must open by itself.

1. Click the mesh of the bonnet, and press **Tab**.
2. Select the faces of the piece. Press **P**, and click *Selection*. Press **Tab** again. The piece is then a mesh by itself.
3. Put the 3D cursor on the line around which the piece must turn: **Shift + right-click**.
4. Click the piece. Then hold **Shift**, and click the part that is the parent of the new part.
5. In the Blur tab, click *New Part*. Write a name, and keep *Take the Selected Meshes* on.

**What happens:** the add-on makes an empty with this name at the 3D cursor. It puts the empty below the parent, and your mesh below the empty. The export writes the
part into the list of the model.

The new part moves together with its parent. If the parent is a bumper, the part also falls off with the bumper.

You can also make a new mesh, give it a Blur material, and make a part from it with the same steps.

## What a name does

On a car, **only the name tells the game what a part does**. The game divides `e_HeadLight_TopLeft` into *HeadLight* and *TopLeft*. Thus it knows that this part is a
headlight at the top left.

A name has three pieces: `e_`, one of these words, and, if necessary, `_` with a position. Capital letters are not important.

| Type | Words |
| --- | --- |
| **Wheels** | Wheel, WheelLod, Tyre, AlloyRim, Alloy, AlloyBlur, BrakeDisc, BrakeCaliper |
| **Body** | Bonnet, Boot, Door, Wing, Bumper, Mirror, Exhaust, LicensePlate, Window, WindowInterior, Wiper |
| **Cabin** | SteeringWheel, HandBrake, GearStick, PaddleShift, SignalStalk |
| **Lights** | HeadLight, RearLight, FogLight, BrakeLight, ReverseLight, RunningLight, SignalLight, RearAndBrakeLight, HeadLightCover, FogLightCover, RearLightCover |
| **Positions** | Left, Right, Centre, Front, FrontLeft, FrontRight, Back, BackLeft, BackRight, Top, TopLeft, TopRight, Bottom, BottomLeft, BottomRight |

You can use each word with each position only **one time**. If a name is not available, the window for the name tells you.

You can also use a different name. The game then shows the part, and moves it together with its parent. It does no other work with it.

When each lamp is on, and where its flare comes from: [How lights work](../BLUR_MATERIALS.md#how-lights-work) and
[How flares work](../BLUR_MATERIALS.md#how-flares-work).

### Names for the plugin BlurAddOns

These names are **not from the game**. They operate only with the plugin [BlurAddOns](https://github.com/C6G3/BlurAddOns). You must have version 0.15 or a newer
version. For the last four, you must have version 0.17 or a newer version. Without the plugin, the game only shows these parts.

| Name | For |
| --- | --- |
| `e_EngineBlock` | the engine, which moves on its mounts |
| `e_Needle_…` (`e_Needle_Speed`) | a needle of a dial |
| `e_MirrorSurface_…` (`e_MirrorSurface_Left`) | the glass of a mirror, which shows what is behind the car |
| `e_Extra_…` (`e_Extra_Spoiler`) | all other parts that a script must move |
| `e_HazardButton` | the button for the hazard lights. It blinks together with them. |
| `e_Siren_1` to `e_Siren_12` | the lamps of a siren |
| `e_Underglow_Front`, `_Back`, `_Left`, `_Right` | the position of the light below the car. An empty is sufficient. |
| `e_HeadLight_Left_1`, `e_SignalLight_FrontLeft_2`, … | more lamps at the same position. See below. |

The names of the indicators are from the game (`e_SignalLight_FrontLeft`, …), but only this plugin makes them blink. The guide
[Indicators, lights, horn and siren](https://github.com/C6G3/BlurAddOns/blob/main/docs/LIGHTS-AND-SIREN.md) tells you what each of these parts does.

**Lamps with a number.** The game knows only one lamp at each position. BlurAddOns also finds the same name with a number from 1 to 99: `e_HeadLight_Left_1`,
`e_BrakeLight_Left_2`, `e_FogLight_FrontLeft_1`. These lamps go on and off together with the lamp that has no number.

You can use the two types together, or only lamps with numbers. Indicators with numbers can also become bright one after the other. The lamps of a siren always have a number.

You can select the text after the first four words. All cars in the game together can have 52 of these names. This includes the lamps with a number.

## Pivots

The pivot is the point around which a part turns. For most parts of a car, it is in the middle of the car.

| Button | What it does |
| --- | --- |
| *To 3D Cursor* | puts the pivot at the 3D cursor. The meshes stay where they are. |
| *To Empty* | puts the pivot at the empty. Use it after you moved a part and want its pivot to move also. |

If you move an empty and do not click *To Empty*, only the meshes move in the game. The pivot stays where it was in the file.

The game has its own numbers for some parts, for example for the hinges of doors. They are in the data of the car, not in the model. Thus they do not change with the pivot.

For an animation, a new pivot is not necessary. [Give the part a hinge](ANIMATIONS.md#make-your-own).

## Put a part below a different part

1. Click the empty of the part.
2. Hold **Shift**, and click the empty of the new parent.
3. Press **Ctrl + P**, and click *Object (Keep Transform)*.

The exported model has the new parent also.

## Collision

The game does not use the meshes to calculate a crash. It uses simple shapes. *Add Collision Shape* puts such a shape around the selected meshes, or around all
meshes of the part. You can then move and scale it.

| Shape | When to use it |
| --- | --- |
| **Hull** | for most parts of a car. It is near to the mesh, but it is always convex. It has a maximum of 32 corners. |
| **Box**, **Sphere** | for simple parts. These are the fastest shapes. |
| **Cylinder**, **Capsule**, **Cone** | for circular parts. At the start, they point up. Turn them if necessary. |

One part can have more than one shape. For example, a chair of the game has two boxes and four legs. In *Surface*, at the lower left after you add a shape, you select its
material, for example metal or glass.

The shapes that the model already has are in the collection *Collision*. This collection is hidden. Change the shapes there:

- You can move, turn, scale and delete hulls, boxes, spheres, cylinders, capsules and cones.
- Some objects near the road have a mesh as their collision shape. These do not change.
- 14 objects have a different type of collision. You cannot add shapes or parts to them. The export tells you.

## Persons

The mesh of a person has a **vertex group for each bone**, for example `leftforearm` or `spine2`. A vertex group tells the game how much a bone moves each point of the mesh.
Change it in *Weight Paint*. The game uses the four largest values for each point. A part can use all bones that the model uses.

The import does not show the skeleton and the animations of persons.

## Check Model

This button looks for errors before the export. It does not write a file. It finds, for example:

- pictures with incorrect dimensions. Each side must be 256, 512, 1024 or 2048.
- meshes without a UV map
- objects that are mirrored
- a name that is there two times
- meshes that are far from their part

It also shows all messages of the export. Click the arrow at the right of a line to select the object.

The button cannot tell you how your model looks in the game. Do a test in the game, and keep the original file.
