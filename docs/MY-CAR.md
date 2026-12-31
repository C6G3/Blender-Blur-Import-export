# Make your own car on a donor

This page tells you how to put your own car into Blur with this add-on, and what each button does. For a full example with pictures, see
[a go-kart from a different game](GO-KART.md).

## How it works

A car of Blur is one `.model` file. This file contains more than the meshes:

| In the file | What the game does with it |
| --- | --- |
| meshes and materials | It shows them. |
| a list of parts, each with a parent | It opens doors, turns wheels, sets lamps to on, and lets bumpers fall off. |
| collision shapes | It calculates crashes with them. It does not use the meshes for this. |
| daylight in the vertices | It makes the cabin and the area below the car darker. |
| a shadow | It puts it on the road. |

To make all of this without help is much work. Thus the add-on uses a **donor**: a car of the game that you import. Your car starts from the file of the donor.

- **You make** the meshes, the materials and the parents.
- **The add-on makes** the missing parts, the wheels, the collision shapes, the shadow and the daylight. It compares your car with the donor to do this.
- **The export** takes the file of the donor, removes its meshes, and writes your car into it. The donor in your scene and its file do not change.

![The Blur tab with a donor and a go-kart](images/kart/12-check-model.jpg)

## What you make

- **Meshes**, each with a material that has a Blur effect. [Which effect does what](../BLUR_MATERIALS.md)
- **Empties** with the names of the parts, for example `e_door_left`. An empty is an object without a mesh. In Blender, click *Add ▸ Empty*.
- **Parents.** Put each mesh below its empty: click the mesh, hold **Shift**, click the empty, and press **Ctrl + P**. Then click *Object (Keep
  Transform)*.

The parent tells the game what moves together. A mesh below `e_door_left` opens with the door, and falls off with the door.

These are the usual parts and their parents:

| Part | Parent |
| --- | --- |
| `e_bonnet`, `e_boot`, `e_bumper_front`, `e_bumper_back`, `e_door_left`, `e_door_right`, `e_window_front`, lamps | `e_exterior` |
| `e_mirror_left` | `e_door_left` |
| `e_licenseplate_front` | `e_bumper_front` |
| `e_SteeringWheel`, meshes of the cabin | `e_interior` |
| `e_wheel_frontleft` and the other three wheels | `e_wheels` |
| `e_Tyre_FrontLeft`, `e_AlloyRim_FrontLeft`, `e_BrakeDisc_FrontLeft`, `e_BrakeCaliper_FrontLeft` | `e_wheel_frontleft` |

