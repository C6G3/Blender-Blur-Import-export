# How damage works

This page tells you what a crash does to a car of Blur, and what your car must have for each effect.

![After a crash, the red front bumper of a test car hangs on its right end](images/hanging-bumper.jpg)

| After a crash, you see | Your car must have | Where this is |
| --- | --- | --- |
| dents and scratches in the paint | the effect `veh_Paint_…`, with the texture `paintdent` and a texture for the scratches | 3D model: [materials](MATERIALS.md) |
| cracks in the glass | the effect `veh_Glass_…`, on a part with the name `e_Window_…` | 3D model: [materials](MATERIALS.md#how-glass-works) |
| lamps that are broken, and that flicker | the effect `veh_Light_…`, with its four UV maps | 3D model: [materials](MATERIALS.md#how-lights-work) |
| a bonnet, a bumper or a front wing that bends | bend points, and an effect without the letter `c` | 3D model: [Panels that bend](#panels-that-bend) |
| a bumper, a lid or a door that hangs loose and swings | a collision shape **and** a hinge | 3D model and data of the car: [Parts that hang loose](#parts-that-hang-loose) |
| no number plate | the part `e_LicensePlate_Front` or `e_LicensePlate_Back`. It goes away at the first hit. | 3D model: [parts](PARTS.md) |
| smoke from the engine | nothing. The game does this for all cars. | |

**No part falls off the car fully.** The game has this function, but it is off. A loose part stays on its hinge.

## Parts that hang loose

A part can hang loose only if it has these **two items**. If one of them is missing, the part stays where it is.

| Item | Where it is | Who makes it |
| --- | --- | --- |
| a collision shape | in the 3D model | *Generate Collision* in the **Blur** tab. It does this for bumpers, bonnet, boot, doors, wings, mirrors and number plates, also if the donor does not have this part. |
| a hinge | in the data of the car: the list `constraints` in `<car>.bin` | You, with 26Viewer. A new add-on has the hinges of the car from which you made it. |

Thus it is not important if your donor has bumpers. But if it has none, its data has no hinge for them, and you must add the hinge.

**To add a hinge:**

1. Open your add-on in 26Viewer, and click *Edit Mode*.
2. Double-click `<car>.bin`. Press **Ctrl + F**, and write `constraints = [`.
3. Look at the numbers after `part`. The table below tells you to which part each number belongs.
4. If the number of your part is not there, copy a full item, from `VEH_RevoluteJointLimit {` to its `}`. Put the copy directly after a different item.
5. Change the values of the copy. Then save.

This is a hinge for a front bumper. It is at the right end of the bumper:

```text
        VEH_RevoluteJointLimit {
            part = -> VEH_Part #61cf34dc
            position = Vec3 { vx = 0.76, vy = 0.16, vz = 1.86 }
            axis = Vec3 { vx = 0, vy = 0, vz = 1 }
            lowJointLimit = 2
            highJointLimit = 6
        }
```

| Line | What it does |
| --- | --- |
| `part` | The number of the part. |
| `position` | A point on the hinge, in meters from the center of the car. `vx` is X in Blender (right), `vy` is **Z** in Blender (up), and `vz` is **Y** in Blender (forward). [How to find a position](PARTS.md#find-a-position) |
| `axis` | The direction of the line around which the part turns: right, up, forward. With a minus sign, the part turns in the opposite direction. |
| `lowJointLimit` | The smallest angle of the loose part, in degrees. |
| `highJointLimit` | The largest angle of the loose part, in degrees. The part swings between these two angles. |

These are the numbers of the parts, and the usual values in the cars of the game:

| Part | `part` | `position` | `axis` | Angles |
| --- | --- | --- | --- | --- |
| `e_bumper_front` | `#61cf34dc` | its right end | `0, 0, 1` | 2 to 6 |
| | | its left end | `0, 0, -1` | 2 to 6 |
| | | the middle of its upper edge | `-1, 0, 0` | 2 to 10 |
| `e_bumper_back` | `#c0988278` | its left end | `0, 0, -1` | 2 to 7 |
| | | its right end | `0, 0, 1` | 2 to 7 |
| | | the middle of its upper edge | `1, 0, 0` | 2 to 8 |
| `e_bonnet` | `#46a15fc0` | the middle of its rear edge | `-1, 0, 0` | 2 to 20 |
| | | the middle of its front edge | `1, 0, 0` | 2 to 20 |
| `e_boot` | `#6118aa5e` | the middle of its front edge | `1, 0, 0` | 2 to 12 |
| `e_door_left` | `#d769ea63` | its front edge | `-0.2, 0.8, 0` | 0.5 to 2.5 |
| `e_door_right` | `#06057ef8` | its front edge | `-0.2, -0.8, 0` | 0.5 to 2.5 |
| `e_wing_left` | `#f459fbe4` | its rear edge | `0, 1, 0` | 2 to 5 |
| `e_wing_right` | `#14d887c4` | its rear edge | `0, -1, 0` | 2 to 5 |

Most cars of the game have a hinge for the bonnet, the boot, the two bumpers and the doors. Only a few cars have one for the front wings.

**The hit must be hard.** A small car that is light and slow, for example a go-kart, possibly does not make a sufficiently hard hit.

## Panels that bend

The bonnet, the boot, the bumpers and the front wings can bend. Each panel has three **bend points** in the 3D model, for example `m_Bonnet_Bone0Z`, `m_Bonnet_Bone1Z` and `m_Bonnet_Bone2Z`.
A crash moves these points, and the panel follows them.

- **The bend points come from the donor.** *Add Missing Essential Empties* copies them, and moves them to your panels. If the donor has no bend points for a panel, this panel does not
  bend. It only gets dents and scratches.
- **The effect must have no letter `c`**, for example `veh_Paint_a_b`. See [Select the effect for a surface](MATERIALS.md#select-the-effect-for-a-surface).
- All small pieces on the panel must have such an effect also. If not, they stay in the air when the panel bends.
- The doors and the body do not bend.

## Do a test

1. Start a race with your car, and drive into a wall or into a different car at high speed.
2. Look at the car from all sides.
3. Use the table.

| What you see | Cause | What you do |
| --- | --- | --- |
| A bumper does not hang loose. | There is no hinge, or no collision shape. | Look at the two items in [Parts that hang loose](#parts-that-hang-loose). Click *Check Model* to see if a collision shape is missing. |
| | The hit was not sufficiently hard. | Do the test again with a higher speed. |
| The loose part goes into the car, or up. | The sign of `axis` is incorrect. | Change `1` to `-1`, or `-1` to `1`. |
| The loose part is far from the car. | `position` is incorrect. | Find the position again. Make sure that up and forward are not in the opposite sequence. |
| A piece stays in the air when its panel bends. | Its effect has the letter `c`. | Select the same letters as for the panel. |
| A piece of the body moves together with the bumper. | It is below the empty of the bumper. | Put it below `e_exterior`. |
