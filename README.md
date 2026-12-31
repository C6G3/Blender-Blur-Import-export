# Blur Model Tools for Blender

Cars, machines, props and people of **Blur** (Bizarre Creations, 2010, PC) in Blender: open a `.model` of the game, change it, let
its parts move, and write it all back as files of the game.

![The oil pump beside a track of the game, with its own animation, in Blender](docs/images/pump.gif)

## What it does

- **Models** (`.model`), in and out: every part in its place, with its materials, textures, levels of detail, shadow and what it
  collides with. What you see in Blender is what gets written. A model you haven't touched comes out byte for byte the same.
- **Animations** (`.cycle`), in and out: put one of the game's onto a model and play it, or let parts move yourself. Doors, roofs,
  lids, the arm of a machine. **[How to make an animation](docs/ANIMATIONS.md)**
- **The game's materials**: its effects in a list, each with its own textures and values. Give a part any that goes with the model, also one
  that the model didn't have. **[What each of them does](BLUR_MATERIALS.md)**
- **Your own car**: select a car of the game as the donor, and select your meshes. Four buttons add the missing parts, the wheels, the collision with the
  shadow, and the daylight. **[How to make one](docs/MY-CAR.md)**, and **[a full example with pictures](docs/GO-KART.md)**
- **New parts**, with names, pivots and collision of their own. **[How to make one](docs/PARTS.md)**
- **A check** that tells you what would go wrong before you export.

![A door that opens, in Blender](docs/images/door.png)

## Install

1. Download `blur_model_tools-….zip` from **[Releases](https://github.com/C6G3/Blender-Blur-Import-export/releases/latest)**. Don't
   unpack it.
2. Drag it into the window of Blender, and say *OK*. Or: *Edit ▸ Preferences ▸ Get Extensions ▸ ⌄ ▸ Install from Disk…*

An update goes the same way. You need Blender 5.0 or newer.

The game keeps its files in archives. [26Viewer](https://github.com/C6G3/26Viewer) takes them out (*Extract*) and puts changed ones back
(*Replace*).

## Where to find it

| In Blender | |
| --- | --- |
| **3D view ▸ N ▸ Blur** | everything in one place: import, check and export, your own car on a donor, parts, pivots, hinges, collision, effects |
| **File ▸ Import ▸ Blur Model (.model)** | a model, with its parts, materials and textures |
| **File ▸ Import ▸ Blur Animation (.cycle)** | an animation, onto the model that is there |
| **File ▸ Export ▸ Blur Model (.model)** | the model with your changes, as a new file |
| **File ▸ Export ▸ Blur Animation (.cycle)** | how the parts of the model move |
| **Material Properties ▸ Blur Material** | the effect of a material, its textures and its values |

The parts are the empties in the Outliner. They are called as in the game: `e_door_left`, `e_bonnet`, `e_wheel_frontleft`. The meshes
hang on them.

## Good to know

- [What an export writes, and what it doesn't yet](docs/DETAILS.md).
- Blender shows a model nearly as the game does, not exactly. The paint of a car is chosen in the game; its colour in Blender is only to
  look at.
- People come with their weights (vertex groups), but without a skeleton so far, so the animations of people can't be put on them.
- Export to a new file and keep the original. Look at the result in the game before you share it.
- Something is wrong? [Write it down here](https://github.com/C6G3/Blender-Blur-Import-export/issues).

What is known about the files comes from [26Viewer](https://github.com/C6G3/26Viewer). How the add-on is built and tried:
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## License

[MIT](LICENSE). Blur belongs to Activision. There are no files of the game in here.
