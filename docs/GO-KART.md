# Example: a go-kart from a different game

This guide shows a full conversion, step by step. The car is a go-kart from GTA V, with its livery. At the end, it drives in Blur.

You need Blender 5, the add-on **Blur Model Tools**, and an add-on that imports your source file. For GTA V, this is **Sollumz**. For the data of the car, you need
[26Viewer](https://github.com/C6G3/26Viewer).

Each step tells you what to do, and why the game needs it. A shorter list of the steps is in [Make your own car on a donor](MY-CAR.md).

![The kart after the import](images/kart/01-kart-imported.jpg)

The sequence is always the same:

1. [Import the car](#1-import-the-car)
2. [Clean the scene](#2-clean-the-scene)
3. [Divide the wheels](#3-divide-the-wheels)
4. [Divide the body](#4-divide-the-body)
5. [Give each surface a Blur material](#5-give-each-surface-a-blur-material)
6. [Make the lamps](#6-make-the-lamps)
7. [Select a donor](#7-select-a-donor)
8. [Build the hierarchy](#8-build-the-hierarchy)
9. [Add the missing parts](#9-add-the-missing-parts)
10. [Make the wheels](#10-make-the-wheels)
11. [Make the collision and the light](#11-make-the-collision-and-the-light)
12. [Export the two files](#12-export-the-two-files)
13. [Change the data of the car](#13-change-the-data-of-the-car)

Save your file after each step.

## 1. Import the car

1. Delete the cube, the camera and the lamp: press **A**, then **X**.
2. Click *File ▸ Import*, and select your file. For the kart, this is `gokart.yft`.
3. Save the scene.
4. If parts are magenta, their textures are missing. Click *File ▸ External Data ▸ Find Missing Files*, and select the folder with the textures.
5. At the top right of the 3D view, click *Material Preview*.

Some parts can stay magenta. GTA V uses shared textures that contain only one color. They are not necessary, because you make new materials in step 5.

## 2. Clean the scene

Only the meshes are necessary. The skeleton, the constraints and the collision shapes of the other game have no function in Blur.

1. In the Outliner, rename the collection to `My Kart`.
2. Select all meshes that you see. Press **Alt + P**, and click *Clear and Keep Transformation*.
3. Delete the skeleton, the empties, and the meshes with `.col` in their names.
4. If a wheel has a constraint, remove it: *Object Constraint Properties*, then **X**.

## 3. Divide the wheels

In Blur, a tire and a rim are two different parts. In this step you only divide them. In step 10, the add-on makes the wheels of Blur from them.

1. Click a wheel, and press **Tab**.
2. Press **A** to select all of it.
3. Press **P**, and click *By Material*. The rim and the tire are then two objects.

![The wheels before you divide them](images/kart/02-wheels-selected.jpg)

GTA V has only the wheels of the left side. For Blur, four wheels are necessary:

1. Put the 3D cursor in the center of the car: **Shift + C**.
2. At the top of the 3D view, set *Transform Pivot Point* to *3D Cursor*.
3. Select the rims and the tires. Press **Shift + D**, then **Esc**.
4. Press **Ctrl + M**, then **X**, then **Enter**. The copies are then on the other side.
5. Press **Ctrl + A**, and click *Scale*. Without this step, the faces of the copies point to the incorrect side.

![Four wheels](images/kart/03-four-wheels.jpg)

## 4. Divide the body

**The rule:** what moves, falls off or lights up by itself is a part by itself. All other meshes can stay together.

| Piece of the kart | Why it is a part |
| --- | --- |
| the nose | It falls off in a crash. It is the front bumper. |
| the hoop at the rear | It falls off in a crash. It is the rear bumper. |
| the steering wheel | It turns. |
| the front lamps and the rear lamps | They go on and off. |
| the number plate | It falls off with the nose. |
| the frame, the engine, the side boxes | They do not move. They stay together. |

1. Click the mesh, and press **Tab**.
2. Move the pointer above the piece, and press **L**. This selects all faces that are connected.
3. If the piece has more than one layer, press **L** above the other layers also.
4. Press **P**, and click *Selection*.
5. Give the new object a clear name with **F2**.

![The nose is selected](images/kart/04-nose-selected.jpg)

To connect pieces that stay together, select them, and press **Ctrl + J**.

Then remove the materials that an object does not use: *Material Properties*, the small arrow, *Remove Unused Slots*.

## 5. Give each surface a Blur material

1. Click the mesh, and select the material in *Material Properties*.
2. In *Blur Material*, click **Choose Blur Effect…**. Write the first letters of the effect, and select it.
3. Look at *Textures*. The add-on uses the picture that the material already has. If it is not the correct picture, click the folder at `g_MeshTexture`, and
   select the texture.

If you select a different effect later, your pictures stay. Textures that all cars share, for example the cracks in glass, go into empty fields when they
are in the scene.

![Backface Culling is in the settings of the material](images/kart/05-backface-culling.jpg)

**Backface Culling.** Blur shows a face only from its front. The nose has a black inner layer at the same position as the livery. The add-on sets
*Backface Culling* to on for each material that gets a Blur effect. Blender then shows what the game shows. The picture shows where this setting is.

These are the materials of the kart:

| Surface | Effect | Texture |
| --- | --- | --- |
| livery | `veh_Paint_b_c_h` | the picture with the livery |
| black plastic | `veh_Default_a_b_c_f_h` | none |
| frame | `veh_Default_a_b_c_f_h` | none. Its color is in `g_vMtlParameters` 4, 5 and 6: red, green and blue. |
| engine, seat, floor | `veh_Default_b_c_f_h` | the picture with the small parts |
| rims | `veh_Alloy_b_f` | the picture of the rim |
| tires | `veh_Matt_b_c_f_h` | the picture of the tire |
| number plate | `veh_Neon_c_g_h` | a plate of a car of the game |

- **The letters switch functions off.** `a` is the texture, `b` is the bump texture, `c` and `h` are the damage, `f` is the scratches. An effect with `a` has only a color.
- **Livery and paint.** On `veh_Paint`, the alpha of the texture is the quantity of the livery. With alpha 1, you see the texture. With alpha 0, you see the color
  that the player selects. The livery of the kart has no alpha, thus you always see it.
- **UV maps.** The add-on uses the first UV map in the list. If the livery is in the second map, remove the first map.
- **A color without a texture** comes from the three numbers. Blender shows it also.

![The kart with Blur materials](images/kart/06-blur-materials.jpg)

## 6. Make the lamps

A lamp has three items: a **mesh**, a **material** and a **name**.

### The mesh

The kart has one lamp at the front and one lamp at the rear. Blur uses left lamps and right lamps. Thus cut each lamp into two:

1. Click the lamp, and press **Tab**. Press **A**, then **Alt + J**. The two triangles become one face.
2. Press **Ctrl + R**, move the pointer above the lamp, and click two times.
3. Select the left half. Press **P**, and click *Selection*.

GTA V had three meshes at the rear, at the same position: tail light, brake light and reversing light. Keep only one, and delete the others.

### The material

Use the effect `veh_Light_c_h`. Its texture shows each lamp three times: off, on, and broken. The easiest method is to use the lamp texture of a car of the
game:

1. Import a car of the game that has good lamps. We used the Lotus Exige.
2. Click your lamp. In the list of materials, select its material with `veh_Light_c_h`.
3. Delete the imported car. The material stays.

**Four UV maps** are necessary for each lamp. Each map tells the game where one picture of the lamp is. Make them in *Object Data Properties ▸ UV Maps*. Use
these names accurately:

| UV map | Picture of the lamp |
| --- | --- |
| `UVMap` | off |
| `UV On / Dents` | on |
| `UVMap.001` | broken, off |
| `UV Smashed On` | broken, on |

1. Click *UV Editing* at the top of the window.
2. Select the first UV map in the list. In the left window, move and scale the face. Put it on the picture of the lamp that is off.
3. Do the same for the other three maps.

![The map for "on" is on the bright lamp](images/kart/07-lamp-uv-maps.jpg)

In this picture, `UV On / Dents` is selected. The square at the left is on the bright lamp. The left window shows only what glows.

### The name

The name of the part tells the game when the lamp is on:

| Name | The lamp is on |
| --- | --- |
| `e_HeadLight_Left`, `e_HeadLight_Right` | with the headlights |
| `e_RearLight_Left`, … | with the tail lights |
| `e_BrakeLight_Left`, … | when you brake |
| `e_RearAndBrakeLight_Left`, … | with the tail lights, and brighter when you brake |
| `e_ReverseLight_Left`, … | in the reverse gear |

The rear lamps of the kart are tail lights and brake lights. Thus their name is `e_RearAndBrakeLight_…`.

### Where is the flare?

A flare is the glow around a lamp. You do not make it in Blender.

- **The game puts the flare in the middle of the mesh of the lamp.** To move the flare, move the mesh.
- **The origin of the lamp has no effect on the flare.** The origin is only important for parts that turn.
- **One mesh has one flare.** If you want a flare on each of four small lamps, make four parts.
- The dimension and the brightness of the flare are in the data of the car. Change them in 26Viewer.

[How flares work](../BLUR_MATERIALS.md#how-flares-work)

## 7. Select a donor

Your car uses the file of a car of the game: the **donor**. Get the file with 26Viewer: right-click the model, then **Extract**.

The donor gives your car its weight, its handling and its list of parts. Compare these items:

| Item | Why |
| --- | --- |
| **Does it have your parts?** | A bumper can only fall off when the donor has this bumper. |
| weight and handling | They stay as they are, until you change the data of the car. |
| distance between the wheels | The nearer it is to your car, the less you must change. |

For the kart, we first used the Lotus Exige. It is small, but it has no bumpers. The **Renault Mégane Trophy** is better. It has two bumpers and a steering
wheel, its mass is 900 kg, and it has much grip.

Also extract the rim file of the donor. It is in `models/vehicles/wheels`, and it has the same name. Put it into a different folder. It is necessary in
step 10.

Click *File ▸ Import ▸ Blur Model*, and select the donor. Then hide its collection with the eye in the Outliner.

## 8. Build the hierarchy

The parent tells the game what moves together. If the nose falls off, all its children fall off with it.

1. Click *Add ▸ Empty ▸ Plain Axes*. Make four empties: `e_exterior`, `e_interior`, `e_bumper_front` and `e_bumper_back`. Keep them in the center of the scene.
2. Select the children first, then the parent. Press **Ctrl + P**, and click *Object (Keep Transform)*.

| Parent | Children |
| --- | --- |
| `e_exterior` | the frame, the side boxes, the front lamps, `e_bumper_front`, `e_bumper_back` |
| `e_bumper_front` | the nose, the number plate |
| `e_bumper_back` | the hoop, the rear lamps |
| `e_interior` | the seat, the steering wheel |

3. If one mesh is a full part, an empty is not necessary. Give the mesh the name of the part. The add-on makes the empty in step 9:

| Mesh | Name |
| --- | --- |
| tires | `e_Tyre_FrontLeft`, `e_Tyre_FrontRight`, `e_Tyre_BackLeft`, `e_Tyre_BackRight` |
| rims | `e_AlloyRim_FrontLeft`, … |
| front lamps | `e_HeadLight_Left`, `e_HeadLight_Right` |
| rear lamps | `e_RearAndBrakeLight_Left`, `e_RearAndBrakeLight_Right` |
| steering wheel | `e_SteeringWheel` |
| number plate | `e_LicensePlate_Front` |

> [!NOTE]
> The donor uses the same names. Thus Blender adds `.001` to your names. This is not a problem, because the add-on ignores it. But make sure that you select
> your empty, and not the empty of the donor.

![The hierarchy after step 9](images/kart/08-hierarchy.jpg)

**Where is the origin?** For most parts, the origin stays in the center of the car. The add-on puts the origin of each wheel into the middle of its tire. The
game has its own numbers for the hinges of doors.

## 9. Add the missing parts

Press **N** in the 3D view, and click the **Blur** tab.

![The Blur tab](images/kart/12-check-model.jpg)

1. At *Donor*, select the collection of the donor. At *My Car*, select `My Kart`.
2. Click **Add Missing Essential Empties**.

The button does this:

- It adds the parts that each car must have: the wheels, the brake discs, the doors, and the points that bend in a crash.
- It makes an empty for each mesh with the name of a part. This is also correct for the rear lamps, although the Mégane does not have `e_RearAndBrakeLight_…`.
- It puts the pivot of each wheel into the middle of its tire.

## 10. Make the wheels

A wheel of Blur is in **two files**:

| File | What it contains |
| --- | --- |
| the model of the car | the tire, the brake, and the ring in the tire |
| `models/vehicles/wheels/gokart.model` | the spokes, the lip and the cap. One rim is for all four wheels. |

If the spokes stay in the model of the car, each wheel has two rims in the game: yours and that of the donor.

1. Click **Make Wheels…**.
2. Select the rim file of the donor.

![The tires keep their rings, and the new rim is beside the kart](images/kart/10-make-wheels.jpg)

In this picture, only the rings are in the tires of the kart. The new collection `My Kart Rims` contains the rim. **The rim is much larger than the kart. This is
correct:** in a rim file, all rims have the same dimension. The data of the car makes it small again.

The disc in the rim is the picture that the game shows at high speed.

The button also calculates your numbers, and writes them into a text. To read it, open the *Text Editor*, and select `My Kart numbers`. They are necessary in step 13.

![The numbers of the kart](images/kart/11-numbers.jpg)

## 11. Make the collision and the light

1. Click **Generate Collision**. The kart got 10 shapes and a shadow. The largest distance to the kart is 1.1 cm.

![The shapes for collisions](images/kart/09-collision.jpg)

You see the shapes when you set the collection *My Kart Collision* to on. The largest shape is for objects near the road. It is larger than the car, as on the
cars of the game.

2. Select no mesh, and click **Bake Light**. This calculates how much daylight comes to each point of the kart.

![Bake Light is the last button](images/kart/13-bake-light.jpg)

Blur keeps this data in the **vertex colors** of each mesh. The game does not calculate it. GTA V uses the vertex colors for different data, thus the button
replaces them. To see them, set *Viewport Shading* to *Solid*, and set its color to *Attribute*:

![The light in the vertices of the kart](images/kart/14-light-in-the-vertices.jpg)

The colors show the direction of the light. The floor and the inner side of the wheels get less daylight than the nose and the side boxes.

3. Click **Check Model**, and read the list.

The kart has one message: the distance between its wheels is 1.20 m, and that of the donor is 2.61 m. This is correct, because a kart is small. But the game must
know it. See step 13.

If you change a mesh after this step, click the buttons of steps 10 and 11 again.

## 12. Export the two files

1. Click an object of the kart. Click **Export Model**, and write the name `gokart.model`.
2. Click the rim in the collection `My Kart Rims`. Click **Export Model** again, and write the same name, `gokart.model`, but in a different folder.
3. In 26Viewer, make a new add-on from the same donor.
4. Replace its two models with your files:

| Your file | Position in the add-on |
| --- | --- |
| the kart | `models/vehicles/gokart.model` |
| the rim | `models/vehicles/wheels/gokart.model` |

## 13. Change the data of the car

**The game does not read the positions of the wheels from the model.** Without this step, the wheels are at the positions of the donor, more than one meter from
the kart.

Open the add-on in 26Viewer, and set *Edit Mode* to on. Change these fields, and save.

### The wheels

These are the numbers from `My Kart numbers`:

| Table | Field | Kart | Donor |
| --- | --- | --- | --- |
| `gokart handling.bin` | `wheelBase` | 1.1967 | 2.613 |
| `gokart handling.bin` | `trackWidthFront` | 1.1057 | 1.666 |
| `gokart handling.bin` | `trackWidthRear` | 1.1503 | 1.666 |
| `gokart handling.bin` | `radius` in `frontTyres` | 0.137 | 0.317 |
| `gokart handling.bin` | `radius` in `rearTyres` | 0.1399 | 0.317 |
| `gokart.bin` | `wheelScaleFront` | 0.1468 | 0.507 |
| `gokart.bin` | `wheelScaleRear` | 0.1492 | 0.507 |
| `gokart.bin` | `wheelDepthFront` | 0.0184 | 0.107 |
| `gokart.bin` | `wheelDepthRear` | 0.0614 | 0.113 |

### The gears

A small tire turns faster and pushes harder. With the gears of the donor, the rear wheels of the kart spin, and the kart turns to one side. Thus change `finalRatio`
in `gokart handling.bin`:

`new finalRatio = finalRatio of the donor × radius of your tire ÷ radius of the tire of the donor`

For the kart: 3.15 × 0.14 ÷ 0.317 = **1.389**.

### The driver

The driver also sits at the position of the donor. His feet were in front of the nose of the kart. Change these fields in `gokart.bin`:

| Field | Kart | Meaning |
| --- | --- | --- |
| `DriverOffset` | 0.4, -0.18, -0.15 | moves the driver: to the right, up, to the front |
| `SteeringWheelPosition` | -0.4, 0.62, 0.19 | where the hands are. **It starts at the driver, not at the car.** |
| `SteeringWheelRadius` | 0.16 | the radius of the steering wheel |

To calculate `SteeringWheelPosition`, take the position of your steering wheel in the car, and subtract `DriverOffset`:

| | to the right | up | to the front |
| --- | --- | --- | --- |
| steering wheel of the kart | 0 | 0.44 | 0.04 |
| `DriverOffset` | 0.4 | -0.18 | -0.15 |
| `SteeringWheelPosition` | -0.4 | 0.62 | 0.19 |

You can find `DriverOffset` only with tests: change it, start a race, and look at the driver.

### The result

![The kart in the game](images/kart/15-kart-in-the-game.jpg)

Start the game, and look at the car. Examine the lamps, the wheels at high speed, a crash, and the car from a large distance.
