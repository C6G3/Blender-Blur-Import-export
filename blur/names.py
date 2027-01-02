"""What a part's name means to the game.

What a part of a car does follows from its name alone, in any car: the game takes `e_HeadLight_TopLeft` apart into HeadLight
and TopLeft and looks up what a headlight does (Blur.exe FUN_00701540). Every pair of the words below is a place of its own; two
parts with the same pair would share one, so each may be there only once. A part with any other name is drawn, and goes along
with the one it hangs on.
"""

import re

KINDS = ("Wheel", "WheelLod", "Tyre", "AlloyRim", "Alloy", "AlloyBlur", "BrakeDisc", "BrakeCaliper", "Bonnet", "Boot", "Door",
         "Wing", "Bumper", "Mirror", "Exhaust", "LicensePlate", "SteeringWheel", "HandBrake", "GearStick", "PaddleShift",
         "SignalStalk", "Window", "WindowInterior", "Wiper", "HeadLight", "RearLight", "FogLight", "BrakeLight",
         "ReverseLight", "RunningLight", "SignalLight", "RearAndBrakeLight", "HeadLightCover", "FogLightCover",
         "RearLightCover")
PLACES = ("", "Left", "Right", "Centre", "Front", "FrontLeft", "FrontRight", "Back", "BackLeft", "BackRight", "Top",
          "TopLeft", "TopRight", "Bottom", "BottomLeft", "BottomRight")

# Names that only the plugin BlurAddOns (github.com/C6G3/BlurAddOns) knows. The plain game draws such a part like any other
# with a name of its own; with the plugin a script can move it. The words behind are free: e_Needle_Speed, e_Extra_Spoiler.
# The last six are lamps and places that the plugin itself uses: e_LowBeam_Left, e_HighBeam_Right_2, e_HazardButton, e_CabinLight_Reading,
# e_Siren_1 to e_Siren_12, and e_Underglow_Front, _Back, _Left and _Right.
PLUGIN = {"EngineBlock": "the engine, which shakes on its mounts", "Needle": "a needle of a dial",
          "MirrorSurface": "the glass of a mirror: the plugin shows there what is behind the car",
          "Extra": "anything else that a script shall move",
          "LowBeam": "a headlight that is on with the low beam only",
          "HighBeam": "a headlight that is on with the high beam only",
          "HazardButton": "the button for the hazard lights, which blinks with them",
          "CabinLight": "a lamp in the cabin with a switch of its own: e_CabinLight_Reading_Left",
          "Siren": "a lamp of the siren: e_Siren_1 to e_Siren_12",
          "Underglow": "where the light below the car falls on the road: _Front, _Back, _Left or _Right"}


# What at least four of five cars of the game have. Without them parts of the game look into the void, or nothing is there to bump
# into: a car that is built on another one gets those that it lacks. (Bend points, m_Bonnet_Bone1Z, say how a panel dents.)
ESSENTIAL = {"defaultelement", "e_exterior", "e_interior", "e_wheels", "m_collisionmesh", "e_carcollider", "e_objectcollider",
             "m_shadowcaster", "e_window_front"}
ESSENTIAL_KINDS = {"wheel", "tyre", "alloyrim", "brakedisc", "brakecaliper", "bonnet", "boot", "door", "bumper", "mirror",
                   "licenseplate", "steeringwheel"}


def is_essential(name):
    kind = meaning(name)
    return name.lower() in ESSENTIAL or bends(name) is not None or kind is not None and kind[0] in ESSENTIAL_KINDS and kind != ("mirror", "centre")


def bends(name):
    """The panel that a bend point belongs to: m_Bumper_Front_Bone0X -> ("bumper", "front"); None for any other part."""
    found = re.fullmatch(r"(?i)m_([a-z]+)(?:_([a-z]+))?_bone\d+[xyz]?", name)
    return (found[1].lower(), (found[2] or "").lower()) if found else None


def meaning(name):
    """(what it is, where) as the game reads a part's name, or None: e_HeadLight_TopLeft -> ("headlight", "topleft")."""
    found = re.fullmatch(r"(?i)e_([a-z]+)(?:_([a-z]+))?", name)
    if found is None:
        return None
    kind, place = found[1].lower(), (found[2] or "").lower()
    if kind not in {word.lower() for word in KINDS} or place not in {word.lower() for word in PLACES}:
        return None
    return kind, place


def numbered_lamp(name):
    """The name of the game that a lamp with a number behind it belongs to, or None: e_HeadLight_Left_2 -> "e_HeadLight_Left".

    Only the plugin BlurAddOns knows these. It switches such a lamp together with those of the same name without a number."""
    found = re.fullmatch(r"(?i)(e_[a-z]+light(?:_[a-z]+)?)_([1-9]\d?)", name)
    return found[1] if found and meaning(found[1]) is not None else None


def for_plugin(name):
    """The word of PLUGIN that a name begins with, or None."""
    letters = re.sub(r"[^a-z0-9]", "", re.sub(r"(?i)^e_", "", name).lower())
    return next((word for word in PLUGIN if letters.startswith(word.lower())), None)
