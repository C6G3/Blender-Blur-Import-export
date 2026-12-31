"""Writes BLUR_MATERIALS.md: every Blur material (effect), what it's for and where the game uses it.

    python tools/make_materials_doc.py

Hand-written explanations (families, name letters, inputs) are below; the per-effect
facts (counts, kinds of model, part names, textures, usual values) come from
presets/effects.json (tools/scan_effects.py, from every model in the game).
"""

import json
import os

ROOT = os.path.join(os.path.dirname(__file__), "..")

INTRO = """# Blur materials

Every part of a Blur model is drawn with an **effect** (a compiled shader, `veh_Paint_a_b_c.fx`,
`default_NB_NL_NV.fx`…) and a set of **inputs** for it: textures and numbers. In Blender a Blur
material is one node group per effect (*Material Properties ▸ Blur Material ▸ Choose Blur
Effect…*) with a socket per input; this page explains them all.

Everything here comes from the game's own files: the effect and input names, which parts use
which effect, the usual values and textures (scanned from all 1,744 models by
`tools/scan_effects.py`), and the meaning of the name letters (from the compiled shaders: each
letter removes the same inputs and vertex data in every family). Descriptions of what an effect
*looks like* are inferred from where the game uses it.

- [How an effect name is built](#how-an-effect-name-is-built)
- [Inputs](#inputs)
- [Which effect goes where](#which-effect-goes-where)
- [How lights work](#how-lights-work)
- [How flares work](#how-flares-work)
- [How dials and screens work](#how-dials-and-screens-work)
- [How damage works](#how-damage-works)
- [Vertex colors are daylight](#vertex-colors-are-daylight)
- [Vehicle effects](#vehicle-effects)
- [World and prop effects](#world-and-prop-effects)
- [Character effects](#character-effects)
- [Power-ups and special effects](#power-ups-and-special-effects)
- [Every effect](#every-effect)

## How an effect name is built

`family_letters.fx`. The family is the kind of surface; each letter **switches a feature off**,
so `veh_Default_b_c_f_h` is the Default car shader without bump map (b), damage control
points (c), scratches (f) and damage offsets (h). The game ships the shader for every
combination; models use the ones in [Every effect](#every-effect).

**Vehicle letters** (`veh_…`; checked against every compiled vehicle shader and every car part):

| Letter | Switches off | Input / vertex data it removes |
|---|---|---|
| `a` | the part's colour texture | `g_MeshTexture` (the part gets a plain colour) |
| `b` | the bump (normal) map | `g_BumpTexture` |
| `c` | damage control points: the part doesn't follow the car's control points (whole sections bending, see [How damage works](#how-damage-works)) | vertex texture coordinates 4 (two control point numbers and a blend weight) |
| `d` | (glass) the dent / crack normal map | `g_DentTexture` |
| `f` | scratches | `g_ScratchTexture` |
| `g` | (neon) the damaged texture | `g_DamageTexture` |
| `h` | damage offsets: the part doesn't crumple | vertex texture coordinates 2 and 3 (position / normal offsets) |
| `ln` | (only in the shader files, no model uses it) | — |

Wheels (`veh_Alloy`) and shadow hulls never carry damage data.

**World and character tags** (`default_…`, `HighVis_…`; checked against every model's inputs and
vertex data):

| Tag | Means | Effect on inputs / vertices |
|---|---|---|
| `NB` | no bump | no `g_tNormal` normal map |
| `NM` | no material map | no `g_tMaterial` |
| `NV` | no vertex colour | the vertices have no colour |
| `NL` | no lightmap | lit by the game's light probes instead of a baked `g_tLightmap` (only `default_NB_NV`, an older barrier, has one) |
| `skin` | skinned | vertices carry 4 bone numbers and weights; `g_mPalette` lists the bones |

## Inputs

**Textures** (an Image Texture node per slot in Blender; the game may share one texture between
many slots):

| Input | What it is |
|---|---|
| `g_MeshTexture` | Car part colour texture (badges, interior, grilles, lights, tyres…); its alpha is the transparency on Alpha / Glass parts |
| `g_BumpTexture` | Car normal map (`*_nrm`, `bump`) |
| `g_DentTexture` | Damage normal map faded in as the part is hit: `paintdent` on paint, `smashedglass_nrm` (cracks) on glass. All cars share these two; the add-on puts them into empty slots if they are in the scene |
| `g_ScratchTexture` | Scratch mask: where damage scrapes the paint off to the undercoat / scuff colour; `smashedglass` (the shattered pattern) on glass. `DefaultColour` = no scratches |
| `g_DamageTexture` | Neon: the texture shown once the part is damaged |
| `g_sOffTexture`, `g_sOnTexture` | Lights: the lamp unlit and lit — usually one texture holding both, see [How lights work](#how-lights-work) |
| `g_sOffTextureDamage`, `g_sOnTextureDamage` | the same once the lamp is smashed |
| `g_tAlbedo` | World / character colour texture (`*_diff`, `*_skin`) |
| `g_tMaterial` | Material map (`*_ipr0`): shine / reflection mask; `DefaultColour` = plain |
| `g_tNormal` | World normal map |
| `g_tNeon` | Glow texture (neon signs, traffic lights) |
| `g_tLightmap` | Baked lighting (second UV set) |
| `g_tTexture`, `g_2L_tTexture` | Power-up / effect texture, and its second layer |
| `g_tUVDistortTexture`, `g_2L_tUVDistortTexture` | Pattern that warps the effect texture's UVs |
| `g_tBlendNormal` | Water: second normal map blended over the first |
| `g_tColour` | Light flare sprite |

**Numbers** (sockets in the node group; a 4- or 8-value input shows as `name 0`, `name 1`…):

| Input | Meaning |
|---|---|
| `g_vMtlParameters` | Car material: 0 reflectivity facing you, 1 reflectivity at grazing angles (the "fresnel" edge), 2 bump strength, 3 dent strength. 4, 5 and 6 are the colour (red, green, blue) of a part without a colour texture, 0 to 1; on lights 4 is 1. 7 is unused. Names from the compiled shaders' parameter table |
| `g_MattParams` | Matt / alloy: 0 specular, 3 shininess |
| `g_fReflectorIntensity`, `g_fEmissiveIntensity` | High-visibility reflectors: how bright they catch headlights, and their own glow |
| `g_fNeonRange`, `g_fNeonNearIntensity`, `g_fNeonFarIntensity`, `g_fTint` | High-vis barriers' glow and its fade with distance |
| `g_vAnimatedNeonColour`, `g_fAnimatedNeonY`, `g_fScrollSpeedX/Y` | Animated neon: colour and how the glow texture scrolls |
| `g_vColour`, `g_vColourFresnel`, `g_vFresnelPower` | Effect colour, colour at the edges, and how sharp the edge is |
| `g_vScrollTextureX/Y`, `g_vSpeedScrollTextureX/Y` | Effect texture offset and scroll speed (per layer: `g_2L_…`) |
| `gUvDistort`, `gUvScrollDistortScale`, `gUvScrollDistortOffsetX/Y` | UV distortion strength, scale and offset |
| `g_pRefractionIntensity`, `g_vRefractColour`, `g_vRefractColourFresnel` | Refraction strength and tint |
| `g_vLightFlareColour`, `g_fLightFlareIntensity`, `g_fLightFlareSize` | Flare colour, brightness and size |
| `g_fFrequency`, `g_fThresholdOn`, `g_fThresholdOff` | Flashing flares: blink rate and on/off points |
| `g_vWaterColour`, `g_fWaterSpecularIntensity`, `g_fWaterRefractAmount`, `g_fWaterExtinctionScale`, `g_vNormalScale0/1`, `g_vNormalVelocity0/1`, `g_fRippleIntensity` | Water look and wave movement |
| `g_fScrollX/Y`, `g_fScrollSpeedX/Y` | Scrolling textures (tides, sprays) |

**Data inputs** are filled in by the game while it runs and have no socket: the lighting around
the car (`g_LocalSpaceSHNode`, `VehicleSHNode`), damage (`g_vCodeDamageScale` on most parts),
bones (`g_mPalette`) and animation (`g_fAnimatedNeonX`).

**Passes.** Most car effects draw in three passes: the main one (the inputs above), an
empty one, and a lighting pass with the data inputs. Blender shows the main pass; the
exporter keeps the others as they are.

## Which effect goes where

Effects of one kind can take each other's place; the add-on adds one that the model lacks (`presets/recipes.json`, from all
1,744 models: each effect is stored in exactly one way).

| Kind | Effects | Why no other |
|---|---|---|
| cars and rims | all `veh_…` | they read the light around the car and its damage, which only cars have |
| props, scenery, power-ups | `default_…` without `skin`, `HighVis…`, `MeshEffect…`, `AnimatedNeon…`, `Scroll…`, `Water…`, `Puddle…`, `Ocean…` | one mesh, one pass |
| light flares | `LightFlare`, `SoftLightFlare`, `FlashingLightFlare`, `CarLightFlare` | all four corners lie on one spot, the shader spreads them |
| people | `default_skin_NB_NL_NM_NV`, `ScrollFade_skin_NL` | their corners follow bones |

What the game itself puts into a slot that has no picture (`DefaultColour`): white for `g_tAlbedo`, `g_tLightmap` and
`g_ScratchTexture`, black (nothing) for `g_tMaterial`, `g_tNeon` and `g_2L_tTexture`, a flat normal map for `g_tNormal`.

## How lights work

Read from the compiled `veh_Light_c_h` shader and the game's lamp parts.

- **One texture holds every lamp several times**, like a sprite sheet: **off**, **on** (glowing)
  and **smashed**. On the Viper (`dodge_viper_lights`) the copies sit side by side (headlights,
  fog lights, indicators) or one above the other (rear lights). All four texture slots
  usually point at this one texture.
- **Each vertex carries four positions in it:**

  | Vertex data | Picture | UV map in Blender |
  |---|---|---|
  | UV, first pair | off | `UVMap` |
  | UV, second pair | on | `UV On / Dents` |
  | UV 2, first pair | smashed, off | `UVMap.001` |
  | UV 2, second pair | smashed, on | `UV Smashed On` |

- **Nothing slides at run time.** The shader reads the off and the on picture together and
  mixes them: colour = off + (on − off) × amount, where amount = the on picture's alpha × a
  number the game sets for each lamp as it draws it (`g_vRenderColour`, 4th value): 0 off,
  1 fully on, in between dimmer. The on picture's alpha marks what glows.
- The smashed pair is mixed the same way; the game then fades from intact to smashed with
  `g_vDamageSettings`.
- A lit lamp ignores the scene's lighting (it shows at full brightness); an unlit one is
  shaded like any other part.
- **Which lamp lights up is decided by its element's name.** Keep the names when you edit; a new
  lamp needs one of them and the `veh_Light` effect. The game switches all lamps with the same
  word at the same time (read from Blur.exe):

  | Name | It is on |
  |---|---|
  | `e_HeadLight_…` | with the low beam |
  | `e_FogLight_…` | with the high beam |
  | `e_RearLight_…` | with the tail lights |
  | `e_BrakeLight_…` | when the driver brakes |
  | `e_RearAndBrakeLight_…` | with the tail lights, and two times as bright when the driver brakes |
  | `e_ReverseLight_…` | in the reverse gear |
  | `e_RunningLight_…`, `e_SignalLight_…` | never: the game does not switch these |

  The plugin [BlurAddOns](https://github.com/C6G3/BlurAddOns) lets `e_SignalLight_…` blink as indicators. It also finds lamps with a number, for example `e_HeadLight_Left_1`:
  [Indicators, lights, horn and siren](https://github.com/C6G3/BlurAddOns/blob/main/docs/LIGHTS-AND-SIREN.md).

- In Blender, move a lamp's `UV On / Dents` together with its `UVMap`, or the glow lands in
  the wrong place.

## How flares work

A **flare** is the glow that you see around a lamp that is on. The lamp and its flare are two different things:

| | The lamp | The flare |
|---|---|---|
| What it is | a part of the model | data about the car |
| Where it is | in the `.model` file | in the data tables (`.bin`) |
| What you change | the mesh, the UV maps and the texture, in Blender | numbers, in [26Viewer](https://github.com/C6G3/26Viewer) |

Blender does not show flares, and the export does not write them. The name of the part connects the two.

**Each car has a table with one flare for each type of lamp** (`VEH_LightFlares`). These are the flares in the 81 cars of
the game:

| Line in the table | Lamp | Flare in the game's cars |
|---|---|---|
| `headLight` | `e_HeadLight_…` in a race | `Headlight_New` (75 cars), `Headlight_BehindGlass` (6) |
| `showRoomHeadLight` | `e_HeadLight_…` in the showroom | `Headlight` |
| `rearLight` | tail lights | `Rearlight_Base` |
| `brakeLight` | brake lights | `Rearlight_Braking_03` |
| `centreBrakeLight` | the brake light in the center | `Rearlight_Braking_03` (72), `Rearlight_Braking` (1), none (8) |
| `fogLight`, `reverseLight`, `plateLight`, `dashBoardLight` | the other lamps | none |

**A flare has layers** (`Light_Object`, the list `instances`). The game draws them on top of each other: a soft glow, a long
thin line, small spots. A headlight has seven layers, a tail light has two. Each layer has these fields:

| Field | What it does |
|---|---|
| `effect` | the look of the layer: its texture, and how it becomes weaker with the angle and the distance |
| `size` | the width and the height |
| `intensity` | the brightness |
| `textureId` | the number of the picture, when the texture has more than one (`flares_red_01` has three, from 0 to 2) |

**To change the flares of an add-on car:**

1. Open the add-on in 26Viewer.
2. Turn on *Edit Mode* (**Ctrl + M**).
3. Open the table `<name of the car> flares.bin`.
4. Change `size` and `intensity` of a layer. Then save.
5. Start the game, and look at the car from the front and from the rear.

Good to know:

- **More lamps mean more flares.** Four lamps near each other with the flare `Headlight_New` make a much brighter glow than
  one. Make `size` and `intensity` smaller for such a car.
- A flare can have a different color than its lamp. Look at both when you change the color of a lamp.
- **The `LightFlare` effects in this list are something else.** They are materials for props, such as the lamps of an
  emergency vehicle. You can use them in Blender: [Every effect](#every-effect).

## How dials and screens work

Read from the compiled `veh_Neon` shader and the game's own cars, and tried in the game.

- **The dials in the cabin are drawn with `veh_Neon_c_g_h`**, the effect of the licence plates.
  A screen needs no other material.
- **The picture says how much each spot glows.** Where the alpha of `g_MeshTexture` is 1 it glows
  whatever light there is, where it is 0 it is shaded like any other part. What glows comes out
  about 1.5 times as bright as in the picture.
- **`g_vMtlParameters` 0 and 1 are the mirror**, facing you and at a flat angle. The usual 0.194
  and 1 suit a licence plate. For a display take 0 and 0.
- **The game sets the brightness only for lamps and licence plates** (`g_vRenderColour`, 4th
  value, the number that switches the lamps). Dials in `e_interior` get what the lamp drawn
  before them had, so they can go dark for a moment while other cars are near.
- **Live dials need a plugin.** [BlurCef](https://github.com/C6G3/BlurCEF) shows a web page in
  place of such a picture, and keeps it lit. It replaces the whole picture. So give all dials
  and displays of a car one of their own, with a name that no other car uses. The game's cars
  often have window prints and stickers on the same one.

## How damage works

Read from the compiled car shaders (`veh_Paint_a_b_c`, `veh_Default_b_f`…). The game bends a
car as it draws it, in the vertex shader; the model holds what each vertex needs:

1. **Control points** (vertex data *damage control points*; letter `c` removes it). The game
   moves 18 points around the car (`g_vControlPoints`). Each vertex names two of them and a
   blend weight (3rd byte ÷ 254) and moves by that blend of the two points' movement, so
   whole sections bend together. On the Viper the front bumper follows points 0–2 and the
   bonnet 6–8.
2. **How hard each spot was hit.** A top-down damage map of the car
   (`DamageInfoTextureSampler`, looked up at the vertex's place across the car) holds the
   amount.
3. **Crumple offsets** (vertex data *damage offsets*; letter `h` removes them): where the
   vertex goes, and how its normal turns, when its spot is fully damaged. The vertex moves
   that far times the amount from step 2 — the model's own pre-made crashed shape.
4. **Dents.** A 3D damage volume (`DamageVolumeTextureSampler3d`) pushes the vertex further,
   scaled by `g_vCodeDamageScale`. Parts without crumple offsets get this too (lamps, for
   example).
5. **Surface.** Paint and glass fade in the dent normal map (`g_DentTexture`, placed by the
   second pair of UV — `UV On / Dents` in Blender) and the scratch mask (`g_ScratchTexture`)
   as their spot gets damaged; lamps switch to their smashed picture; neon parts to
   `g_DamageTexture`.

The Blender add-on keeps each vertex's control points and crumple offsets from the original
model; they can't be edited in Blender yet.

## Vertex colors are daylight

On a car, the vertex color is not a color. It tells the game how much daylight comes to this point of the car, and from which side. The game does not calculate
this. We measured these values on the cars of the game:

| Channel | Meaning | Value |
|---|---|---|
| red | the direction of the light, to the rear or to the front | 0.5 is neutral. A larger value is more to the front. |
| green | the direction of the light, up or down | 0.5 is neutral. A smaller value is more from above. |
| blue | how much of the sky the point sees | 0 is fully dark, and 0.42 is a surface in the open |
| alpha | the direction of the light, left or right | 0.5 is neutral. A larger value is more from the left. |

Click *Bake Light* in the **Blur** tab to calculate them: [Bake Light](docs/MY-CAR.md#bake-light). Do not keep the vertex colors of a different game. They have a
different meaning, and the car then has incorrect light.
"""