[What the other names do](PARTS.md#what-a-name-does)

## Step by step

1. Click *File ▸ Import ▸ Blur Model (.model)*, and select the donor. Use a car with almost the same shape as your car.
2. Put all objects of your car in one collection. In the Outliner, right-click and click *New Collection* to make one.
3. Press **N** in the 3D view, and click the **Blur** tab.
4. At *Donor*, select the collection of the donor. At *My Car*, select your collection.
5. Click *Add Missing Essential Empties*.
6. Click *Make Wheels…*, and select the rim file of the donor.
7. Click *Generate Collision*.
8. Click *Bake Light*.
9. Click *Check Model*, and read the list.
10. Click *Export Model*. Then export the collection with the rims also.
11. Write the numbers of the wheels into the data of the car. [Why](#the-numbers-of-the-wheels)

You can do steps 5 to 10 again when you want.

Before you select a donor, look at its parts. A bumper of your car can fall off only if the donor has this bumper.

The position and the horizontal direction of your car in the scene are not important. The add-on finds the correct position from your four tires.

## Add Missing Essential Empties

This button adds only the parts that almost all cars of the game have, and that your car does not have. Each new empty gets the name, the parent
and the pivot of the donor. Your empties stay.

It also does this work:

- It connects each of your empties to the part with the same name. Capital letters are not important.
- It puts the pivot of each wheel in the middle of your tire.
- It gives a parent to each object that has no parent. A part gets the parent that it has in the donor. A mesh goes below `e_exterior`.
- If a mesh has the name of a part but there is no empty for it, the add-on makes the empty. This is also correct for lamps that the donor does not have, for example
  `e_RearAndBrakeLight_Left`.
- It puts the textures that all cars share, for example the cracks in glass, into empty texture fields. It does this only if the texture is in the scene.
- It adds the bend points, for example `m_Bonnet_Bone1Z`. They tell the game how a panel bends in a crash. The add-on moves them to your panels.

You can also copy parts from the donor into your collection, for example the wheels. The export keeps them as they are.

## Generate Collision

This button makes the collision shapes. The game uses these simple shapes, not the meshes, to calculate a crash.

![The shapes around a go-kart](images/kart/09-collision.jpg)

- Each part that is solid in the donor gets a shape around your mesh.
- The full car gets three shapes. The game uses them for the road, for other cars and for objects near the road.
- The car gets a new shadow.

The message shows the largest distance between a shape and your car. A small distance is usual, because these shapes are always convex. If your car does not have a
part of the donor, the message shows its name.

If you change your meshes, click the button again. *Check Model* tells you when this is necessary.

## Make Wheels

A wheel of Blur is in **two files**:

| File | What it contains |
| --- | --- |
| the model of the car | the tire, the brake, and the ring in the tire: `e_Tyre_…`, `e_BrakeDisc_…`, `e_AlloyRim_…` |
| `models/vehicles/wheels/<car>.model` | the rim that you see from the side: the spokes, the lip and the cap. One rim is for all four wheels. |

The second file also has a flat picture of a rim that turns. The game shows it at high speed, in the position of the spokes.

If the spokes stay in the model of the car, each wheel has two rims in the game: yours and that of the donor.

**Before you click the button:**

1. Put a tire on each of the four wheels: `e_Tyre_FrontLeft`, `e_Tyre_FrontRight`, `e_Tyre_BackLeft` and `e_Tyre_BackRight`.
2. Put a full rim on each of the four wheels: `e_AlloyRim_FrontLeft`, `e_AlloyRim_FrontRight`, `e_AlloyRim_BackLeft` and `e_AlloyRim_BackRight`.
3. Extract the rim file of the donor with 26Viewer. It is in `models/vehicles/wheels`, and it has the name of the donor.

![The tires keep their rings, and the new rim is beside the kart](images/kart/10-make-wheels.jpg)

**What the button does:**

- It divides each rim. The ring in the tire stays in your car.
- It makes a new collection, `<your collection> Rims`, from the front right rim. This rim has the dimensions, the position and the direction that the game uses.
- It puts this rim beside your car. **It can be larger than your car. This is correct:** the data of the car makes it small again.
- It makes three simpler rims for larger distances.
- It writes the numbers of the wheels into a text. [See below](#the-numbers-of-the-wheels)

To export the rims, click an object in the new collection, and click *Export Model*. Give the file the name of your car, and put it into `models/vehicles/wheels`.

The button keeps your full rims. If you click it again, it starts from these. If you want to change a rim, change it before you click the button.

The flat picture for high speed stays that of the donor. Its dimensions agree with your rim. To change it, replace its texture.

### The numbers of the wheels

**The game does not read the positions of the wheels from the model.** They are in the data of the car. If you do not change these numbers, your wheels are at
the positions of the donor.

*Make Wheels* writes your numbers into a text. To read it, open the *Text Editor* of Blender, and select `<your collection> numbers`. Write the numbers into the
tables of your car with 26Viewer:

| Field | Table | Meaning |
| --- | --- | --- |
| `wheelBase` | `<car> handling.bin` | the distance from the front axle to the rear axle |
| `trackWidthFront`, `trackWidthRear` | `<car> handling.bin` | the distance from the left wheel to the right wheel |
| `radius` in `frontTyres` and `rearTyres` | `<car> handling.bin` | the radius of the tire |
| `wheelScaleFront`, `wheelScaleRear` | `<car>.bin` | the radius of the rim. In the rim file, the radius of all rims is the same. |
| `wheelDepthFront`, `wheelDepthRear` | `<car>.bin` | the distance from the center of the wheel out to the rim |

All dimensions are in meters.

**If your tire is smaller or larger than that of the donor, change the gears also.** A small tire pushes harder. The wheels then spin, and the car turns to one side.
The field is `finalRatio` in `<car> handling.bin`:

`new finalRatio = finalRatio of the donor × radius of your tire ÷ radius of the tire of the donor`

### The position of the driver

The driver is also at the position of the donor. For a car with a different cabin, change these fields in `<car>.bin`:

| Field | Meaning |
| --- | --- |
| `DriverOffset` | moves the driver: `vx` is to the right, `vy` is up, `vz` is to the front |
| `SteeringWheelPosition` | where the hands hold the steering wheel. **It starts at the driver, not at the car.** |
| `SteeringWheelRadius` | the radius of the steering wheel |

To calculate `SteeringWheelPosition`, take the position of your steering wheel in the car, and subtract `DriverOffset`. If you move the driver by 0.1 m, also change
`SteeringWheelPosition` by 0.1 m in the opposite direction. The hands then stay on the steering wheel.

## Bake Light

Blur does not calculate how much daylight comes into a cabin or below a car. This data is in the **vertex colors** of each mesh. Without it, your car looks flat.

![The light in the vertices of a go-kart](images/kart/14-light-in-the-vertices.jpg)

In this picture, the colors show the light. The floor gets less daylight than the seat and the nose.

This button calculates the light for all your meshes, or only for the meshes that you select. For each point of a mesh, it looks in many directions and finds how much of the
sky is free. It replaces the attribute `Color`. The other
color attributes of a mesh stay, and the game does not use them.

Do this step last. If you change the shape of the car, click the button again. *Check Model* tells you when this is necessary.

If a mesh has no light data, the export writes a moderate value.

[What the four values mean](../BLUR_MATERIALS.md#vertex-colors-are-daylight)

## Check Model

For a car on a donor, the list also shows:

- a mesh that is far from its part, and the part that it touches. An example is a door mesh below the bonnet.
- a part with a different parent than in the donor. This is not always an error.
- two empties for the same part.
- a wheel without a tire.
- a rim that has its spokes in the model of the car. Click *Make Wheels…*.
- a mesh without light data, or with light data that is older than its shape. Click *Bake Light*.
- a mesh with the name of a part, when there is no such part.
- a car with a wheelbase that is different from that of the donor. The data of the car then needs [your numbers](#the-numbers-of-the-wheels).

Click the arrow at the right of a line to select the object.

## What stays from the donor

- The weight and the balance of the car.
- The positions of the wheels and of the driver, until you change the data of the car.
- The angles at which doors and lids open are not in the `.model` file. They are in the data of the car in the game.
- Lamps that your car does not have get the name `unused_…`. Without this, a lamp without a mesh stays on.

We made two cars and a go-kart with these buttons, and drove them in the game. The collisions, the broken glass, the lamps, the wheels and the shadow operated
correctly. We did not do this with each donor. Keep a copy of your files, and try your car in the game.
