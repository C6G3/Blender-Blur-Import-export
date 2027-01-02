# Make your own car: a go-kart as the example

This guide shows you how to put your own car into Blur, step by step. The example is a go-kart from GTA V, with its livery. At the end, it drives in Blur. The steps are the same for each
car.

These programs are necessary:

- Blender 5 with the add-on **Blur Model Tools**
- an add-on that imports your source file. For GTA V, this is **Sollumz**.
- [26Viewer](https://github.com/C6G3/26Viewer), for the files and the data of the car

![The kart after the import](images/kart/01-kart-imported.jpg)

## How it works

A car of Blur is one `.model` file. This file contains more than the meshes:

| In the file | What the game does with it | Who makes it |
| --- | --- | --- |
| meshes and materials | It shows them. | you, in steps 1 to 7 |
| a list of parts, each with a parent | It opens doors, turns wheels, sets lamps to on, and lets bumpers hang loose after a crash. | you make the main parts in step 3, and the add-on makes the others in step 10 |
| collision shapes | It calculates crashes with them. It does not use the meshes for this. | the add-on, in step 12 |
| a shadow | It puts it on the road. | the add-on, in step 12 |
| daylight in the vertices | It makes the cabin and the area below the car darker. | the add-on, in step 12 |

Your car starts from the file of a **donor**: a car of the game that you import. The add-on compares your car with the donor, and makes what is missing. The export takes the file of the
donor, removes its meshes, and writes your car into it. The donor in your scene and its file do not change.

The sequence is always the same:

1. [Import the car](#1-import-the-car)
2. [Clean the scene](#2-clean-the-scene)
3. [Make the hierarchy](#3-make-the-hierarchy)
4. [Divide the wheels](#4-divide-the-wheels)
5. [Divide the body](#5-divide-the-body)
6. [Give each surface a Blur material](#6-give-each-surface-a-blur-material)
7. [Make the lamps](#7-make-the-lamps)
8. [Select a donor](#8-select-a-donor)
9. [Put the meshes below their parents](#9-put-the-meshes-below-their-parents)
10. [Add the missing parts](#10-add-the-missing-parts)
11. [Make the wheels](#11-make-the-wheels)
12. [Make the collision and the light](#12-make-the-collision-and-the-light)
13. [Export the two files](#13-export-the-two-files)
14. [Change the data of the car](#14-change-the-data-of-the-car)
15. [Set the camera behind the car](#15-set-the-camera-behind-the-car)
16. [Do a test in the game](#16-do-a-test-in-the-game)

Save your file after each step. You can do steps 10 to 13 again when you want.

## 1. Import the car

1. Delete the cube, the camera and the lamp: press **A**, then **X**.
2. Click *File ▸ Import*, and select your file. For the kart, this is `gokart.yft`.
3. Save the scene.
4. If parts are magenta, their textures are missing. Click *File ▸ External Data ▸ Find Missing Files*, and select the folder with the textures.
5. At the top right of the 3D view, click *Material Preview*.

Some parts can stay magenta. GTA V uses shared textures that contain only one color. They are not necessary, because you make new materials in step 6.

## 2. Clean the scene

Only the meshes are necessary. The skeleton, the constraints and the collision shapes of the other game have no function in Blur.

1. In the Outliner, rename the collection to `My Kart`.
2. Select all meshes that you see. Press **Alt + P**, and click *Clear and Keep Transformation*.
3. Delete the skeleton, the empties, and the meshes with `.col` in their names.
4. If a wheel has a constraint, remove it: *Object Constraint Properties*, then **X**.

**Look at the number of triangles.** A car of the game has approximately 35,000. We drove a car with 320,000 triangles in a race, and the game showed it correctly. But each car in the race
uses the graphics card, thus do not use more triangles than necessary. Simple versions of the car for a large distance are possible, but not necessary: [Export](DETAILS.md#export).

## 3. Make the hierarchy

The hierarchy tells the game what moves together. Make the parents first. The meshes go below them in step 9.

```text
My Kart                 the collection: all objects in it go into one file
└─ DefaultElement       the main parent: the full kart. Each car of the game has this part.
   ├─ e_exterior        a parent: all items on the outer side
   │  ├─ e_bumper_front a part that moves by itself: the nose
   │  └─ e_bumper_back  a part that moves by itself: the hoop at the rear
   └─ e_interior        a parent: the seat and the steering wheel
```

These parts are **empties**. An empty is an object without a mesh. Its name tells the game what the part does: [The names of the parts](PARTS.md#the-names-of-the-parts). Make an empty for each
part of your car that moves by itself. For example, a car with doors also has `e_door_left` and `e_door_right` below `e_exterior`.

1. Click the collection `My Kart` in the Outliner. New objects then go into it.
2. Press **Shift + S**, and click *Cursor to World Origin*. The parents must be in the center of the scene.
3. Click *Add ▸ Empty ▸ Plain Axes*. Press **F2**, and write `DefaultElement`.
4. In the same way, make `e_exterior`, `e_interior`, `e_bumper_front` and `e_bumper_back`.
5. Select `e_exterior` and `e_interior`. Hold **Shift**, and click `DefaultElement`. Press **Ctrl + P**, and click *Object (Keep Transform)*.
6. Select `e_bumper_front` and `e_bumper_back`. Hold **Shift**, click `e_exterior`, and press **Ctrl + P** again.

In step 10, the add-on makes one more object above `DefaultElement`, with the name `My Kart`. It stands for the file.

## 4. Divide the wheels

In Blur, a tire and a rim are two different parts. In this step you only divide them. In step 11, the add-on makes the wheels of Blur from them.

1. Click a wheel, and press **Tab**.
2. Press **A** to select all of it.
3. Press **P**, and click *By Material*. The rim and the tire are then two objects.

> [!IMPORTANT]
> The tire of the kart has one material. **The tire of a different model can have two or more**, for example one for its side and one for its tread. You then get more than two objects. Look at
> each of them. Select all pieces of the tire, and press **Ctrl + J** to connect them.

![The wheels before you divide them](images/kart/02-wheels-selected.jpg)

**For Blur, four wheels are necessary, and each one must be accurately at its position.** What you must do is different for each model:

| Your model has | What you do |
| --- | --- |
| four full wheels at the correct positions | Continue with step 5. |
| wheels on one side only | Copy them to the other side, as shown below. The kart is such a model: its two wheels already have the correct dimensions and positions. |
| only one wheel | Make three copies with **Shift + D**. Move each copy to the center of its wheel arch. Mirror the copies for the other side. |
| wheels beside the car, or at the zero point | Move each wheel to the center of its wheel arch. |

To move a wheel accurately, press **N**, and write the numbers at *Location*. The left and the right wheel have the same numbers for Y and Z, and the opposite number for X.

To copy the two wheels of the kart to the other side:

1. Put the 3D cursor in the center of the car: **Shift + C**.
2. At the top of the 3D view, set *Transform Pivot Point* to *3D Cursor*.
3. Select the rims and the tires. Press **Shift + D**, then **Esc**.
4. Press **Ctrl + M**, then **X**, then **Enter**. The copies are then on the other side.
5. Press **Ctrl + A**, and click *Scale*. Without this step, the faces of the copies point to the incorrect side.

![Four wheels](images/kart/03-four-wheels.jpg)

## 5. Divide the body

**The rule:** an item that moves, hangs loose after a crash, or lights up by itself is a part by itself. All other meshes can stay together.

| Piece of the kart | Why it is a part |
| --- | --- |
| the nose | It is the front bumper. It can [hang loose after a crash](DAMAGE.md). |
| the hoop at the rear | It is the rear bumper. It can hang loose also. |
| the steering wheel | It turns. |
| the front lamps and the rear lamps | They go on and off. |
| the number plate | It goes away at the first hit. |
| the frame, the engine, the side boxes | They do not move. They stay together. |

1. Click the mesh, and press **Tab**.
2. Move the pointer above the piece, and press **L**. This selects all faces that are connected.
3. If the piece has more than one layer, press **L** above the other layers also.
4. Press **P**, and click *Selection*.
5. Give the new object a clear name with **F2**.

![The nose is selected](images/kart/04-nose-selected.jpg)

To connect pieces that stay together, select them, and press **Ctrl + J**.

Then remove the materials that an object does not use: *Material Properties*, the small arrow, *Remove Unused Slots*.

## 6. Give each surface a Blur material

An **effect** tells the game how a surface looks, for example paint, glass or rubber. The numbers in the picture are those of the steps:

![The side box is selected. At the right side are the list of its materials, and the section Blur Material with the effect and the textures](images/kart/16-material-sections.jpg)

1. Click the mesh.
2. At the right side, click the tab **Material Properties**. The **list of the materials** is at the top. Click the material that you want to change.
3. Open the section **Blur Material** below it. If you do not see it, turn the wheel of the mouse above this area.
4. Click **Choose Blur Effect…**. Write the first letters of the effect, and select it. The button then shows its name.
5. Look at *Textures*. The add-on uses the picture that the material already has. If it is not the correct picture, click the folder at `g_MeshTexture`, and select the texture.

These are the materials of the kart. For all other surfaces, see [Select the effect for a surface](MATERIALS.md#select-the-effect-for-a-surface).

| Surface | Effect | Texture |
| --- | --- | --- |
| livery | `veh_Paint_b_c_h` | the picture with the livery |
| black plastic | `veh_Default_a_b_c_f_h` | none |
| frame | `veh_Default_a_b_c_f_h` | none. Its color is in `g_vMtlParameters` 4, 5 and 6: red, green and blue. |
| engine, seat, floor | `veh_Default_b_c_f_h` | the picture with the small parts |
| rims | `veh_Alloy_b_f` | the picture of the rim |
| tires | `veh_Matt_b_c_f_h` | the picture of the tire |
| number plate | `veh_Neon_c_g_h` | a plate of a car of the game |

- **Livery and paint.** The livery of the kart has no alpha, thus you always see it. With alpha, the paint that the player selects is visible at some points:
  [A picture on the paint](MATERIALS.md#select-the-effect-for-a-surface).
- **UV maps.** The add-on uses the first UV map in the list. If the livery is in the second map, remove the first map.

![Backface Culling is in the settings of the material](images/kart/05-backface-culling.jpg)

**Blur shows a face only from its front.** The add-on sets *Backface Culling* to on for each material that gets a Blur effect. Blender then shows what the game shows. The picture shows where
this setting is. The nose has a black inner layer at the same position as the livery: without this setting, the two layers flicker. If you see a thin mesh from its two sides, for example a
wing or a flag, it needs two sides. Use the modifier *Solidify*.

## 7. Make the lamps

A lamp has three items: a **mesh**, a **material** and a **name**.

### The mesh

The kart has one lamp at the front and one lamp at the rear. Blur uses left lamps and right lamps. Thus cut each lamp into two:

1. Click the lamp, and press **Tab**. Press **A**, then **Alt + J**. The two triangles become one face.
2. Press **Ctrl + R**, move the pointer above the lamp, and click two times.
3. Select the left half. Press **P**, and click *Selection*.

GTA V had three meshes at the rear, at the same position: tail light, brake light and reversing light. Keep only one, and delete the others.

### The material

Use the effect `veh_Light_c_h`. Its texture shows each lamp more than one time: off, on, and broken. The easiest method is to use the lamp texture of a car of the game:

1. Import a car of the game that has good lamps. We used the Lotus Exige.
2. Click your lamp. In the list of materials, select its material with `veh_Light_c_h`.
3. Delete the imported car. The material stays.

### The four UV maps

Each lamp has four UV maps. Each map tells the game where one picture of the lamp is: [How lights work](MATERIALS.md#how-lights-work).

1. In *Object Data Properties ▸ UV Maps*, make four maps with these names: `UVMap`, `UV On / Dents`, `UVMap.001` and `UV Smashed On`.
2. Click *UV Editing* at the top of the window.
3. Select `UVMap` in the list. In the left window, move and scale the face. Put it on the picture of the lamp that is **off**.
4. Select `UV On / Dents`, and put the face on the lamp that is **on**.
5. Select `UVMap.001`, and put the face on the lamp that is **broken**.
6. Select `UV Smashed On`, and put the face on the lamp that is **broken and on**. If there is no such picture, use the same picture as in step 5.

![The map for "on" is on the bright lamp](images/kart/07-lamp-uv-maps.jpg)

In this picture, `UV On / Dents` is selected. The square at the left is on the bright lamp. The left window shows only what glows.

### The name

The name of the part tells the game when the lamp is on. The front lamps of the kart are `e_HeadLight_Left` and `e_HeadLight_Right`. Its rear lamps are tail lights and brake lights. Thus their
names are `e_RearAndBrakeLight_Left` and `e_RearAndBrakeLight_Right`. All other lamps: [Names of the game](PARTS.md#names-of-the-game).

You do not make the flare, the glow around the lamp, in Blender: [How flares work](MATERIALS.md#how-flares-work).

## 8. Select a donor

Get the file of the donor with 26Viewer: right-click the model, then **Extract**. The donor gives your car its weight, its handling and its bend points. Compare these items:

| Item | Why |
| --- | --- |
| the length, the distance between the wheels, and where the engine is | The nearer they are to your car, the less you must change in the data of the car. |
| bend points for your panels | Without them, a bumper or a bonnet does not [bend in a crash](DAMAGE.md#panels-that-bend). |

The donor does not need the other parts of your car. For the kart, we first used the Lotus Exige. It is small, but it has no bend points for bumpers. The **Renault Mégane Trophy** is better.
It has bend points for two bumpers, its mass is 900 kg, and it has much grip.

Also extract the rim file of the donor. It is in `models/vehicles/wheels`, and it has the same name. Put it into a different folder, for example `C:\Blur work\donor\wheels`. It is necessary
in step 11.

Click *File ▸ Import ▸ Blur Model*, and select the donor. Then hide its collection with the eye in the Outliner. The position of your car in the scene is not important. The add-on finds the
correct position from your four tires.

## 9. Put the meshes below their parents

You made the parents in [step 3](#3-make-the-hierarchy). Now put each mesh below its parent. If the nose hangs loose after a crash, all its children hang with it.

1. Select the children first. Then hold **Shift**, and click the parent.
2. Press **Ctrl + P**, and click *Object (Keep Transform)*.

| Parent | Children |
| --- | --- |
| `e_exterior` | the frame, the side boxes, the front lamps, `e_bumper_front`, `e_bumper_back` |
| `e_bumper_front` | the nose, the number plate |
| `e_bumper_back` | the hoop, the rear lamps |
| `e_interior` | the seat, the steering wheel |

3. If one mesh is a full part, an empty is not necessary. Give the mesh the name of the part. The add-on makes the empty in step 10:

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

![The hierarchy after step 10](images/kart/08-hierarchy.jpg)

**Where is the origin?** For most parts, the origin stays in the center of the car. The add-on puts the origin of each wheel into the middle of its tire. The
game has its own numbers for the hinges of doors.

## 10. Add the missing parts

Press **N** in the 3D view, and click the **Blur** tab.

![The Blur tab](images/kart/12-blur-tab.jpg)

1. At *Donor*, select the collection of the donor. At *My Car*, select `My Kart`.
2. Click **Add Missing Essential Empties**.

**The button makes empties only. It does not make a mesh, and it does not copy a mesh from the donor.** It adds the parts that almost all cars of the game have, and that your car does not have.

| After you click the button | What you do |
| --- | --- |
| There is an empty for a part that your car has, for example `e_bonnet`. | Put the mesh of this part below the empty, as in step 9. |
| There is an empty for a part that your car does **not** have. The kart has no doors, but there is an empty `e_door_left`. | Nothing. Do not delete the empty, and do not make a door. An empty without a mesh has no effect in the game. |

The button also does this work:

- It gives each new empty the name, the parent and the pivot of the donor. It puts the pivot of each wheel into the middle of its tire.
- It makes an empty for each mesh with the name of a part. This is also correct for the rear lamps, although the Mégane does not have `e_RearAndBrakeLight_…`.
- It gives a parent to each object that has no parent. A part gets the parent that it has in the donor. A mesh goes below `e_exterior`.
- It adds the bend points, and moves them to your panels.

If you want parts of the donor, for example its brakes, copy them into your collection. The export keeps them as they are.

## 11. Make the wheels

A wheel of Blur is in **two files**:

| File | What it contains |
| --- | --- |
| the model of the car | the tire, the brake, and the ring in the tire |
| `models/vehicles/wheels/gokart.model` | the spokes, the lip and the cap. One rim is for all four wheels. It also has a flat picture of a rim that turns, for high speed. |

If the spokes stay in the model of the car, each wheel has two rims in the game: yours and that of the donor.

1. Make sure that the tires and the full rims have the names of step 9.
2. Click **Make Wheels…**.
3. Select the **rim file of the donor** from step 8: `C:\Blur work\donor\wheels\renault_meganetrophy_stock.model`.

**Do not select a file of your own add-on.** The add-on for Blender only reads the file that you select here, as a pattern. Your own rim file, `gokart.model`, is the result: you make it in
step 13.

![At the left, the new rim is beside the kart. At the right, the ring stays in the tire, without a gap](images/kart/10-make-wheels.jpg)

The button does this work:

- **It divides each rim.** The ring in the tire stays in the car.
- **It closes the gap between the ring and the edge of the tire.** At high speed, the game removes the spokes and the lip, and shows the flat picture. If there is a gap, you then see through
  the wheel.
- **It makes the collection `My Kart Rims`** from the front right rim, with three simpler rims for larger distances. The rim is much larger than the kart. This is correct: in a rim file, all
  rims have the same dimension. The data of the car makes it small again.
- **It calculates your numbers**, and writes them into a text. To read it, open the *Text Editor*, and select `My Kart numbers`. They are necessary in step 14.

![The numbers of the kart](images/kart/11-numbers.jpg)

The button keeps your full rims. If you want to change a rim, change it, and click the button again. The flat picture is that of the donor. To change it, replace its texture.

**If the wheels of a car are already divided**, for example in a car that you made before, click **Close Wheel Gaps**. This button only closes the gaps between the rings and the tires.

## 12. Make the collision and the light

### The collision

The game uses simple shapes, not the meshes, to calculate a crash. Click **Generate Collision** to make them. The kart got 10 shapes and a shadow. The largest distance between a shape and the
kart is 1.1 cm.

![The shapes for collisions](images/kart/09-collision.jpg)

- Each part that is solid in the donor gets a shape around your mesh. Bumpers, bonnet, boot, doors, wings, mirrors and number plates always get one. Without it, they cannot
  [hang loose after a crash](DAMAGE.md#parts-that-hang-loose).
- The full car gets three shapes: for the road, for other cars, and for objects near the road. The last one is larger than the car, as on the cars of the game.
- The shapes are in the collection `My Kart Collision`. Set it to on to see them. If you delete a shape or the full collection, click the button again.

### The light

Blur does not calculate how much daylight comes into a cabin or below a car. This data is in the **vertex colors** of each mesh. Select no mesh, and click **Bake Light**. This calculates the
light for all meshes. If you select some meshes first, it does it only for these.

GTA V uses the vertex colors for different data, thus the button replaces them. To see them, set *Viewport Shading* to *Solid*, and set its color to *Attribute*:

![The light in the vertices of the kart](images/kart/14-light-in-the-vertices.jpg)

The colors show the direction of the light. The floor and the inner side of the wheels get less daylight than the nose and the side boxes. The four values of each color:
[Vertex colors are daylight](MATERIALS.md#vertex-colors-are-daylight).

### The check

Click **Check Model**, and read the list. [What it finds](DETAILS.md#check-model)

The kart has one message: the distance between its wheels is 1.20 m, and that of the donor is 2.61 m. This is correct, because a kart is small. But the game must know it. See step 14.

If you change a mesh after this step, click the buttons of steps 11 and 12 again.

## 13. Export the two files

1. Click an object of the kart. Click **Export Model**, and write the name `gokart.model`.
2. Click the rim in the collection `My Kart Rims`. Click **Export Model** again, and write the same name, `gokart.model`, but in a different folder.
3. In 26Viewer, make a new add-on from the same donor.
4. Replace its two models with your files:

| Your file | Position in the add-on |
| --- | --- |
| the kart | `models/vehicles/gokart.model` |
| the rim | `models/vehicles/wheels/gokart.model` |

## 14. Change the data of the car

**The game does not read the positions of the wheels and of the driver from the model.** Without this step, they are at the positions of the donor, more than one meter from the kart.

Open the add-on in 26Viewer, and set *Edit Mode* to on. Change these fields, and save.

### The wheels

These are the numbers from `My Kart numbers`, in meters:

| Table | Field | Kart | Donor | Meaning |
| --- | --- | --- | --- | --- |
| `gokart handling.bin` | `wheelBase` | 1.1967 | 2.613 | the distance from the front axle to the rear axle |
| `gokart handling.bin` | `trackWidthFront` | 1.1057 | 1.666 | the distance from the left wheel to the right wheel |
| `gokart handling.bin` | `trackWidthRear` | 1.1503 | 1.666 | |
| `gokart handling.bin` | `radius` in `frontTyres` | 0.137 | 0.317 | the radius of the tire |
| `gokart handling.bin` | `radius` in `rearTyres` | 0.1399 | 0.317 | |
| `gokart.bin` | `wheelScaleFront` | 0.1468 | 0.507 | how much larger the rim is than in the rim file |
| `gokart.bin` | `wheelScaleRear` | 0.1492 | 0.507 | |
| `gokart.bin` | `wheelDepthFront` | 0.0184 | 0.107 | the distance from the center of the wheel out to the rim |
| `gokart.bin` | `wheelDepthRear` | 0.0614 | 0.113 | |

### The gears

A small tire turns faster and pushes harder. With the gears of the donor, the rear wheels of the kart spin, and the kart turns to one side. Thus change `finalRatio`
in `gokart handling.bin`:

`new finalRatio = finalRatio of the donor × radius of your tire ÷ radius of the tire of the donor`

For the kart: 3.15 × 0.14 ÷ 0.317 = **1.389**.

All other data, for example the weight and the balance, stays that of the donor: [How your car drives](https://github.com/C6G3/BlurAddOns/blob/main/docs/HANDLING.md).

### The driver

His feet were in front of the nose of the kart. Change these fields in `gokart.bin`:

| Field | Kart | Meaning |
| --- | --- | --- |
| `DriverOffset` | 0.4, -0.18, -0.15 | moves the driver: to the right, up, to the front |
| `SteeringWheelPosition` | -0.4, 0.62, 0.19 | where the hands are. **It starts at the driver, not at the car.** |
| `SteeringWheelRadius` | 0.16 | the radius of the steering wheel |
| `SteeringWheelTilt` | | how far the steering wheel leans to the front, in degrees. 0 is vertical. |

To calculate `SteeringWheelPosition`, [find the position](PARTS.md#find-a-position) of your steering wheel in the car, and subtract `DriverOffset`:

| | to the right | up | to the front |
| --- | --- | --- | --- |
| steering wheel of the kart | 0 | 0.44 | 0.04 |
| `DriverOffset` | 0.4 | -0.18 | -0.15 |
| `SteeringWheelPosition` | -0.4 | 0.62 | 0.19 |

You can find `DriverOffset` only with tests: change it, start a race, and look at the driver. If you change it, change `SteeringWheelPosition` by the same distance in the opposite direction.

### The hinges of the bumpers

The data of the Renault Mégane Trophy has no hinges for bumpers. Thus the nose and the hoop of the kart stay where they are after a crash. To let them hang loose, add these two items to the
list `constraints` in `gokart.bin`. [Parts that hang loose](DAMAGE.md#parts-that-hang-loose) explains each line:

```text
        VEH_RevoluteJointLimit {
            part = -> VEH_Part #61cf34dc
            position = Vec3 { vx = 0.5, vy = 0, vz = 0.76 }
            axis = Vec3 { vx = 0, vy = 0, vz = 1 }
            lowJointLimit = 2
            highJointLimit = 8
        }
        VEH_RevoluteJointLimit {
            part = -> VEH_Part #c0988278
            position = Vec3 { vx = -0.33, vy = 0.07, vz = -0.7 }
            axis = Vec3 { vx = 0, vy = 0, vz = -1 }
            lowJointLimit = 2
            highJointLimit = 8
        }
```

The kart is light and slow. Thus only a very hard crash makes them loose.

## 15. Set the camera behind the car

You can omit this step. The kart uses the camera of the donor.

This is the **chase camera**. **It is not in the 3D model, and it is not a bone.** It is four numbers in the data of the car. The add-on shows this camera in Blender, and
calculates the numbers for you.

1. In the **Blur** tab, open *Chase Camera*, and click *Add Chase Camera*. A camera is then behind your car, at the usual position of the game. The 3D view shows what it sees.
2. Move the camera: press **G** to move it, and **R**, **X** to tilt it. You can also write numbers into the panel.
3. If you moved the 3D view, click *Look Through It* to go back to the camera.
4. Click *Generate Camera Numbers*. The numbers are then in the clipboard, and also in the text `My Kart camera` in the *Text Editor* of Blender.
5. Open `gokart.bin` of your add-on in 26Viewer, and click *Edit Mode*. Press **Ctrl + F**, and write `AmaxChaseParam`.
6. Replace the four lines with your lines, and save.

The four numbers are *Distance*, *Height*, *Tilt* and *Field of View*: [what each number does, and the usual values](https://github.com/C6G3/BlurAdvancedCamera/blob/main/docs/MODDING.md#the-normal-camera-of-the-game).

- **The camera is always in the middle, and it looks straight to the front.** If you moved it to the side, *Generate Camera Numbers* moves it back to the middle and tells you.
- **The plugin [BlurAdvancedCamera](https://github.com/C6G3/BlurAdvancedCamera) starts from this camera.** Its far camera and its near camera have a multiple of the distance. Thus you set only
  this one camera.

## 16. Do a test in the game

![The kart in the game](images/kart/15-kart-in-the-game.jpg)

Blender cannot show all that the game does. Thus look at these items in a race:

| Look at | If it is incorrect |
| --- | --- |
| The position of the wheels, and the height of the car above the road | [The wheels](#the-wheels) |
| The wheels at high speed, from the side | [Step 11](#11-make-the-wheels) |
| The hands of the driver on the steering wheel | [The driver](#the-driver) |
| Each lamp: at night, when you brake, and in the reverse gear | [How lights work](MATERIALS.md#how-lights-work) |
| The glass from the front and from the side | [How glass works](MATERIALS.md#how-glass-works) |
| The car from 30 meters. All large items must be there. | The column *Distance* in [Names of the game](PARTS.md#names-of-the-game) |
| The car after a hard crash | [How damage works](DAMAGE.md#do-a-test) |
| The maximum speed, and how the car turns | [How your car drives](https://github.com/C6G3/BlurAddOns/blob/main/docs/HANDLING.md) in the guides of BlurAddOns |

We made two cars and this kart with these steps, and drove them in the game. We did not do this with each donor. Keep a copy of your files.
