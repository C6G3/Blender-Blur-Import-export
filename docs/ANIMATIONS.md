# Animations (`.cycle`)

The game lets the trucks, diggers, forklifts and pumps beside its tracks move by `.cycle` files. Such a file says where the parts of a
3D model are at every frame. This add-on puts them onto a model in Blender, and makes new ones.

A part is one of the empties that a model comes with. It is called as in the game, `e_door_left` say, and everything that hangs on
it moves along.

## Play one of the game's

1. Take a model and its animation out of the game with [26Viewer](https://github.com/C6G3/26Viewer). The oil pump, for example:
   `models/objects/usa_amboy/misc/oilderek_animated.model` and `animations/objects/usa_amboy/misc/oilderek_standard.cycle`.
2. *File ▸ Import ▸ Blur Model (.model)*
3. *File ▸ Import ▸ Blur Animation (.cycle)*
4. Press **Space**.

The scene gets the length and the speed of the animation. You can change its keyframes and export it again.

## Make your own

![A door that opens: the hinge is selected, and has two keyframes](images/door.png)

A door, step by step. Every other part goes the same way.

1. *File ▸ Import ▸ Blur Model (.model)*
2. **Say how fast it runs.** *Output Properties ▸ Frame Rate*: the game's own have 24, 30 or 60 frames per second.
3. **Give the part a hinge.** Most parts of a car have their zero point in the middle of the car, so turning one swings it around the
   whole car.
   - **Shift + right click** on the edge of the door where the hinge is: the 3D cursor goes there. (Its exact place can be typed into
     the sidebar, **N** ▸ *View ▸ 3D Cursor*.)
   - Click the door. Press **N**, click the **Blur** tab, and click *Add Hinge at 3D Cursor*. The hinge is selected.
4. **Shut:** go to frame 1 and press **I**, with the mouse over the 3D view. That is the first keyframe.
5. **Open:** go to frame 30, say. Turn the hinge with **R** **Z**, and press **I** again.
6. Set *End* in the timeline to the last frame, and look at it with **Space**.
7. *File ▸ Export ▸ Blur Animation (.cycle)*

A part that only slides needs no hinge: click its empty in the Outliner, press **I**, move it with **G** a few frames later, and press **I**
again.

## What to look out for

- **Keyframes belong on the empties**: on the hinge, or on the empty of the part. What a mesh does by itself isn't in the file, and
  neither are shape keys.
- **At the first frame, every part should be where the model has it.** The game puts it there when the animation begins. The export
  tells you when one isn't.
- **Soft starts and stops, constraints, drivers, objects of your own that parts hang on:** use what you like. The file gets the place of
  every part at every frame.
- **Only what moves is in the file.** One animation can move many parts, and it fits every model that has parts of these names.
- **The model stays as it is.** When you export it while an animation is on it, its parts are where they were.
- Sounds and light aren't in such a file.

## Where it goes

- In place of one of the game's: *Replace* in 26Viewer, under the same name.
- Into an add-on car, folder `animations`. With [BlurTriggers](https://github.com/C6G3/BlurTriggers), a click in the game plays it:
  `"clip": "door.cycle"` in the car's `BlurTriggers.json`.
  [This example](https://github.com/C6G3/BlurTriggers/blob/main/docs/MODDING.md#example-2-a-roof-that-opens) shows the full trigger.

## The file

Its layout is written down in [26Viewer's notes](https://github.com/C6G3/26Viewer/blob/main/docs/formats/blur.md). In Python, without
Blender:

```python
from blur import cycle

clip = cycle.read(open("door.cycle", "rb").read())
print(clip.rate, clip.last, [bone.name for bone in clip.bones])
```