FAMILIES = [
    ("Vehicle effects", [
        ("veh_Paint", "Body paint. **No colour texture**: Blur paints it with the colour (or livery) chosen for the "
                      "car, so in Blender the viewport colour is only a preview. Dents and scratches show damage."),
        ("veh_Default", "Everything textured on a car that isn't paint: interior, dashboard, engine bay, grilles, "
                        "badges, brake discs and calipers, mirrors, wipers."),
        ("veh_Matt", "Matt surfaces, above all tyres (`tyrewall`, `tyretred` + normal maps); also trim."),
        ("veh_Alloy", "Wheel rims (and some metal trim): shiny metal, no damage data."),
        ("veh_Glass", "Windows and lamp covers. The colour texture's alpha gives tint and opaque areas; on "
                      "damage the crack normal map and shattered pattern appear."),
        ("veh_Light", "Head, tail, brake, reverse and indicator lamps: one texture holds each lamp off, on and "
                      "smashed, and the game cross-fades between them (see [How lights work](#how-lights-work))."),
        ("veh_Neon", "Parts that glow by themselves: licence plates (`cali_…`, `uk_…` plate textures), and the dials "
                     "and screens in the cabin (see [How dials and screens work](#how-dials-and-screens-work))."),
        ("veh_Alpha", "Transparent or cut-out details: decals, stickers, mesh grilles."),
        ("veh_Shadow", "The shadow hull: a simple closed mesh (positions only) the game draws the car's shadow "
                       "with. Imported into the hidden *Shadow* collection."),
    ]),
    ("World and prop effects", [
        ("default", "Props and buildings: colour texture, usually a material map, sometimes a normal map. "
                    "`default_NB_NL_NV` and `default_NB_NL_NM_NV` cover most props."),
        ("HighVis", "High-visibility signs and barriers: reflectors that light up in headlights."),
        ("HighVisBarrier", "Construction barriers with glowing strips."),
        ("AnimatedNeon", "Traffic lights, lamp posts and signs with animated glow."),
        ("ScrollUVNeon", "Neon with a scrolling texture."),
        ("ScrollFade", "Scrolling, fading surfaces: tides on the beach, hydrant spray (also skinned)."),
        ("Water", "Rivers / water planes."),
        ("Ocean", "The sea."),
        ("Puddle", "Puddles."),
    ]),
    ("Character effects", [
        ("default_skin", "Drivers and crowd: skinned to a `.skeleton`'s bones."),
    ]),
    ("Power-ups and special effects", [
        ("MeshEffect", "Power-ups (shields, bolts, mines, pickups), their trails and the start / finish line "
                       "effects: glowing, usually additive, scrolling textures. Name words: `Cull` hides back "
                       "faces, `NoDepth` / `NDepth` draws over everything (no depth test), `DLayer` adds a second "
                       "texture layer (`g_2L_…`), `UVDist(ort)` warps the UVs with a distortion texture, "
                       "`Refract` bends what is behind."),
        ("LightFlare", "Light flares on lamps and emergency lights (sprite + colour + size); `SoftLightFlare` "
                       "fades softly, `FlashingLightFlare` blinks, `CarLightFlare` is the cars' lamp flare."),
        ("ScreenFacingSprite", "Sprites that always face the camera."),
    ]),
]

