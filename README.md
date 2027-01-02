# Blur Model Tools for Blender

This add-on opens the 3D models of **Blur** (Bizarre Creations, 2010, PC) in Blender: cars, machines, objects and persons. You can change a model, make its parts move, and save it as a file of
the game.

![The oil pump beside a track of the game, with its own animation, in Blender](docs/images/pump.gif)

## Documents

| Document | What it tells you |
| --- | --- |
| [Make your own car](docs/GO-KART.md) | How you put your own car into Blur, step by step, with pictures. The example is a go-kart from a different game. |
| [Parts](docs/PARTS.md) | The names of all parts, and what the game does with each of them. Pivots, collision shapes, exhausts. |
| [Materials](docs/MATERIALS.md) | Which effect is correct for which surface. Paint, glass, lamps, flares, displays, textures, and a list of all effects. |
| [Damage](docs/DAMAGE.md) | What a crash does to a car, and what your car must have for it: bumpers that hang loose, panels that bend, glass that breaks. |
| [Animations](docs/ANIMATIONS.md) | How you make doors, roofs and machines move. |
| [What goes in and out](docs/DETAILS.md) | What the import reads, what the check finds, and what the export writes. |
| [How it is built](docs/DEVELOPMENT.md) | For programmers: the files of the add-on and its tests. |

## What it does

- **Models** (`.model`), import and export. You get each part at its position, with its materials, textures, levels of detail, shadow and collision shapes. The export writes what you see in
  Blender. A model that you do not change is the same file again, byte for byte.
- **Animations** (`.cycle`), import and export. Play an animation of the game, or make a new one: doors, roofs, lids, the arm of a machine.
- **The materials of the game.** You select an effect from a list. Each effect has its own textures and values. You can also use an effect that the model did not have before.
- **Your own car.** You make the meshes. The buttons add the missing parts, the wheels, the collision shapes, the shadow and the daylight.
- **New parts**, with their own names, pivots and collision shapes.
- **The chase camera.** You set the camera behind the car in Blender, and get its numbers for the game.
- **Lights in the cabin**, for the plugin [BlurAddOns](https://github.com/C6G3/BlurAddOns). The game does not have them. You put a light into the cabin in Blender, and get the lines for
  `BlurAddOns.json`.
- **A check** before the export. It tells you about errors in your model.

![A door that opens, in Blender](docs/images/door.png)

## Install

Blender 5.0 or newer is necessary.

1. Download `blur_model_tools-….zip` from **[Releases](https://github.com/C6G3/Blur-Model-Tools/releases/latest)**. Do not unzip it.
2. Drag the file into the window of Blender, and click **OK**. You can also click *Edit ▸ Preferences ▸ Get Extensions ▸ ⌄ ▸ Install from Disk…*.

Do the same steps to install a newer version.

The game keeps its files in archives. [26Viewer](https://github.com/C6G3/26Viewer) gets files out of them (*Extract*), and puts changed files into them (*Replace*).

## Where to find it

| In Blender | What is there |
| --- | --- |
| **3D view ▸ N ▸ Blur** | all functions in one tab: import, check and export, your own car on a donor, the chase camera, lights in the cabin, parts, pivots, hinges, collision, effects |
| **File ▸ Import ▸ Blur Model (.model)** | opens a model with its parts, materials and textures |
| **File ▸ Import ▸ Blur Animation (.cycle)** | puts an animation onto the model in the scene |
| **File ▸ Export ▸ Blur Model (.model)** | saves the model with your changes as a new file |
| **File ▸ Export ▸ Blur Animation (.cycle)** | saves how the parts of the model move |
| **Material Properties ▸ Blur Material** | the effect of a material, its textures and its values |

The parts are the empties in the Outliner. They have the names of the game, for example `e_door_left`, `e_bonnet` and `e_wheel_frontleft`. The meshes are below them.

## Good to know

- Blender shows a model almost as the game does, but not fully. The player selects the paint of a car in the game. Its color in Blender is only for you.
- Persons have their weights (vertex groups), but not their skeleton. Thus you cannot use the animations of persons.
- Export to a new file, and keep the file of the game. Look at the result in the game before you give it to other persons.
- If you find an error, [write to us](https://github.com/C6G3/Blur-Model-Tools/issues).

What we know about the files comes from [26Viewer](https://github.com/C6G3/26Viewer).

## License

[MIT](LICENSE). Blur belongs to Activision. This project does not contain files of the game.
