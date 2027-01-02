# Parts, pivots and collision

This page tells you which names of parts the game knows, and what each name does. It also tells you how to add parts to a car, and how to change their pivots and their collision shapes. All
buttons are in the **Blur** tab: press **N** in the 3D view.

To make a full car from your own meshes, read [Make your own car](GO-KART.md) first.

- [What a part is](#what-a-part-is)
- [The names of the parts](#the-names-of-the-parts): [names of the game](#names-of-the-game), and [names for the plugin BlurAddOns](#names-that-operate-only-with-the-plugin-bluraddons)
- [Find a position](#find-a-position)
- [Exhausts](#exhausts)
- [Light in the cabin (plugin BlurAddOns)](#light-in-the-cabin-plugin-bluraddons)
- [Make a new part](#make-a-new-part)
- [Pivots](#pivots)
- [Put a part below a different part](#put-a-part-below-a-different-part)
- [Collision](#collision)
- [Persons](#persons)

## What a part is

A model of Blur contains meshes and a list of **parts**. In Blender, a part is an empty in the Outliner, for example `e_door_left`. The meshes below this empty are what
you see of the part.

The game moves the part, not the mesh. If the door opens, the game turns the part `e_door_left`, and all meshes and parts below it turn also. Thus the parent of an object
is important: it tells the game what moves together.

To select a part, click its empty or one of its meshes.

## The names of the parts

On a car, **only the name tells the game what a part does**. The game divides `e_HeadLight_TopLeft` into *HeadLight* and *TopLeft*. Thus it knows that this part is a headlight at the top left.

**How a name is made:** `e_`, one word from the tables, and, if necessary, `_` with a position. Capital letters are not important.

| | |
| --- | --- |
| **Positions** | Left, Right, Centre, Front, FrontLeft, FrontRight, Back, BackLeft, BackRight, Top, TopLeft, TopRight, Bottom, BottomLeft, BottomRight |

You can use each word with each position only **one time**. If a name is not available, the window for the name tells you.

### Names of the game

These names operate in each game, without a plugin. **Distance** is the distance from which the game stops showing the part. Thus do not put a large item into a part with a small distance. For
example, a roof rack in `e_interior` is not there from 20 meters.

| Name | What the game does with it | Distance | Usual parent |
| --- | --- | --- | --- |
| **Main parts** | | | |
| `DefaultElement` | It is the full car. Each car has this part, always with this name. | | no parent |
| `e_exterior` | The body: roof, sills, floor, engine, grilles, and all outer pieces that do not move. | no limit | `DefaultElement` |
| `e_interior` | The cabin: seats, dashboard, dials. | 20 m | `DefaultElement` |
| `e_wheels` | The parent of the four wheels. | | `DefaultElement` |
| **Body** | | | |
| `e_bonnet`, `e_boot` | The lid at the front and the lid at the rear. They bend and hang loose after a crash. | no limit | `e_exterior` |
| `e_bumper_front`, `e_bumper_back` | They bend and hang loose after a crash. | no limit | `e_exterior` |
| `e_door_left`, `e_door_right` | They hang loose after a crash. | no limit | `e_exterior` |
| `e_wing_left`, `e_wing_right` | The front wings. They bend, and in some cars they hang loose. | no limit | `e_exterior` |
| `e_mirror_left`, `e_mirror_right` | It only shows them. | 20 m | the door |
| `e_mirror_centre` | It only shows it: the mirror in the cabin. | 20 m | `e_interior` |
| `e_window_front`, `e_window_back`, `e_window_left`, … | Glass. It gets cracks. | 50 m | `e_exterior`. A window in a door: this door. |
| `e_licenseplate_front`, `e_licenseplate_back` | It goes away at the first hit. | 50 m | the item that holds it: bumper, boot or `e_exterior` |
| `e_exhaust_left`, `e_exhaust_right`, `e_exhaust_centre` | It only shows the pipe. The flames come from the data of the car: [Exhausts](#exhausts) | 10 m | `e_exterior` |
| `e_wiper_left`, `e_wiper_right`, … | It only shows them. | 20 m | `e_exterior` |
| **Cabin** | | | |
| `e_SteeringWheel` | It only shows it. The plugin BlurTriggers turns it together with the hands of the driver. | 10 m | `e_interior` |
| `e_GearStick`, `e_HandBrake`, `e_SignalStalk` | It only shows them. | 10 to 20 m | `e_interior` |
| `e_PaddleShift_Left`, `e_PaddleShift_Right` | It only shows them. The plugin BlurAddOns makes the driver pull them. | 10 m | `e_SteeringWheel` |
| **Wheels** | Also with `FrontRight`, `BackLeft` and `BackRight`. | | |
| `e_wheel_frontleft` | It turns, steers and moves up and down. | | `e_wheels` |
| `e_Tyre_FrontLeft` | The tire. | no limit | `e_wheel_frontleft` |
| `e_AlloyRim_FrontLeft` | The ring in the tire. It must go to the edge of the tire, because the game removes `m_Alloy` at high speed. *Close Wheel Gaps* does this. | 20 m | `e_wheel_frontleft` |
| `e_BrakeDisc_FrontLeft` | It turns with the wheel. | 10 m | `e_wheel_frontleft` |
| `e_BrakeCaliper_FrontLeft` | It steers, but it does not turn. | 10 m | `e_wheel_frontleft` |
| **The rim file** | `models/vehicles/wheels/<car>.model`, for all four wheels: [Make the wheels](GO-KART.md#11-make-the-wheels) | | |
| `m_Alloy` | The spokes, the lip and the cap. The radius is 0.5 or 1, and the outer side points to +X. The data of the car gives the real size. | | no parent |
| `e_AlloyBlur` | A flat picture of a rim that turns. The game shows it at high speed, as a replacement for `m_Alloy`. | | no parent |
| **Lamps** | [How lights work](MATERIALS.md#how-lights-work) | | |
| `e_HeadLight_Left`, … | On with the low beams, and also with the high beams. | 50 m | `e_exterior`, or the bumper |
| `e_FogLight_Left`, … | On with the high beams. | 20 m | `e_bumper_front` |
| `e_RearLight_Left`, … | On with the tail lights. | 50 m | `e_exterior` |
| `e_BrakeLight_Left`, … | On when you brake. | 50 m | `e_exterior`. The third brake light: `e_boot` |
| `e_RearAndBrakeLight_Left`, … | On with the tail lights, and two times as bright when you brake. | no limit | `e_exterior` |
| `e_ReverseLight_Left`, … | On in the reverse gear. | 20 m | `e_exterior`, or the bumper |
| `e_RunningLight_Left`, … | Always on. | 50 m | the bumper |
| `e_SignalLight_FrontLeft`, … | The indicators. The game never sets them to on. The plugin BlurAddOns makes them blink. | 50 m | `e_exterior`, or the bumper |
| `e_HeadLightCover_Left`, `e_FogLightCover_Left`, `e_RearLightCover_Left`, … | The glass in front of a lamp. | 10 m | the same as the lamp |

**A lamp belongs to the item that holds it.** Look at the gaps of your car. If there is a gap between the lamp and the bonnet, the lamp stays when the bonnet opens: its parent is `e_exterior`.

You can also use a different name. The game then shows the part, and moves it together with its parent. It does no other work with it.

The add-on makes some more parts for you: `m_CollisionMesh`, `E_CarCollider`, `E_ObjectCollider` and `m_shadowCaster` for the collision and the shadow, and `m_…_Bone…` for
[panels that bend](DAMAGE.md#panels-that-bend).

### Names that operate only with the plugin BlurAddOns

These names are **not from the game**. They operate only with the plugin [BlurAddOns](https://github.com/C6G3/BlurAddOns). Without the plugin, the game only shows these parts, and
these lamps stay off.

| Name | For | BlurAddOns |
| --- | --- | --- |
| `e_LowBeam_Left`, … | a lamp that is on only with the low beams | 0.18 |
| `e_HighBeam_Left`, … | a lamp that is on only with the high beams. `e_HeadLight_…` is then on with the two beams. | 0.18 |
| `e_HeadLight_Left_1`, `e_SignalLight_FrontLeft_2`, … | more lamps at the same position. See below. | 0.17 |
| `e_HazardButton` | the button for the hazard lights. It blinks together with them. | 0.17 |
| `e_CabinLight_…` (`e_CabinLight_Reading_Left`) | a lamp in the cabin with its own switch: [Light in the cabin](#light-in-the-cabin-plugin-bluraddons) | 0.18 |
| `e_Siren_1` to `e_Siren_12` | the lamps of a siren | 0.17 |
| `e_Underglow_Front`, `_Back`, `_Left`, `_Right` | the position of the light below the car. An empty is sufficient. | 0.17 |
| `e_EngineBlock` | the engine, which moves on its mounts | 0.15 |
| `e_Needle_…` (`e_Needle_Speed`) | a needle of a dial | 0.15 |
| `e_MirrorSurface_…` (`e_MirrorSurface_Left`) | the glass of a mirror, which shows what is behind the car | 0.15 |
| `e_Extra_…` (`e_Extra_Spoiler`) | all other parts that a script must move | 0.15 |

The guide [Indicators, lights, horn and siren](https://github.com/C6G3/BlurAddOns/blob/main/docs/LIGHTS-AND-SIREN.md) tells you what each of these parts does.

**Lamps with a number.** The game knows only one lamp at each position. BlurAddOns also finds the same name with a number from 1 to 99: `e_HeadLight_Left_1`,
`e_BrakeLight_Left_2`, `e_FogLight_FrontLeft_1`. These lamps go on and off together with the lamp that has no number.

You can use the two types together, or only lamps with numbers. Indicators with numbers can also become bright one after the other. The lamps of a siren always have a number.

For the names with `…`, you can select the text after the word. All cars in the game together can have 52 of these names. This includes the lamps with a number.

## Find a position

Some data of the car contains a position, for example a hinge or the end of an exhaust. This is how you find it in Blender:

1. Select the mesh, and press **Tab**.
2. Select the vertices at the position, for example the vertices around the opening of the pipe.
3. Press **Shift + S**, and click *Cursor to Selected*.
4. Press **N**, and click the tab **View**. *3D Cursor* shows the position: X, Y and Z.

The data of the car has a different sequence:

| In the data | In Blender |
| --- | --- |
| `vx`, to the right | X |
| `vy`, up | **Z** |
| `vz`, to the front | **Y** |

The zero point is the center of the car: in the middle between the four wheels, at the height of the centers of the wheels. Thus do *Add Missing Essential Empties* first. This button puts your
car at the correct position.

## Exhausts

The part `e_Exhaust_…` is only the pipe. The flame is in the data of the car: the list `exhaustEmitters` in `<car>.bin`. If you do not change this list, the flames come out at the positions
of the donor. [Find the position](#find-a-position) of the opening of each pipe, and write it into the list:
[Exhausts](https://github.com/C6G3/BlurAddOns/blob/main/docs/MAKE-A-CAR.md#exhausts).

## Light in the cabin (plugin BlurAddOns)

> [!IMPORTANT]
> **This is a function of the plugin [BlurAddOns](https://github.com/C6G3/BlurAddOns) 0.18, not of the game.** The game has no lamps in the cabin, and its lamps do not put light into a cabin.
> Without the plugin, the lamp stays dark, and there is no light around it.

A light in the cabin has two items. You can also use only one of them:

| Item | What you see | Where it is |
| --- | --- | --- |
| the lamp | a mesh that is bright when the light is on | in the 3D model: a part with the name `e_CabinLight_…` |
| the light | the light on the seats, on the dashboard and on the driver | in the file `BlurAddOns.json` of your add-on |

**The lamp.** Make it as all other lamps: a mesh with the effect `veh_Light_c_h` and [four UV maps](MATERIALS.md#how-lights-work). Then [make a new part](#make-a-new-part) from it below
`e_interior`, for example `e_CabinLight_Reading_Left`.

**The light.** You set it in Blender, and the add-on writes the lines for the file:

1. Click the lamp. If there is no lamp, put the 3D cursor at the position of the light: **Shift + right-click**.
2. In the Blur tab, open *Cabin Lights (BlurAddOns)*, and click *Add Cabin Light*. The light points down. You see it on the meshes around it.
3. Press **G** to move the light, and **R** to turn it.
4. Change the numbers in the panel: *Angle*, *Reach*, *Color* and *Intensity*.
5. Click *Generate Light Settings*. The lines are then in the clipboard, and also in the text `<your car> cabin lights` in the *Text Editor* of Blender.
6. Open `BlurAddOns.json` of your add-on, and paste the lines into the group `lights`. [What each line does](https://github.com/C6G3/BlurAddOns/blob/main/docs/ADD-ON-SETTINGS.md#lamps-in-the-cabin)

- The position, the direction and the angle are the same in the game. The brightness in Blender is only approximately that of the game.
- A maximum of three lights can put light into the cabin at the same time.
- The export does not write these lights into the 3D model.

## Make a new part

Example: a piece of the bonnet must open by itself.

1. Click the mesh of the bonnet, and press **Tab**.
2. Select the faces of the piece. Press **P**, and click *Selection*. Press **Tab** again. The piece is then a mesh by itself.
3. Put the 3D cursor on the line around which the piece must turn: **Shift + right-click**.
4. Click the piece. Then hold **Shift**, and click the part that is the parent of the new part.
5. In the Blur tab, click *New Part*. Write a name, and keep *Take the Selected Meshes* on.

**What happens:** the add-on makes an empty with this name at the 3D cursor. It puts the empty below the parent, and your mesh below the empty. The export writes the
part into the list of the model.

The new part moves together with its parent. If the parent is a bumper, the part also hangs loose with the bumper after a crash.

You can also make a new mesh, give it a Blur material, and make a part from it with the same steps.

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

The shapes that the model already has are in the collection *Collision*. This collection is hidden. In the hierarchy, each shape is below its part: `e_bonnet ▸ COL e_bonnet body ▸
COL e_bonnet hull`. Thus it moves together with the part. Change the shapes there:

- You can move, turn, scale and delete hulls, boxes, spheres, cylinders, capsules and cones.
- Some objects near the road have a mesh as their collision shape. These do not change.
- 14 objects have a different type of collision. You cannot add shapes or parts to them. The export tells you.

## Persons

The mesh of a person has a **vertex group for each bone**, for example `leftforearm` or `spine2`. A vertex group tells the game how much a bone moves each point of the mesh.
Change it in *Weight Paint*. The game uses the four largest values for each point. A part can use all bones that the model uses.

The import does not show the skeleton and the animations of persons.