TYPE_WORDS = {"texture": "texture", "texture_ptr": "texture", "f32": "number", "data": "set by the game",
              "material": "material", "s8": "integer", "u8": "integer", "s16": "integer", "u16": "integer",
              "s32": "integer", "u32": "integer"}
VERTEX = {(0, 0): "position", (3, 0): "normal", (9, 0): "colour", (5, 0): "UV", (5, 1): "UV 2",
          (5, 2): "damage offsets", (5, 3): "damage offsets", (5, 4): "damage control points"}
SKINNED = {(5, 3): "bone numbers", (5, 4): "bone weights"}


def family_of(effect):
    low = effect.lower()
    for _, fams in FAMILIES:
        for fam, _ in sorted(fams, key=lambda f: -len(f[0])):
            if low.startswith(fam.lower()):
                return fam
    return None


def fmt_values(v):
    return ", ".join(f"{x:g}" if isinstance(x, float) else str(x) for x in v)


def main():
    with open(os.path.join(ROOT, "presets", "effects.json"), encoding="utf-8") as fh:
        effects = json.load(fh)
    out = [INTRO]
    for title, fams in FAMILIES:
        out.append(f"## {title}\n")
        out.append("| Family | Used for | Effects in the game |")
        out.append("|---|---|---|")
        for fam, text in fams:
            names = sorted((e for e in effects if family_of(e) == fam), key=str.lower)
            links = ", ".join(f"[`{n[:-3]}`](#{n[:-3].lower().replace('_', '_')})" for n in names) or "—"
            out.append(f"| `{fam}` | {text} | {links} |")
        out.append("")

    out.append("## Every effect\n")
    out.append("Counts are over all 1,744 models. *Kinds of model* say where the game uses it; *parts* are "
               "the most common element names it's drawn on.\n")
    for name in sorted(effects, key=str.lower):
        e = effects[name]
        out.append(f"### {name[:-3]}\n")
        where = ", ".join(f"{k} ({n})" for k, n in e.get("where", []))
        out.append(f"- **Used on** {e['parts']} part(s) in {e['models']} model(s): {where or '—'}")
        if e.get("elements"):
            out.append(f"- **Parts**: {', '.join('`' + x + '`' for x in e['elements'][:10])}")
        if e.get("examples"):
            out.append(f"- **For example** {', '.join('`' + x + '`' for x in e['examples'][:4])}")
        vertex = []
        for v in e.get("vertex", []):
            key = (v["usage"], v["index"])
            label = SKINNED.get(key) if e.get("skinned") and key in SKINNED else VERTEX.get(key)
            if label and label not in vertex:
                vertex.append(label)
        if vertex:
            out.append(f"- **Vertex data**: {', '.join(vertex)}" + (" (skinned)" if e.get("skinned") else ""))
        inputs = e["passes"][0]["inputs"] if e["passes"] else []
        if inputs:
            out.append("\n| Input | Kind | Usual value / textures |")
            out.append("|---|---|---|")
            for i in inputs:
                kind = TYPE_WORDS.get(i["type"], i["type"])
                if i["count"] > 1:
                    kind += f" × {i['count']}"
                usual = ""
                if i["name"] in e.get("textures", {}):
                    usual = ", ".join(f"`{t}`" for t in e["textures"][i["name"]][:4])
                elif i["name"] in e.get("defaults", {}):
                    usual = fmt_values(e["defaults"][i["name"]])
                out.append(f"| `{i['name']}` | {kind} | {usual} |")
        extra = [p for p in e["passes"][1:] if p["inputs"]]
        for p in extra:
            out.append(f"\nAlso a pass with {', '.join('`' + i['name'] + '`' for i in p['inputs'])} "
                       "(set by the game).")
        out.append("")
    with open(os.path.join(ROOT, "BLUR_MATERIALS.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(out))
    print("wrote BLUR_MATERIALS.md,", len(effects), "effects")


if __name__ == "__main__":
    main()
